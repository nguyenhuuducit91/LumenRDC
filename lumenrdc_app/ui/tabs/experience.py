"""The Experience tab: connection speed and the effects that trade off bandwidth."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c

# settings.py keeps mstsc's English strings; the display strings are here, in an
# order matching S.CONNECTION_TYPE_LABELS and S.EXPERIENCE_EFFECTS.
CONNECTION_LABELS = [
    (S.CONN_MODEM, "Modem (56 kbps)"),
    (S.CONN_BROADBAND_LOW, "Low-speed broadband (256 kbps – 2 Mbps)"),
    (S.CONN_SATELLITE, "Satellite (2 Mbps – 16 Mbps with high latency)"),
    (S.CONN_BROADBAND_HIGH, "High-speed broadband (2 Mbps – 10 Mbps)"),
    (S.CONN_WAN, "WAN (10 Mbps or higher with high latency)"),
    (S.CONN_LAN, "LAN (10 Mbps or higher)"),
    (S.CONN_AUTODETECT, "Detect connection quality automatically"),
]

EFFECT_LABELS = [
    "Desktop background",
    "Font smoothing",
    "Desktop composition",
    "Show window contents while dragging",
    "Menu and window animation",
    "Visual styles",
    "Persistent bitmap caching",
]


class ExperienceTab(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.host_window = host
        c.set_margins(self, c.MARGIN)
        self._loading = False

        perf = c.vbox()
        perf.pack_start(
            c.label(
                "Choose your connection speed to optimize performance.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.conn_type = c.combo(CONNECTION_LABELS)
        self.conn_type.connect("changed", self._on_conn_type)
        perf.pack_start(self.conn_type, False, False, 0)

        effects = c.vbox(spacing=2)
        effects.set_margin_top(c.SPACING)
        self.effects: list[Gtk.CheckButton] = []
        for label in EFFECT_LABELS:
            btn = c.check(label)
            self.effects.append(btn)
            effects.pack_start(btn, False, False, 0)
        perf.pack_start(effects, False, False, 0)

        self.pack_start(c.group("Performance", perf), False, False, 0)

        self.reconnect = c.check("_Reconnect if the connection is dropped")
        self.pack_start(self.reconnect, False, False, 0)

    # --------------------------------------------------------------- load / store

    def load(self, st: Settings) -> None:
        self._loading = True
        try:
            c.combo_set(self.conn_type, st.connection_type)
            for i, btn in enumerate(self.effects):
                btn.set_active(st.get_effect(i))
            self.reconnect.set_active(st.autoreconnection_enabled)
        finally:
            self._loading = False

    def store(self, st: Settings) -> None:
        conn = c.combo_get(self.conn_type, S.CONN_AUTODETECT)
        st.connection_type = conn
        # mstsc only enables these two keys in auto-detect mode.
        st.networkautodetect = conn == S.CONN_AUTODETECT
        st.bandwidthautodetect = conn == S.CONN_AUTODETECT
        for i, btn in enumerate(self.effects):
            st.set_effect(i, btn.get_active())
        st.autoreconnection_enabled = self.reconnect.get_active()

    # ------------------------------------------------------------------ internal

    def _on_conn_type(self, combo) -> None:
        """Changing the speed applies the effect preset, just like mstsc."""
        if self._loading:
            return
        conn = c.combo_get(combo, S.CONN_AUTODETECT)
        preset = S.EXPERIENCE_PRESETS.get(conn)
        if preset is None:
            return                       # "auto-detect": keep the current choices
        self._loading = True
        try:
            for btn, enabled in zip(self.effects, preset):
                btn.set_active(enabled)
        finally:
            self._loading = False
