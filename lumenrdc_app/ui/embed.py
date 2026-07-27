"""Embed the FreeRDP session in the app window (advanced — on by default).

By default LumenRDC lets FreeRDP open its own window with `/floatbar` — already
very mstsc-like. Embedded mode adds a connection bar we draw ourselves and puts
the session right inside the app window, matching how mstsc feels on Windows.

**Technical constraint:** FreeRDP only accepts `/parent-window:<XID>` when both
run under X11, and `Gtk.Socket` only works under X11 too. On a Wayland session we
force `GDK_BACKEND=x11` for the whole process (via XWayland) *before* GTK opens
the display — see :func:`force_x11_if_requested`. If for any reason the XID can't
be obtained, the caller must fall back to a separate window
(:func:`can_embed` returns False).

Turn it off with the environment variable ``LUMENRDC_EMBED=0``.
"""

from __future__ import annotations

import os

from gi.repository import Gdk, GLib, Gtk, Pango

from .. import backend as _backend

# A long host name is truncated at the end rather than pushing the buttons off the bar.
_ELLIPSIZE_END = Pango.EllipsizeMode.END

# Gap between the spinner and its caption on the connecting placeholder.
SPACING_LARGE = 12


# These two functions live in lumenrdc_app.backend — that module doesn't import
# gi, so __main__ can call it before GTK opens the display. Re-exported here so
# old call sites (and tests) don't need to know about the module split.
wants_embed = _backend.wants_embed
force_x11_if_requested = _backend.force_x11_if_requested


def backend_is_x11() -> bool:
    """Whether the current display is X11 (Gtk.Socket requires it)."""
    try:
        from gi.repository import Gdk

        display = Gdk.Display.get_default()
        return display is not None and type(display).__name__ == "X11Display"
    except Exception:
        return False


def socket_available() -> bool:
    """Whether this GTK build has Gtk.Socket (missing from some minimal GTK builds)."""
    return hasattr(Gtk, "Socket")


def can_embed() -> bool:
    """Whether the technical conditions to embed the session are met.

    All must hold: the user enabled LUMENRDC_EMBED, the display is X11, and
    Gtk.Socket is available. If any is false, the caller falls back to a separate
    window.
    """
    return wants_embed() and backend_is_x11() and socket_available()


def should_embed(settings) -> bool:
    """Whether **this session** should be embedded.

    Beyond the technical conditions there's a feature constraint: **"Use all my
    monitors" and embedding are mutually exclusive.** With ``/parent-window``,
    FreeRDP takes the parent window's size as its only screen and ignores the
    multi-monitor layout — to span the session across every monitor you must let
    FreeRDP open its own window. Function beats aesthetics: with multimon, don't
    embed, and the connection bar becomes FreeRDP's floatbar instead.
    """
    return can_embed() and not settings.use_multimon


