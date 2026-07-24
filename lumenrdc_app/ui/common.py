"""Mấy tiện ích nhỏ để dựng layout giống hộp thoại Windows.

GTK không có sẵn khái niệm "group box có tiêu đề in đậm và nội dung thụt
vào" như Win32, nên :func:`group` dựng lại bằng Gtk.Frame + label in đậm.
"""

from __future__ import annotations

import os

from gi.repository import Gtk

from .. import APP_ID

# Khoảng cách chuẩn, chọn cho gần tỉ lệ của hộp thoại Windows.
SPACING = 6
MARGIN = 12
INDENT = 12

# Tên biểu tượng ứng dụng, khớp với Icon= trong file .desktop.
APP_ICON = APP_ID

def apply_theme_class(window: Gtk.Window) -> None:
    """Gắn lớp "mstsc" cho một cửa sổ.

    Chỉ có một bảng màu: bản sáng của Windows 11. mstsc trên Windows không có
    dark mode, nên ở đây cũng không — desktop có để tối thì giao diện vẫn sáng
    (xem ``app._force_light_theme`` để hiểu vì sao phải ép cả theme GTK).
    """
    window.get_style_context().add_class("lumenrdc")


def apply_window_icon(window: Gtk.Window) -> None:
    """Đặt biểu tượng riêng của ứng dụng cho cửa sổ.

    Cài rồi thì biểu tượng đã nằm trong theme hicolor nên gọi theo tên là đủ.
    Chạy thẳng từ mã nguồn thì chưa có trong theme, lúc đó nạp trực tiếp file
    SVG trong ``packaging/icons``. Không có cả hai thì lùi về biểu tượng chung
    của theme để cửa sổ không bị trống.
    """
    theme = Gtk.IconTheme.get_default()
    if theme is not None and theme.has_icon(APP_ICON):
        window.set_icon_name(APP_ICON)
        return

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    path = os.path.join(repo_root, "packaging", "icons", f"{APP_ICON}.svg")
    if os.path.isfile(path):
        try:
            window.set_icon_from_file(path)
            return
        except Exception:
            pass
    window.set_icon_name("preferences-desktop-remote-desktop")


def group(title: str, child: Gtk.Widget) -> Gtk.Frame:
    """Group box: tiêu đề in đậm, nội dung thụt vào trong khung."""
    frame = Gtk.Frame()
    title_label = Gtk.Label()
    title_label.set_markup(f"<b>{escape(title)}</b>")
    frame.set_label_widget(title_label)
    frame.set_shadow_type(Gtk.ShadowType.NONE)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=SPACING)
    box.set_margin_start(INDENT)
    box.set_margin_end(SPACING)
    box.set_margin_top(SPACING)
    box.set_margin_bottom(SPACING)
    box.add(child)
    frame.add(box)
    return frame


def escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )


def vbox(spacing: int = SPACING, margin: int = 0) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    if margin:
        set_margins(box, margin)
    return box


def hbox(spacing: int = SPACING, margin: int = 0) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)
    if margin:
        set_margins(box, margin)
    return box


def set_margins(widget: Gtk.Widget, margin: int) -> None:
    widget.set_margin_start(margin)
    widget.set_margin_end(margin)
    widget.set_margin_top(margin)
    widget.set_margin_bottom(margin)


def label(text: str, *, wrap: bool = False, xalign: float = 0.0) -> Gtk.Label:
    lbl = Gtk.Label(label=text)
    lbl.set_xalign(xalign)
    if wrap:
        lbl.set_line_wrap(True)
        lbl.set_max_width_chars(52)
    return lbl


def field_row(text: str, widget: Gtk.Widget, size_group: Gtk.SizeGroup | None = None):
    """Một dòng "Nhãn:  [widget]" với nhãn có phím tắt trỏ vào widget."""
    row = hbox()
    lbl = Gtk.Label()
    lbl.set_text_with_mnemonic(text)
    lbl.set_xalign(0.0)
    lbl.set_mnemonic_widget(widget)
    if size_group is not None:
        size_group.add_widget(lbl)
    row.pack_start(lbl, False, False, 0)
    row.pack_start(widget, True, True, 0)
    return row


def combo(pairs: list[tuple[int, str]]) -> Gtk.ComboBoxText:
    """Combo chỉ đọc, id là giá trị số dạng chuỗi."""
    cb = Gtk.ComboBoxText()
    for value, text in pairs:
        cb.append(str(value), text)
    return cb


# Model của ô Computer: cột 0 là địa chỉ thật (cũng là chữ đổ vào ô nhập), cột
# 1 là markup để vẽ trong danh sách thả xuống. Tách hai cột vì máy đã có hồ sơ
# được in đậm, mà markup thì không được lọt vào ô nhập.
HOST_VALUE, HOST_MARKUP = 0, 1


def host_combo() -> Gtk.ComboBox:
    """Ô "Computer": combo có ô nhập, kèm lớp CSS cho nút mũi tên dính liền.

    Không có lớp này thì nút mũi tên rơi vào rule nút thường trong style.css và
    nở ra thành một ô trắng rỗng rộng bằng nút Save.

    Không dùng Gtk.ComboBoxText vì nó chỉ có một cột text, không in đậm riêng
    từng dòng được.
    """
    store = Gtk.ListStore(str, str)
    cb = Gtk.ComboBox.new_with_model_and_entry(store)
    cb.set_entry_text_column(HOST_VALUE)
    renderer = Gtk.CellRendererText()
    cb.pack_start(renderer, True)
    cb.add_attribute(renderer, "markup", HOST_MARKUP)
    cb.get_style_context().add_class("lumen-combo-entry")
    return cb


