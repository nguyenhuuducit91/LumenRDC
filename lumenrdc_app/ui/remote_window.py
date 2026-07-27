"""Control the window FreeRDP opens itself (non-embedded mode).

When "Use all my monitors" is on, the session can **not** be embedded: with
``/parent-window`` FreeRDP takes the parent window's size as its only screen and
ignores the multi-monitor layout (see :func:`lumenrdc_app.ui.embed.should_embed`).
The window then belongs to FreeRDP; we have no GTK widget for it.

It can still be tracked and minimized: find the window by the child process's
``_NET_WM_PID`` and wrap the XID as a foreign ``GdkWindow``. That way the app's
connection bar works in both modes, instead of ceding to FreeRDP's floatbar.

Full screen can **not** be toggled from here. Changing ``_NET_WM_STATE`` isn't
heard by FreeRDP because it keeps the state internally, and sending
Ctrl+Alt+Enter via XTEST under XWayland delivers the key to the compositor's
focus rather than the window we target (measured). So in this mode the connection
bar has no full-screen button — the user uses FreeRDP's own Ctrl+Alt+Enter.

Needs ``xprop`` (the ``x11-utils`` package) to read window properties: PyGObject
can't use ``Gdk.property_get`` (introspection can't allocate the out parameter).
Without ``xprop``, :func:`available` returns False and the caller falls back to
the floatbar.
"""

from __future__ import annotations

import shutil
import subprocess

from gi.repository import Gdk

_XPROP_TIMEOUT = 5


def available() -> bool:
    """Whether the tools to find and control FreeRDP's window are available."""
    if shutil.which("xprop") is None:
        return False
    try:
        gi_ok = _x11_window_class() is not None
    except Exception:
        return False
    return gi_ok


def _x11_window_class():
    """GdkX11.X11Window, or None if this isn't an X11 session."""
    try:
        import gi

        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11
    except (ImportError, ValueError):
        return None
    display = Gdk.Display.get_default()
    if display is None or type(display).__name__ != "X11Display":
        return None
    return GdkX11.X11Window


def _xprop_query(*args: str) -> tuple[bool, str]:
    """(the window still exists, the property text).

    ``xprop`` exits non-zero with a BadWindow error once the window is gone, which
    is how :meth:`RemoteWindow.snapshot` can tell "closed" from "open with no
    state set" — a live window without the property still exits zero.
    """
    try:
        proc = subprocess.run(
            ["xprop", *args], capture_output=True, text=True, timeout=_XPROP_TIMEOUT
        )
    except (OSError, subprocess.SubprocessError):
        return False, ""
    return proc.returncode == 0, proc.stdout if proc.returncode == 0 else ""


def _xprop(*args: str) -> str:
    return _xprop_query(*args)[1]


def _client_list() -> list[int]:
    out = _xprop("-root", "_NET_CLIENT_LIST")
    if "#" not in out:
        return []
    ids = []
    for part in out.split("#", 1)[1].split(","):
        part = part.strip()
        try:
            ids.append(int(part, 16))
        except ValueError:
            continue
    return ids


def _pid_of(xid: int) -> int | None:
    out = _xprop("-id", hex(xid), "_NET_WM_PID")
    if "=" not in out:
        return None
    try:
        return int(out.rsplit("=", 1)[1].strip())
    except ValueError:
        return None


class RemoteWindow:
    """FreeRDP's window, seen through a foreign GdkWindow."""

    def __init__(self, window: Gdk.Window):
        self.window = window
        self.xid = window.get_xid()

    # ------------------------------------------------------------------ find

    @classmethod
    def find_for_pid(cls, pid: int) -> "RemoteWindow | None":
        """The first window belonging to process ``pid``; None if none yet.

        FreeRDP opens its window after the handshake completes, so the caller
        must retry a few times rather than conclude from the first attempt.
        """
        x11_window = _x11_window_class()
        if x11_window is None:
            return None
        display = Gdk.Display.get_default()
        for xid in _client_list():
            if _pid_of(xid) != pid:
                continue
            try:
                window = x11_window.foreign_new_for_display(display, xid)
            except Exception:
                continue
            if window is not None:
                return cls(window)
        return None

    # --------------------------------------------------------------- state

    @property
    def alive(self) -> bool:
        return self.xid in _client_list()

    def _state(self) -> str:
        return _xprop("-id", hex(self.xid), "_NET_WM_STATE")

    @property
    def is_minimised(self) -> bool:
        return "_NET_WM_STATE_HIDDEN" in self._state()

    def snapshot(self) -> tuple[bool, bool, bool]:
        """(alive, minimized, fullscreen).

        **One** ``xprop`` process, not two. This runs on a timer for the entire
        length of a session, so the earlier "is it in _NET_CLIENT_LIST, and then
        what is its state" pair doubled the process count for the whole session.
        Whether the window is alive already falls out of the state query: ``xprop``
        fails with BadWindow once it's gone.
        """
        alive, state = _xprop_query("-id", hex(self.xid), "_NET_WM_STATE")
        if not alive:
            return False, False, False
        return (
            True,
            "_NET_WM_STATE_HIDDEN" in state,
            "_NET_WM_STATE_FULLSCREEN" in state,
        )

    @property
    def rect(self) -> tuple[int, int, int, int]:
        """(x, y, width, height) on screen."""
        _ok, x, y = self.window.get_origin()
        return x, y, self.window.get_width(), self.window.get_height()

    # ------------------------------------------------------------ control

    def iconify(self) -> None:
        self.window.iconify()
