"""Tab About — dựng lại hộp thoại About của RichNote, nhưng là một tab.

Bố cục bám theo bản web: dải đầu màu gradient (logo, tên, phiên bản, một câu
giới thiệu), rồi tới các chip tính năng, khối "Developer" gồm mấy dòng bấm
được, khối ủng hộ có hai mã QR, và một dòng chân trang.

GTK3 CSS không có ``flex``/``text-transform``/``letter-spacing`` nên phần chữ
đi bằng Pango markup, còn CSS chỉ lo màu nền, bo góc và khoảng đệm (xem khối
``.mstsc-about-*`` trong style.css). Nội dung dài hơn chiều cao cửa sổ nên tab
này là một ScrolledWindow.
"""

from __future__ import annotations

import os

from gi.repository import Gtk

from ... import APP_NAME, __version__
from ...settings import Settings
from .. import common as c

# Chữ hiển thị để tiếng Anh cho khớp phần còn lại của giao diện (mstsc gốc
# cũng tiếng Anh); chỉ chú thích trong mã là tiếng Việt.
DEVELOPER = "Nguyễn Hữu Đức"
DEVELOPER_ROLE = "Software Developer · VIETIS"
EMAIL = "duc.nguyenhuu@vietis.com.vn"
PHONE = "0964589910"
PHONE_TEXT = "0964 589 910"

TAGLINE = "Windows Remote Desktop Connection, rebuilt for Linux"
DEVELOPER_TITLE = "Developer"
DONATE_TITLE = "♥ Support the developer"
DONATE_TEXT = (
    "If mstsc saves you a trip back to Windows, a small coffee keeps it "
    "improving. Thank you! 🙏"
)
FOOTER = "Made with ♥ in Vietnam"

# Chip tính năng: đúng những gì bản này làm được, không hứa quá.
FEATURES = [
    "FreeRDP 2 & 3",
    ".rdp files",
    "Profiles",
    "Keyring",
    "Multi-monitor",
    "Embedded session",
    "Trusted certs",
]

# Tên biểu tượng theo theme, kèm đường lui vì không theme nào có đủ.
ICON_PERSON = ("avatar-default-symbolic", "system-users-symbolic", "contact-new")
ICON_MAIL = ("mail-unread-symbolic", "mail-send-symbolic", "emblem-mail")
ICON_PHONE = ("call-start-symbolic", "phone-symbolic", "user-available")

ASSETS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

# Hai mã QR: nhãn, tên file trong assets.
DONATE_QR = [("Bank", "qr-bank.png"), ("PayPal", "qr-paypal.png")]

# Hai mã QR phải nằm vừa một hàng trong cột nội dung, trừ lề và khoảng giữa.
QR_SIZE = 118

# Cột nội dung không kéo dài vô tận khi phóng to cửa sổ: chặn ở 420px rồi căn
# giữa. Cửa sổ lúc mở tuỳ chọn rộng 470px nên mặc định vừa đủ, phóng to thì
# phần thừa chia đều hai bên thay vì kéo giãn mấy dòng liên hệ.
CONTENT_MAX_WIDTH = 420

# Khoảng đệm: PAD_CARD cho bên trong các khối, GAP giữa các khối.
PAD_CARD = 14
GAP = 16


def asset(name: str) -> str:
    return os.path.join(ASSETS, name)


def _chip_width(text: str) -> int:
    """Ước lượng bề ngang một chip: chữ nhỏ ~6.5px mỗi ký tự, cộng padding hai
    bên trong CSS và khoảng cách tới chip kế bên."""
    return int(len(text) * 6.5) + 24 + 6


def _symbolic(names: tuple[str, ...]) -> Gtk.Image:
    """Biểu tượng nhỏ đầu dòng, thử lần lượt cho tới khi theme có cái nào."""
    theme = Gtk.IconTheme.get_default()
    for name in names:
        if theme is not None and theme.has_icon(name):
            image = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
            image.set_pixel_size(16)
            return image
    image = Gtk.Image.new_from_icon_name("image-missing", Gtk.IconSize.BUTTON)
    image.set_pixel_size(16)
    return image


