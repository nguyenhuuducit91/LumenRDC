"""Tab Display: kích thước màn hình phiên, số màu, thanh kết nối."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c

# Nấc cuối cùng của thanh trượt là Full Screen, đúng như mstsc.
_STEPS = S.RESOLUTION_STEPS
_FULLSCREEN_INDEX = len(_STEPS)

# settings.py giữ nguyên chuỗi tiếng Anh của mstsc để mô tả format .rdp;
# phần hiển thị thì dịch ở đây.
COLOR_DEPTH_LABELS = [
    (15, "Màu cao (15 bit)"),
    (16, "Màu cao (16 bit)"),
    (24, "Màu thật (24 bit)"),
    (32, "Chất lượng cao nhất (32 bit)"),
]

# Tỷ lệ hiển thị (khoá .rdp "desktopscalefactor"): với màn hình độ phân giải cao,
# 100% làm chữ và biểu tượng bên máy từ xa bé xíu. Các mức dưới đây trùng với
# mức DPI Windows cho chọn trong Settings > Display > Scale.
SCALE_LABELS = [
    (100, "100% (không phóng)"),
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
                "Chọn kích thước màn hình cho phiên làm việc. Kéo hết sang phải "
                "để dùng toàn màn hình.",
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
        self.scale.add_mark(0, Gtk.PositionType.BOTTOM, "Nhỏ")
        self.scale.add_mark(_FULLSCREEN_INDEX, Gtk.PositionType.BOTTOM, "Toàn màn hình")
        self.scale.connect("value-changed", self._on_scale)
        disp.pack_start(self.scale, False, False, 0)

        self.size_label = c.label("", xalign=0.5)
        disp.pack_start(self.size_label, False, False, 0)

        self.multimon = c.check("Dùng _tất cả màn hình cho phiên từ xa")
        disp.pack_start(self.multimon, False, False, 0)

        self.smart_sizing = c.check("Co _giãn nội dung theo cửa sổ")
        disp.pack_start(self.smart_sizing, False, False, 0)

        self.pack_start(c.group("Cấu hình hiển thị", disp), False, False, 0)

        # ------------------------------------------------------ Tỷ lệ hiển thị
        zoom = c.vbox()
        zoom.pack_start(
            c.label(
                "Phóng to chữ và biểu tượng của máy từ xa. Dùng khi màn hình có "
                "độ phân giải cao làm mọi thứ hiển thị quá nhỏ.",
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
            "Tự đổi độ _phân giải theo kích thước cửa sổ"
        )
        zoom.pack_start(self.dynamic_resolution, False, False, 0)
        self.pack_start(c.group("Tỷ lệ hiển thị", zoom), False, False, 0)

        # ---------------------------------------------------------------- Colors
        colors = c.vbox()
        colors.pack_start(c.label("Chọn độ sâu màu cho phiên từ xa."), False, False, 0)
        self.bpp = c.combo(COLOR_DEPTH_LABELS)
        self.bpp.set_halign(Gtk.Align.START)
        colors.pack_start(self.bpp, False, False, 0)
        self.pack_start(c.group("Màu sắc", colors), False, False, 0)

        # ------------------------------------------------------------- linh tinh
        self.connection_bar = c.check(
            "Hiện thanh _kết nối khi dùng toàn màn hình"
        )
        self.pack_start(self.connection_bar, False, False, 0)

        self.pin_bar = c.check("_Ghim thanh kết nối")
        self.pin_bar.set_margin_start(c.INDENT + c.SPACING)
        self.connection_bar.connect(
            "toggled",
            lambda btn: self.pin_bar.set_sensitive(btn.get_active()),
        )
        self.pack_start(self.pin_bar, False, False, 0)

    # --------------------------------------------------------------- nạp / ghi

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
            # mstsc vẫn giữ lại kích thước cửa sổ gần nhất trong file.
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

    # ------------------------------------------------------------------ nội bộ

    def _on_scale(self, scale) -> None:
        index = int(scale.get_value())
        if index >= _FULLSCREEN_INDEX:
            self.size_label.set_text("Toàn màn hình")
        else:
            w, h = _STEPS[index]
            self.size_label.set_text(f"{w} x {h} điểm ảnh")


def _nearest_step(width: int, height: int) -> int:
    """Nấc gần nhất với kích thước trong file; file có thể ghi cỡ bất kỳ."""
    best, best_delta = 0, None
    for i, (w, h) in enumerate(_STEPS):
        delta = abs(w - width) + abs(h - height)
        if best_delta is None or delta < best_delta:
            best, best_delta = i, delta
    return best
