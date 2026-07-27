"""Choose the GDK backend before GTK gets to open the display.

Kept separate from :mod:`lumenrdc_app.ui.embed` for a very specific reason:
``from gi.repository import Gtk`` **opens the display at import time** (PyGObject's
GTK 3 override calls ``Gtk.init_check`` when the module loads). Setting
``GDK_BACKEND`` after that import has no effect — GDK has already picked a backend.

So this module must not import ``gi`` in any form, so ``__main__`` can call it
on the very first line.
"""

from __future__ import annotations

import os

from . import env


def wants_embed() -> bool:
    """Whether to use embedded-session mode.

    On by **default**: only when embedded can we draw the connection bar with
    GTK, using the same font and colors as the rest of the app. Letting FreeRDP
    open its own window means it builds its own floatbar — which we can't style.

    Set ``LUMENRDC_EMBED=0`` to go back to a separate window. On a machine with
    no X11 or no ``Gtk.Socket``, :func:`lumenrdc_app.ui.embed.can_embed` falls
    back to that mode by itself.
    """
    value = env("EMBED").strip().lower()
    if value == "":
        return True
    return value not in ("0", "false", "no", "off")


def force_x11_if_requested() -> None:
    """Force GDK to use X11 when embedding the session.

    Must be called **before anything imports ``gi.repository.Gtk``**. Only forces
    it when ``DISPLAY`` is set (i.e. there's an X server or XWayland); without it,
    leave things alone and embedding disables itself.

    An existing ``GDK_BACKEND=wayland`` in the environment is **overridden too**.
    Many desktop sessions set that variable system-wide, but ``Gtk.Socket`` only
    runs under X11 — respecting it would mean embedded mode never works on
    Wayland, and the user silently gets FreeRDP's floatbar back. To keep Wayland,
    set ``LUMENRDC_EMBED=0``.
    """
    if not wants_embed():
        return
    if not os.environ.get("DISPLAY"):
        return
    backend = os.environ.get("GDK_BACKEND", "").strip().lower()
    if "x11" in [part.strip() for part in backend.split(",")]:
        return                      # X11 already chosen, no need to touch it
    os.environ["GDK_BACKEND"] = "x11"