class AboutTab(Gtk.ScrolledWindow):
    def __init__(self, host):
        super().__init__()
        self.host_window = host
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.get_style_context().add_class("mstsc-about")

        # Cột nội dung: rộng cố định rồi căn giữa. set_size_request đặt bề rộng
        # tối thiểu, halign=CENTER giữ cho nó không nở theo cửa sổ — hai cái
        # cộng lại thành "max-width + căn giữa" của CSS.
        column = c.vbox(spacing=GAP)
        column.set_size_request(CONTENT_MAX_WIDTH, -1)
        column.set_halign(Gtk.Align.CENTER)
        c.set_margins(column, GAP)

        column.pack_start(self._hero(), False, False, 0)
        column.pack_start(self._chips(), False, False, 0)
        column.pack_start(self._developer(), False, False, 0)
        column.pack_start(self._donate(), False, False, 0)
        column.pack_start(self._footer(), False, False, 0)

        self.add(column)

    # ------------------------------------------------------------------ dựng UI

    def _hero(self) -> Gtk.Widget:
        # Gtk.Box không đọc padding trong CSS, mà margin thì nằm NGOÀI nền —
        # đặt thẳng lên hộp mang gradient là chữ dính sát mép. Nên lồng: hộp
        # ngoài giữ nền, hộp trong giữ margin, thành ra padding.
        hero = c.vbox(spacing=c.SPACING)
        c.set_margins(hero, PAD_CARD + 6)
        hero.set_margin_bottom(PAD_CARD + 8)

        frame = c.vbox(spacing=0)
        frame.get_style_context().add_class("mstsc-about-hero")
        frame.add(hero)

        logo = c.app_image(56)
        # Không có halign thì Gtk.Image căng hết bề ngang và cái nền trắng bo
        # góc của nó phủ luôn dải gradient.
        logo.set_halign(Gtk.Align.CENTER)
        logo.get_style_context().add_class("mstsc-about-logo")
        hero.pack_start(logo, False, False, 0)

        title = Gtk.Label()
        title.set_markup(
            f"<span size='x-large' weight='bold'>{c.escape(APP_NAME)}</span>"
        )
        hero.pack_start(title, False, False, 0)

        # Chip phiên bản: căn giữa bằng hộp ngang, để nền chỉ ôm vừa chữ chứ
        # không kéo dài hết dải.
        version = Gtk.Label()
        version.set_markup(f"<small><b>v{c.escape(__version__)}</b></small>")
        version.get_style_context().add_class("mstsc-about-ver")
        row = c.hbox()
        row.set_halign(Gtk.Align.CENTER)
        row.pack_start(version, False, False, 0)
        hero.pack_start(row, False, False, 0)

        tagline = Gtk.Label()
        tagline.set_markup(f"<small>{c.escape(TAGLINE)}</small>")
        tagline.set_line_wrap(True)
        tagline.set_justify(Gtk.Justification.CENTER)
        tagline.set_max_width_chars(46)
        hero.pack_start(tagline, False, False, 0)
        return frame

    def _chips(self) -> Gtk.Widget:
        """Chip tính năng, tự xuống dòng và mỗi hàng căn giữa.

        Không dùng Gtk.FlowBox: nó chia cột đều theo chip rộng nhất nên mấy
        chip ngắn bị đẩy ra xa nhau, trông thưa thớt. Ở đây bề rộng cột đã cố
        định (CONTENT_MAX_WIDTH) nên tự gói theo bề rộng ước lượng là đủ.
        """
        box = c.vbox(spacing=6)
        box.get_style_context().add_class("mstsc-about-chips")

        row = self._chip_row()
        used = 0
        for text in FEATURES:
            width = _chip_width(text)
            if used and used + width > CONTENT_MAX_WIDTH:
                box.pack_start(row, False, False, 0)
                row = self._chip_row()
                used = 0
            chip = Gtk.Label()
            chip.set_markup(f"<small>{c.escape(text)}</small>")
            chip.get_style_context().add_class("mstsc-about-chip")
            row.pack_start(chip, False, False, 0)
            used += width
        if row.get_children():
            box.pack_start(row, False, False, 0)
        return box

    @staticmethod
    def _chip_row() -> Gtk.Box:
        row = c.hbox(spacing=6)
        row.set_halign(Gtk.Align.CENTER)
        return row

    def _developer(self) -> Gtk.Widget:
        rows = c.vbox(spacing=2)
        c.set_margins(rows, 8)
        rows.pack_start(self._name_row(), False, False, 0)
        rows.pack_start(
            self._link_row(ICON_MAIL, EMAIL, f"mailto:{EMAIL}"), False, False, 0
        )
        rows.pack_start(
            self._link_row(ICON_PHONE, PHONE_TEXT, f"tel:{PHONE}"), False, False, 0
        )
        return self._section(DEVELOPER_TITLE, rows)

    def _section(self, title: str, child: Gtk.Widget) -> Gtk.Widget:
        """Tiêu đề nhỏ mờ, bên dưới là một thẻ bo góc — như .about-h3 +
        .about-rows của bản web. Không dùng common.group vì Gtk.Frame vẽ nhãn
        đè lên viền, nhìn gãy khi viền đã bo tròn."""
        box = c.vbox(spacing=6)
        head = Gtk.Label()
        head.set_markup(f"<small><b>{c.escape(title)}</b></small>")
        head.set_xalign(0.0)
        head.get_style_context().add_class("mstsc-about-h3")
        box.pack_start(head, False, False, 0)

        card = c.vbox(spacing=0)
        card.get_style_context().add_class("mstsc-about-card")
        card.add(child)
        box.pack_start(card, False, False, 0)
        return box

    def _name_row(self) -> Gtk.Widget:
        row = c.hbox(spacing=10)
        row.get_style_context().add_class("mstsc-about-row")
        row.pack_start(_symbolic(ICON_PERSON), False, False, 0)
        text = Gtk.Label()
        text.set_markup(
            f"<b>{c.escape(DEVELOPER)}</b>\n"
            f"<small>{c.escape(DEVELOPER_ROLE)}</small>"
        )
        text.set_xalign(0.0)
        row.pack_start(text, True, True, 0)
        return row

    def _link_row(self, icon_names: tuple[str, ...], text: str, uri: str) -> Gtk.Widget:
        """Một dòng bấm được. Dùng nút phẳng thay Gtk.LinkButton để khỏi bị
        gạch chân và để canh lề giống mấy dòng còn lại."""
        content = c.hbox(spacing=10)
        content.pack_start(_symbolic(icon_names), False, False, 0)
        lbl = Gtk.Label(label=text)
        lbl.set_xalign(0.0)
        lbl.set_ellipsize(3)             # Pango.EllipsizeMode.END
        lbl.get_style_context().add_class("mstsc-about-link")
        content.pack_start(lbl, True, True, 0)

        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.add(content)
        btn.set_tooltip_text(uri)
        btn.get_style_context().add_class("mstsc-about-row")
        btn.connect("clicked", self._on_open, uri)
        return btn

    def _donate(self) -> Gtk.Widget:
        # Lồng hai lớp vì lý do như _hero: nền ở ngoài, margin ở trong.
        box = c.vbox(spacing=10)
        c.set_margins(box, PAD_CARD)

        frame = c.vbox(spacing=0)
        frame.get_style_context().add_class("mstsc-about-donate")
        frame.add(box)

        head = Gtk.Label()
        head.set_markup(f"<b>{c.escape(DONATE_TITLE)}</b>")
        head.get_style_context().add_class("mstsc-about-donate-head")
        box.pack_start(head, False, False, 0)

        text = Gtk.Label()
        text.set_markup(f"<small>{c.escape(DONATE_TEXT)}</small>")
        text.set_line_wrap(True)
        text.set_justify(Gtk.Justification.CENTER)
        text.set_max_width_chars(42)
        box.pack_start(text, False, False, 0)

        # Hai mã QR luôn nằm trên một hàng, hình nào thiếu file thì bỏ qua hẳn
        # thay vì để lại ô trống.
        qr_row = c.hbox(spacing=PAD_CARD)
        qr_row.set_halign(Gtk.Align.CENTER)
        qr_row.set_margin_top(2)
        for caption, filename in DONATE_QR:
            item = self._qr_item(caption, filename)
            if item is not None:
                qr_row.pack_start(item, False, False, 0)
        if qr_row.get_children():
            box.pack_start(qr_row, False, False, 0)
        return frame

    def _qr_item(self, caption: str, filename: str) -> Gtk.Widget | None:
        path = asset(filename)
        if not os.path.isfile(path):
            return None
        try:
            from gi.repository import GdkPixbuf

            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(path, QR_SIZE, QR_SIZE)
        except Exception:
            return None

        item = c.vbox(spacing=6)
        image = Gtk.Image.new_from_pixbuf(pixbuf)
        image.get_style_context().add_class("mstsc-about-qr")
        item.pack_start(image, False, False, 0)
        cap = Gtk.Label()
        cap.set_markup(f"<small><b>{c.escape(caption)}</b></small>")
        cap.get_style_context().add_class("mstsc-about-qr-cap")
        item.pack_start(cap, False, False, 0)
        return item

    def _footer(self) -> Gtk.Widget:
        foot = Gtk.Label()
        foot.set_markup(f"<small>{c.escape(FOOTER)}</small>")
        foot.get_style_context().add_class("dim-label")
        foot.set_margin_top(2)
        foot.set_margin_bottom(GAP)
        return foot

    # ------------------------------------------------------------------ nội bộ

    def _on_open(self, _button, uri: str) -> None:
        try:
            Gtk.show_uri_on_window(self.host_window, uri, Gtk.get_current_event_time())
        except Exception:
            # Không có trình xử lý mailto:/tel: thì thôi, đừng làm sập hộp thoại.
            pass

    # --------------------------------------------------------------- nạp / ghi

    # Tab này chỉ để đọc, nhưng main_window duyệt qua mọi tab nên vẫn phải có
    # đủ hai phương thức.

    def load(self, st: Settings) -> None:
        pass

    def store(self, st: Settings) -> None:
        pass