class ConnectionBar(Gtk.Box):
    """The connection bar at the top of the session window, built like mstsc's.

    mstsc's layout: the pin button on the left, the host name in the middle, then
    minimize / maximize / close on the right. Buttons use the theme's symbolic
    icons; if the theme lacks an icon, fall back to a character so the bar isn't
    left with a gap.

    Font and colors are set by ``style.css`` (the ``lumen-connection-bar`` class)
    so the bar uses the same typeface as the rest of the app.
    """

    def __init__(
        self,
        title: str,
        *,
        on_disconnect=None,
        on_minimize=None,
        on_toggle_fullscreen=None,
        pinned: bool = True,
        on_pin_toggled=None,
        allow_fullscreen: bool = True,
    ):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self._on_disconnect = on_disconnect
        self._on_minimize = on_minimize
        self._on_toggle_fullscreen = on_toggle_fullscreen
        self._on_pin_toggled = on_pin_toggled
        self._fullscreen_state = False

        self.get_style_context().add_class("lumen-connection-bar")

        # Pin on the left, the three window buttons on the right, host name in the
        # middle. Both sides are in a SizeGroup so they're equally wide —
        # otherwise the middle drifts toward the pin and the text isn't centered.
        left = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        sides = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        sides.add_widget(left)
        sides.add_widget(right)

        self.pin = Gtk.ToggleButton()
        self.pin.add(_bar_icon("view-pin-symbolic", "\N{PUSHPIN}"))
        self.pin.set_active(pinned)
        self.pin.set_relief(Gtk.ReliefStyle.NONE)
        self.pin.set_tooltip_text("Pin the connection bar")
        self.pin.connect("toggled", self._on_pin)
        left.pack_start(self.pin, False, False, 0)
        self.pack_start(left, False, False, 0)

        self._title = title
        self._status: str | None = None
        self.title_label = Gtk.Label(label=title)
        self.title_label.set_ellipsize(_ELLIPSIZE_END)
        self.title_label.set_max_width_chars(60)
        self.title_label.set_xalign(0.5)
        # The name may be truncated to "…" when the bar is narrow; the tooltip shows it in full.
        self.title_label.set_tooltip_text(title)
        self.title_label.get_style_context().add_class("lumen-connection-title")
        # Double-clicking the host name toggles full screen, just like
        # double-clicking a window title bar. Wrapped in an EventBox because
        # Gtk.Label doesn't receive mouse events.
        if allow_fullscreen:
            title_box = Gtk.EventBox()
            title_box.add(self.title_label)
            title_box.connect("button-press-event", self._on_title_click)
            self.pack_start(title_box, True, True, 0)
        else:
            self.pack_start(self.title_label, True, True, 0)

        self.pack_end(right, False, False, 0)
        self.close_btn = self._add_button(
            right, "window-close-symbolic", "\N{MULTIPLICATION SIGN}", "Close",
            self._disconnect, style_class="lumen-close",
        )
        # The full-screen button exists only in embedded mode, where the session
        # window is ours. When FreeRDP owns the window ("Use all my monitors" on),
        # there's no reliable way from outside to toggle its full-screen state —
        # see allow_fullscreen below. Better no button than one that doesn't respond.
        self.fullscreen_btn = None
        if allow_fullscreen:
            self.fullscreen_btn = self._add_button(
                right, "view-fullscreen-symbolic", "\N{WHITE SQUARE}",
                "Full screen (Ctrl+Alt+Enter)",
                self._toggle_fullscreen,
            )
        self._add_button(
            right, "window-minimize-symbolic", "\N{HORIZONTAL BAR}", "Minimize",
            self._minimize,
        )

    def set_fullscreen_state(self, is_fullscreen: bool) -> None:
        """Change the middle button's icon to match the window's real state.

        The state comes from ``window-state-event`` rather than a self-counted
        flag, so pressing F11 or using the window manager's button stays in sync.
        Only change the icon's **content**, never swap the button's child widget.
        Non-embedded mode polls FreeRDP's window state periodically and calls this
        constantly; detaching and reattaching the child mid-click makes GTK lose
        that click — the button would never respond.
        """
        if self.fullscreen_btn is None or is_fullscreen == self._fullscreen_state:
            return
        self._fullscreen_state = is_fullscreen
        name = "view-restore-symbolic" if is_fullscreen else "view-fullscreen-symbolic"
        icon = self.fullscreen_btn.get_child()
        if isinstance(icon, Gtk.Image):
            icon.set_from_icon_name(name, Gtk.IconSize.MENU)
        elif isinstance(icon, Gtk.Label):
            icon.set_text("\N{WHITE SQUARE}")
        self.fullscreen_btn.set_tooltip_text(
            "Restore down" if is_fullscreen else "Full screen"
        )

    def _add_button(self, box, icon_name, fallback, tooltip, handler, *,
                    style_class=None):
        btn = Gtk.Button()
        btn.add(_bar_icon(icon_name, fallback))
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_tooltip_text(tooltip)
        if style_class:
            btn.get_style_context().add_class(style_class)
        btn.connect("clicked", lambda *_: handler())
        # pack_end, so the button added first sits furthest right.
        box.pack_end(btn, False, False, 0)
        return btn

    def set_title(self, title: str) -> None:
        self._title = title
        if self._status is None:
            self.title_label.set_text(title)
            self.title_label.set_tooltip_text(title)

    def set_status(self, message: str | None) -> None:
        """Show a passing message where the host name normally is; None restores it.

        This is the only place a running session can say anything. The connection
        dialog is hidden for the whole session, so an auto-reconnect reported
        there is reported to nobody — the bar floating over the session is what
        the user is actually looking at.
        """
        self._status = message or None
        text = self._status or self._title
        self.title_label.set_text(text)
        self.title_label.set_tooltip_text(text)
        context = self.title_label.get_style_context()
        if self._status is None:
            context.remove_class("lumen-connection-status")
        else:
            context.add_class("lumen-connection-status")

    @property
    def status(self) -> str | None:
        return self._status

    @property
    def pinned(self) -> bool:
        return self.pin.get_active()

    def set_pin_handler(self, handler) -> None:
        """Whoever hosts the bar decides what to do when it's unpinned."""
        self._on_pin_toggled = handler

    def _on_pin(self, button) -> None:
        if self._on_pin_toggled is not None:
            self._on_pin_toggled(button.get_active())

    def _minimize(self) -> None:
        if self._on_minimize is not None:
            self._on_minimize()

    def _toggle_fullscreen(self) -> None:
        if self._on_toggle_fullscreen is not None:
            self._on_toggle_fullscreen()

    def _on_title_click(self, _widget, event) -> bool:
        # Only react to a left double-click, like double-clicking a title bar.
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS and event.button == 1:
            self._toggle_fullscreen()
            return True
        return False

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect()