def fill_host_combo(cb: Gtk.ComboBox, current: str) -> None:
    """Đổ danh sách máy đã kết nối vào combo rồi đặt lại chữ đang nhập.

    Danh sách gộp MRU và các máy đã có hồ sơ, để mọi máy từng dùng đều chọn
    lại được; máy đã có hồ sơ in đậm để phân biệt "đã từng kết nối" với "đã lưu
    thiết lập". Đặt text sau cùng vì xoá model cũng xoá chữ trong ô nhập.
    """
    from .. import config, profiles

    store = cb.get_model()
    store.clear()
    saved = profiles.hosts()
    saved_lower = {h.lower() for h in saved}

    seen: set[str] = set()
    items = list(config.load_recent()) + saved
    if current and current.lower() not in {i.lower() for i in items}:
        items.insert(0, current)
    for item in items:
        if not item or item.lower() in seen:
            continue
        seen.add(item.lower())
        label = escape(item)
        if item.lower() in saved_lower:
            label = f"<b>{label}</b>"
        store.append([item, label])
    cb.get_child().set_text(current or "")


def host_combo_text(cb: Gtk.ComboBox) -> str:
    return cb.get_child().get_text().strip()


def attach_host_menu(cb: Gtk.ComboBox, window) -> None:
    """Thêm mục quản lý máy vào menu chuột phải của ô Computer.

    Dùng tín hiệu ``populate-popup`` của Gtk.Entry thay vì tự bắt nút chuột:
    như vậy Cut/Copy/Paste vẫn còn, mục của ta nối thêm phía dưới — giống cách
    Windows thêm mục vào menu ngữ cảnh sẵn có.

    ``window`` là cửa sổ chính; cần ``export_profile``, ``forget_profile`` và
    ``forget_host``.
    """
    from .. import profiles

    def on_populate(entry, menu):
        host = entry.get_text().strip()
        if not host or not isinstance(menu, Gtk.Menu):
            return
        menu.append(Gtk.SeparatorMenuItem())

        export = Gtk.MenuItem(label="Export settings to an .rdp file...")
        export.set_sensitive(profiles.exists(host))
        export.connect("activate", lambda *_: window.export_profile(host))
        menu.append(export)

        forget = Gtk.MenuItem(label="Delete saved settings for this computer")
        forget.set_sensitive(profiles.exists(host))
        forget.connect("activate", lambda *_: window.forget_profile(host))
        menu.append(forget)

        drop = Gtk.MenuItem(label="Remove from the list")
        drop.connect("activate", lambda *_: window.forget_host(host))
        menu.append(drop)

        menu.show_all()

    cb.get_child().connect("populate-popup", on_populate)


def combo_get(cb: Gtk.ComboBoxText, default: int = 0) -> int:
    active = cb.get_active_id()
    try:
        return int(active)
    except (TypeError, ValueError):
        return default


def combo_set(cb: Gtk.ComboBoxText, value: int) -> None:
    if not cb.set_active_id(str(value)):
        cb.set_active(0)


def check(text: str) -> Gtk.CheckButton:
    btn = Gtk.CheckButton()
    btn.set_label(text)
    btn.set_use_underline(True)
    return btn


def button(text: str, callback=None, *args) -> Gtk.Button:
    btn = Gtk.Button()
    btn.set_label(text)
    btn.set_use_underline(True)
    if callback is not None:
        btn.connect("clicked", callback, *args)
    return btn


def right_aligned(*widgets: Gtk.Widget) -> Gtk.Box:
    box = hbox()
    box.pack_end(widgets[-1], False, False, 0)
    for w in reversed(widgets[:-1]):
        box.pack_end(w, False, False, 0)
    return box


def app_image(pixel_size: int = 48) -> Gtk.Image:
    """Ảnh biểu tượng ứng dụng, dùng cho phần đầu hộp thoại."""
    theme = Gtk.IconTheme.get_default()
    if theme is not None and theme.has_icon(APP_ICON):
        image = Gtk.Image.new_from_icon_name(APP_ICON, Gtk.IconSize.DIALOG)
        image.set_pixel_size(pixel_size)
        return image

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    path = os.path.join(repo_root, "packaging", "icons", f"{APP_ICON}.svg")
    if os.path.isfile(path):
        try:
            from gi.repository import GdkPixbuf

            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(
                path, pixel_size, pixel_size
            )
            return Gtk.Image.new_from_pixbuf(pixbuf)
        except Exception:
            pass
    return icon("preferences-desktop-remote-desktop")


def icon(name: str, size=Gtk.IconSize.DIALOG) -> Gtk.Image:
    """Icon theo tên, có đường lui nếu theme thiếu biểu tượng."""
    theme = Gtk.IconTheme.get_default()
    for candidate in (name, "computer", "network-server"):
        if theme.has_icon(candidate):
            return Gtk.Image.new_from_icon_name(candidate, size)
    return Gtk.Image.new_from_icon_name("image-missing", size)


def dim(text: str) -> Gtk.Label:
    """Dòng chú thích chữ nhỏ, mờ."""
    lbl = Gtk.Label()
    lbl.set_markup(f"<small>{escape(text)}</small>")
    lbl.set_xalign(0.0)
    lbl.set_line_wrap(True)
    lbl.set_max_width_chars(52)
    lbl.get_style_context().add_class("dim-label")
    return lbl
