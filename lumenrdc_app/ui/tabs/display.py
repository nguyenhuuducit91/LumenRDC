"""The Display tab: session screen size, color depth, connection bar."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c

# The last step of the slider is Full Screen, just like mstsc.
_STEPS = S.RESOLUTION_STEPS
_FULLSCREEN_INDEX = len(_STEPS)

# settings.py keeps mstsc's original English strings to describe the .rdp format;
# the display strings are localized here.
COLOR_DEPTH_LABELS = [
    (15, "High Color (15 bit)"),
    (16, "High Color (16 bit)"),
    (24, "True Color (24 bit)"),
    (32, "Highest Quality (32 bit)"),
]

# Display scaling (the .rdp "desktopscalefactor" key): on a high-resolution
# display, 100% makes the remote computer's text and icons tiny. The levels below
# match the DPI levels Windows offers under Settings > Display > Scale.
SCALE_LABELS = [
    (100, "100% (no scaling)"),
    (125, "125%"),
    (140, "140%"),
    (150, "150%"),
    (175, "175%"),
    (200, "200%"),
]


class DisplayTab(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.host_window = host
        c.set_margins(self, c.MARGIN)

        # ------------------------------------------------ Display configuration
        disp = c.vbox()
        disp.pack_start(
            c.label(
                "Choose the size of your remote desktop. Drag the slider all the "
                "way to the right to use the full screen.",
                wrap=True,
            ),
            False,
            False,
            0,
        )

        self.scale = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, _FULLSCREEN_INDEX, 1
        )
        self.scale.set_draw_value(False)
        self.scale.set_has_origin(False)
        self.scale.add_mark(0, Gtk.PositionType.BOTTOM, "Small")
        self.scale.add_mark(_FULLSCREEN_INDEX, Gtk.PositionType.BOTTOM, "Full Screen")
        self.scale.connect("value-changed", self._on_scale)
        disp.pack_start(self.scale, False, False, 0)

        self.size_label = c.label("", xalign=0.5)
        disp.pack_start(self.size_label, False, False, 0)

        self.multimon = c.check("Use all my _monitors for the remote session")
        # A real trade-off, stated plainly rather than letting the user see the
        # interface change without knowing why — see embed.should_embed().
        self.multimon.set_tooltip_text(
            "The session spans every monitor. FreeRDP owns the session window "
            "in this mode, so the connection bar has no full-screen button — "
            "press Ctrl+Alt+Enter to leave or re-enter full screen."
        )
        disp.pack_start(self.multimon, False, False, 0)

        self.smart_sizing = c.check("_Stretch the content to fit the window")
        disp.pack_start(self.smart_sizing, False, False, 0)

        self.pack_start(c.group("Display configuration", disp), False, False, 0)

        # ------------------------------------------------------ Display scaling
        zoom = c.vbox()
        zoom.pack_start(
            c.label(
                "Enlarge the text and icons of the remote computer. Use this when "
                "a high-resolution display makes everything too small.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.scale_factor = c.combo(SCALE_LABELS)
        self.scale_factor.set_halign(Gtk.Align.START)
        zoom.pack_start(self.scale_factor, False, False, 0)

        self.dynamic_resolution = c.check(
            "Update the resolution when I resi_ze the window"
        )
        zoom.pack_start(self.dynamic_resolution, False, False, 0)
        self.pack_start(c.group("Display scaling", zoom), False, False, 0)

        # ---------------------------------------------------------------- Colors
        colors = c.vbox()
        colors.pack_start(c.label("Choose the color depth of the remote session."), False, False, 0)
        self.bpp = c.combo(COLOR_DEPTH_LABELS)
        self.bpp.set_halign(Gtk.Align.START)
        colors.pack_start(self.bpp, False, False, 0)
        self.pack_start(c.group("Colors", colors), False, False, 0)

        # ------------------------------------------------------------- linh tinh
        self.connection_bar = c.check(
            "Display the _connection bar when I use the full screen"
        )
        self.pack_start(self.connection_bar, False, False, 0)

        self.pin_bar = c.check("_Pin the connection bar")
        self.pin_bar.set_margin_start(c.INDENT + c.SPACING)
        self.connection_bar.connect(
            "toggled",
            lambda btn: self.pin_bar.set_sensitive(btn.get_active()),
        )
        self.pack_start(self.pin_bar, False, False, 0)

    # --------------------------------------------------------------- load / store

    def load(self, st: Settings) -> None:
        if st.fullscreen:
            self.scale.set_value(_FULLSCREEN_INDEX)
        else:
            self.scale.set_value(_nearest_step(st.desktopwidth, st.desktopheight))
        self._on_scale(self.scale)
        self.multimon.set_active(st.use_multimon)
        self.smart_sizing.set_active(st.smart_sizing)
        c.combo_set(self.scale_factor, st.desktopscalefactor or 100)
        self.dynamic_resolution.set_active(st.dynamic_resolution)
        c.combo_set(self.bpp, st.session_bpp)
        self.connection_bar.set_active(st.display_connection_bar)
        self.pin_bar.set_active(st.pin_connection_bar)
        self.pin_bar.set_sensitive(st.display_connection_bar)

    def store(self, st: Settings) -> None:
        index = int(self.scale.get_value())
        if index >= _FULLSCREEN_INDEX:
            st.fullscreen = True
            # mstsc still keeps the most recent window size in the file.
        else:
            st.fullscreen = False
            st.desktopwidth, st.desktopheight = _STEPS[index]
        st.use_multimon = self.multimon.get_active()
        st.smart_sizing = self.smart_sizing.get_active()
        st.desktopscalefactor = c.combo_get(self.scale_factor, 100)
        st.dynamic_resolution = self.dynamic_resolution.get_active()
        st.session_bpp = c.combo_get(self.bpp, 32)
        st.display_connection_bar = self.connection_bar.get_active()
        st.pin_connection_bar = self.pin_bar.get_active()

    # ------------------------------------------------------------------ internal

    def _on_scale(self, scale) -> None:
        index = int(scale.get_value())
        if index >= _FULLSCREEN_INDEX:
            self.size_label.set_text("Full Screen")
        else:
            w, h = _STEPS[index]
            # "by", not "x": the exact word mstsc uses under the slider.
            self.size_label.set_text(f"{w} by {h} pixels")


def _nearest_step(width: int, height: int) -> int:
    """The step closest to the size in the file; a file may store any size."""
    best, best_delta = 0, None
    for i, (w, h) in enumerate(_STEPS):
        delta = abs(w - width) + abs(h - height)
        if best_delta is None or delta < best_delta:
            best, best_delta = i, delta
    return best
