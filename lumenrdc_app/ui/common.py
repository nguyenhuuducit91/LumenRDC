"""Small helpers for building a layout like a Windows dialog.

GTK has no built-in notion of a "group box with a bold title and indented
content" like Win32, so :func:`group` rebuilds it with a Gtk.Frame + a bold label.
"""

from __future__ import annotations

import os

from gi.repository import Gtk

from .. import APP_ID

# Standard spacing, chosen to approximate a Windows dialog's proportions.
SPACING = 6
MARGIN = 12
INDENT = 12

# The application icon name, matching Icon= in the .desktop file.
APP_ICON = APP_ID

def apply_theme_class(window: Gtk.Window) -> None:
    """Add the "lumenrdc" style class to a window.

    There's only one palette: the Windows 11 light look. mstsc on Windows has no
    dark mode, so neither do we — on a dark desktop the interface stays light
    (see ``app._force_light_theme`` for why the GTK theme must be forced too).
    """
    window.get_style_context().add_class("lumenrdc")


def apply_window_icon(window: Gtk.Window) -> None:
    """Set the app's own icon on a window.

    Once installed, the icon is in the hicolor theme so calling it by name is
    enough. Run straight from source it isn't in the theme yet, so load the SVG
    file in ``packaging/icons`` directly. With neither, fall back to a generic
    theme icon so the window isn't blank.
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
    """Group box: a bold title with the content indented inside the frame."""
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
    """A "Label:  [widget]" row where the label's mnemonic points at the widget."""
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
    """A read-only combo whose id is the numeric value as a string."""
    cb = Gtk.ComboBoxText()
    for value, text in pairs:
        cb.append(str(value), text)
    return cb


# The Computer field's model: column 0 is the real address (also the text put
# into the entry), column 1 is markup for drawing in the drop-down list. Two
# columns because machines with a profile are bold, and markup must not leak
# into the entry.
HOST_VALUE, HOST_MARKUP = 0, 1


def host_combo() -> Gtk.ComboBox:
    """The "Computer" field: a combo with an entry, plus a CSS class for the
    attached arrow button.

    Without this class the arrow button falls under the ordinary-button rule in
    style.css and expands into an empty white box as wide as the Save button.

    Not Gtk.ComboBoxText, because that has only one text column and can't bold
    individual rows.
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
    """Fill the combo with the list of connected machines, then restore the entry text.

    The list merges the MRU and the machines that have a profile, so every
    machine ever used can be reselected; profiled machines are bold to tell "ever
    connected" apart from "settings saved". The text is set last because clearing
    the model also clears the entry text.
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
    """Add machine-management items to the Computer field's right-click menu.

    Uses Gtk.Entry's ``populate-popup`` signal rather than catching the mouse
    button ourselves: this keeps Cut/Copy/Paste and appends our items below —
    the way Windows adds items to an existing context menu.

    ``window`` is the main window; it needs ``export_profile``,
    ``forget_profile`` and ``forget_host``.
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
    """The application icon as an image, used at the top of the dialog."""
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
    """An icon by name, with a fallback if the theme lacks it."""
    theme = Gtk.IconTheme.get_default()
    for candidate in (name, "computer", "network-server"):
        if theme.has_icon(candidate):
            return Gtk.Image.new_from_icon_name(candidate, size)
    return Gtk.Image.new_from_icon_name("image-missing", size)


def dim(text: str) -> Gtk.Label:
    """A small, dimmed caption line."""
    lbl = Gtk.Label()
    lbl.set_markup(f"<small>{escape(text)}</small>")
    lbl.set_xalign(0.0)
    lbl.set_line_wrap(True)
    lbl.set_max_width_chars(52)
    lbl.get_style_context().add_class("dim-label")
    return lbl
