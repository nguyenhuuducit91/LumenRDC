"""Mấy tiện ích nhỏ để dựng layout giống hộp thoại Windows.

GTK không có sẵn khái niệm "group box có tiêu đề in đậm và nội dung thụt
vào" như Win32, nên :func:`group` dựng lại bằng Gtk.Frame + label in đậm.
"""

from __future__ import annotations

from gi.repository import Gtk

# Khoảng cách chuẩn, chọn cho gần tỉ lệ của hộp thoại Windows.
SPACING = 6
MARGIN = 12
INDENT = 12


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