def _bar_icon(icon_name: str, fallback: str) -> Gtk.Widget:
    """A theme symbolic icon, falling back to a character if the theme lacks it."""
    theme = Gtk.IconTheme.get_default()
    if theme is not None and theme.has_icon(icon_name):
        return Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
    return Gtk.Label(label=fallback)


class ConnectionBarWindow(Gtk.Window):
    """The connection bar in its own window, floating over the session window.

    **Why a separate window:** FreeRDP plugs its X11 window into ``Gtk.Socket``,
    and a child X11 window is always drawn *on top of* every GTK widget in the
    same toplevel. If the bar were in the same window as the socket, then when
    FreeRDP expands (going full screen, or when ``+dynamic-resolution`` resizes
    it) it covers the bar: the bar is still visible but clicks on it fall through
    to the FreeRDP window, so the buttons only work the first time. A separate
    toplevel is never covered.

    This is also how mstsc does it: its connection bar is a separate window.

    Unpinned, the bar slides almost all the way up, leaving a thin sliver;
    hovering over that sliver slides it back down.
    """

    SLIVER = 3          # pixels left showing once the bar is retracted

    def __init__(self, parent: Gtk.Window | None, bar: ConnectionBar, *, anchor=None):
        """``parent`` is the embedded session window, or None when anchoring to
        FreeRDP's window.

        ``anchor()`` returns ``(x, y, width)`` of the region to anchor to — used in
        non-embedded mode, where we have no GTK widget for that window.
        """
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.bar = bar
        self._parent = parent
        self._anchor = anchor

        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        # DOCK, not UTILITY: mutter forces ordinary windows to stay in the work
        # area, so the bar gets pushed below the panel (y=32) instead of flush to
        # the top edge, and when unpinned it can't slide up past zero. A dock-type
        # window can be placed anywhere and still floats over full-screen windows.
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_keep_above(True)
        # Doesn't take focus: keystrokes still go straight to the remote session,
        # but the buttons still respond to the mouse normally.
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        if parent is not None:
            self.set_transient_for(parent)
        from . import common as c

        c.apply_theme_class(self)
        self.get_style_context().add_class("lumen-connection-window")

        # A transparent background so the two rounded bottom corners don't reveal
        # the window's gray background. Without a compositor, skip it — the corners
        # are just slightly square.
        screen = self.get_screen()
        visual = screen.get_rgba_visual() if screen is not None else None
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
            self.set_app_paintable(True)

        self.add(bar)
        bar.set_pin_handler(self._on_pin_toggled)

        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("enter-notify-event", self._on_enter)
        self.connect("leave-notify-event", self._on_leave)

        # When the session window moves / resizes / changes state, the bar follows.
        if parent is not None:
            parent.connect("configure-event", lambda *_: (self.reposition(), False)[1])
            parent.connect("window-state-event", self._on_parent_state)
            parent.connect("hide", lambda *_: self.hide())
            parent.connect("destroy", lambda *_: self.destroy())

    # ------------------------------------------------------------------ position

    def _target(self) -> tuple[int, int, int] | None:
        """(x, y, width) of the region the bar must anchor to."""
        if self._anchor is not None:
            return self._anchor()
        if self._parent is None:
            return None
        gdk_parent = self._parent.get_window()
        if gdk_parent is None:
            return None
        ok, px, py = gdk_parent.get_origin()
        if not ok:
            return None
        return px, py, gdk_parent.get_width()

    def reposition(self) -> None:
        """Place the bar centered on the top edge of the anchored region."""
        target = self._target()
        if target is None or not self.get_visible():
            return
        px, py, pw = target
        width, height = self.get_size()
        x = px + max(0, (pw - width) // 2)
        y = py if self._shown else py - (height - self.SLIVER)
        self.move(x, y)

    @property
    def _shown(self) -> bool:
        """Whether the bar is at full position, or retracted to a sliver."""
        return self.bar.pinned or self._peeking

    # --------------------------------------------------------------- pin / hide

    _peeking = False

    def _on_pin_toggled(self, _pinned: bool) -> None:
        self._peeking = False
        self.reposition()

    def _on_enter(self, *_args) -> bool:
        if not self.bar.pinned and not self._peeking:
            self._peeking = True
            self.reposition()
        return False

    def _on_leave(self, _widget, event) -> bool:
        # INFERIOR: the pointer only moved into a child widget, it hasn't left the bar.
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        if not self.bar.pinned and self._peeking:
            self._peeking = False
            self.reposition()
        return False

    def _on_parent_state(self, _widget, event) -> bool:
        iconified = bool(event.new_window_state & Gdk.WindowState.ICONIFIED)
        if iconified:
            self.hide()
        else:
            self.show_all()
            self.reposition()
        return False

    def show_bar(self) -> None:
        self.show_all()
        self.reposition()


class _ConnectingPlaceholder(Gtk.Box):
    """What fills the session window until FreeRDP's own window arrives.

    A spinner and the host name, nothing else — this is a waiting room, not a
    screen to read. :meth:`finish` removes it; it never removes itself on a timer,
    because a slow server should still look like it's working rather than like it
    silently gave up.
    """

    def __init__(self, title: str):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=SPACING_LARGE)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.get_style_context().add_class("lumen-connecting")

        self.spinner = Gtk.Spinner()
        self.spinner.set_size_request(32, 32)
        self.spinner.start()
        self.pack_start(self.spinner, False, False, 0)

        self.label = Gtk.Label(label=f"Connecting to {title}...")
        self.label.set_ellipsize(_ELLIPSIZE_END)
        self.label.set_max_width_chars(60)
        self.pack_start(self.label, False, False, 0)

    def finish(self) -> None:
        """The session is up: stop the spinner and get out of the way."""
        self.spinner.stop()
        self.hide()
        self.set_no_show_all(True)


