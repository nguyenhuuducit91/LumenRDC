"""Tab Experience: tốc độ đường truyền và các hiệu ứng đánh đổi băng thông."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c

# settings.py giữ chuỗi tiếng Anh của mstsc; bản dịch để hiển thị nằm ở đây,
# thứ tự khớp S.CONNECTION_TYPE_LABELS và S.EXPERIENCE_EFFECTS.
CONNECTION_LABELS = [
    (S.CONN_MODEM, "Modem (56 kbps)"),
    (S.CONN_BROADBAND_LOW, "Băng thông rộng tốc độ thấp (256 kbps – 2 Mbps)"),
    (S.CONN_SATELLITE, "Vệ tinh (2 – 16 Mbps, độ trễ cao)"),
    (S.CONN_BROADBAND_HIGH, "Băng thông rộng tốc độ cao (2 – 10 Mbps)"),
    (S.CONN_WAN, "WAN (10 Mbps trở lên, độ trễ cao)"),
    (S.CONN_LAN, "LAN (10 Mbps trở lên)"),
    (S.CONN_AUTODETECT, "Tự dò chất lượng đường truyền"),
]

EFFECT_LABELS = [
    "Ảnh nền desktop",
    "Làm mịn phông chữ",
    "Hiệu ứng kính mờ (desktop composition)",
    "Hiện nội dung cửa sổ khi kéo",
    "Hiệu ứng menu và cửa sổ",
    "Giao diện trực quan (visual styles)",
    "Bộ nhớ đệm ảnh bitmap lâu dài",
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
                "Chọn tốc độ kết nối để tối ưu hiệu năng.",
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

        self.pack_start(c.group("Hiệu năng", perf), False, False, 0)

        self.reconnect = c.check("_Tự kết nối lại nếu bị rớt")
        self.pack_start(self.reconnect, False, False, 0)

    # --------------------------------------------------------------- nạp / ghi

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
        # Hai khoá này mstsc chỉ bật khi để chế độ tự dò.
        st.networkautodetect = conn == S.CONN_AUTODETECT
        st.bandwidthautodetect = conn == S.CONN_AUTODETECT
        for i, btn in enumerate(self.effects):
            st.set_effect(i, btn.get_active())
        st.autoreconnection_enabled = self.reconnect.get_active()

    # ------------------------------------------------------------------ nội bộ

    def _on_conn_type(self, combo) -> None:
        """Đổi tốc độ thì áp preset hiệu ứng, y như mstsc."""
        if self._loading:
            return
        conn = c.combo_get(combo, S.CONN_AUTODETECT)
        preset = S.EXPERIENCE_PRESETS.get(conn)
        if preset is None:
            return                       # "tự dò": giữ nguyên lựa chọn hiện có
        self._loading = True
        try:
            for btn, enabled in zip(self.effects, preset):
                btn.set_active(enabled)
        finally:
            self._loading = False