class SessionView(Gtk.Box):
    """The container for the embedded session: just the FreeRDP window socket.

    The connection bar is **not** here but in :class:`ConnectionBarWindow` — see
    that class's docstring for why.

    ``on_disconnect(view)`` is called when the user presses the disconnect button
    on the connection bar. ``xid`` is only available after the widget is realized;
    the caller should start the :class:`~lumenrdc_app.session.Session` afterward.
    """

    def __init__(
        self,
        title: str,
        *,
        on_disconnect=None,
        on_minimize=None,
        on_toggle_fullscreen=None,
        pinned: bool = True,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_disconnect = on_disconnect
        self._on_minimize = on_minimize

        self.bar = ConnectionBar(
            title,
            on_disconnect=self._disconnect,
            on_minimize=self._minimize,
            on_toggle_fullscreen=on_toggle_fullscreen,
            pinned=pinned,
        )

        self.socket = Gtk.Socket()
        self.socket.set_hexpand(True)
        self.socket.set_vexpand(True)

        # Between pressing Connect and FreeRDP plugging its window in there are a
        # few seconds of handshake, and the socket is simply empty grey — the app
        # looks stuck at the exact moment the user is least sure it worked. Put a
        # spinner over it, in an overlay rather than a stack so the socket stays
        # realized throughout (its XID has to exist before FreeRDP is launched).
        overlay = Gtk.Overlay()
        overlay.add(self.socket)
        self.placeholder = _ConnectingPlaceholder(title)
        overlay.add_overlay(self.placeholder)
        self.pack_start(overlay, True, True, 0)

        # FreeRDP's window is in: the session is really up, so stop saying "connecting".
        self.socket.connect("plug-added", self._on_plug_added)
        # FreeRDP closed the child window -> the session ended.
        self.socket.connect("plug-removed", self._on_plug_removed)

    @property
    def xid(self) -> int:
        """The socket's XID; 0 if not realized yet or not X11."""
        try:
            return int(self.socket.get_id())
        except Exception:
            return 0

    def _minimize(self) -> None:
        if self._on_minimize is not None:
            self._on_minimize(self)

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect(self)

    def _on_plug_added(self, _socket) -> None:
        self.placeholder.finish()

    def _on_plug_removed(self, _socket) -> bool:
        # Return True: keep the Gtk.Socket so we clean it up ourselves rather than it self-destructing.
        if self._on_disconnect is not None:
            self._on_disconnect(self)
        return True


class SessionWindow(Gtk.Window):
    """The window that holds an embedded session.

    Kept apart from the main window so the embedding doesn't touch the connection
    dialog, and to make it easy later to open several sessions (one window/tab
    each). ``on_disconnect(window)`` is called when the user presses disconnect on
    the connection bar.
    """

    def __init__(
        self,
        application,
        title: str,
        *,
        on_disconnect=None,
        fullscreen: bool = False,
        pinned: bool = True,
    ):
        super().__init__(title=title)
        if application is not None:
            self.set_application(application)
        self.set_default_size(1024, 768)
        from . import common as c

        c.apply_window_icon(self)
        c.apply_theme_class(self)
        self._on_disconnect = on_disconnect
        self._fullscreen = False

        self.view = SessionView(
            title,
            on_disconnect=lambda _v: self._disconnect(),
            on_minimize=lambda _v: self.iconify(),
            on_toggle_fullscreen=self.toggle_fullscreen,
            pinned=pinned,
        )
        self.add(self.view)
        # Closing the window with the window manager's button = disconnect. Return
        # True so it doesn't self-destruct immediately; the session-end path cleans
        # up the window.
        self.connect("delete-event", lambda *_: (self._disconnect(), True)[1])
        # The full-screen state is read from the window manager itself, not
        # self-counted: F11, the WM's button, or the bar's button all stay in sync.
        self.connect("window-state-event", self._on_window_state)
        self.connect("key-press-event", self._on_key_press)

        # The connection bar lives in a separate window floating above (see
        # ConnectionBarWindow) so FreeRDP's X11 window doesn't cover it.
        self.bar_window = ConnectionBarWindow(self, self.view.bar)

        if fullscreen:
            self.fullscreen()

    def show_all(self) -> None:
        super().show_all()
        self.bar_window.show_bar()

    @property
    def xid(self) -> int:
        return self.view.xid

    @property
    def is_fullscreen(self) -> bool:
        return self._fullscreen

    def toggle_fullscreen(self) -> None:
        """The middle button on the connection bar: maximize / restore the window, like mstsc."""
        if self._fullscreen:
            self.unfullscreen()
        else:
            self.fullscreen()

    def _on_window_state(self, _widget, event) -> bool:
        state = bool(event.new_window_state & Gdk.WindowState.FULLSCREEN)
        if state != self._fullscreen:
            self._fullscreen = state
            self.view.bar.set_fullscreen_state(state)
            # When the window resizes, the bar must follow the new top edge. Wait
            # one loop for the window manager to settle on the final position.
            GLib.idle_add(self._reposition_bar)
        return False

    def _reposition_bar(self) -> bool:
        self.bar_window.reposition()
        return False

    def _on_key_press(self, _widget, event) -> bool:
        """F11 and Ctrl+Alt+Break — the keys familiar from mstsc and Linux.

        Ctrl+Alt+Enter is left to FreeRDP: that key is caught by the child process.
        """
        ctrl_alt = (
            event.state & Gdk.ModifierType.CONTROL_MASK
            and event.state & Gdk.ModifierType.MOD1_MASK
        )
        if event.keyval == Gdk.KEY_F11 or (ctrl_alt and event.keyval == Gdk.KEY_Break):
            self.toggle_fullscreen()
            return True
        return False

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect(self)
