"""Gtk.Application: dựng Settings ban đầu từ tham số dòng lệnh rồi mở cửa sổ."""

from __future__ import annotations

import os

from gi.repository import Gdk, Gio, GLib, Gtk

from .. import APP_ID, APP_NAME, WM_CLASS, config, creds, env
from ..cli import Options
from ..settings import Settings
from . import common, dialogs
from .main_window import MainWindow


class Application(Gtk.Application):
    def __init__(self, options: Options | None = None):
        # NON_UNIQUE: mstsc cho phép mở nhiều cửa sổ kết nối cùng lúc.
        super().__init__(
            application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE
        )
        self.options = options or Options()
        self.window: MainWindow | None = None

    def do_activate(self) -> None:
        if self.window is not None:
            self.window.present()
            return

        settings, load_error = _initial_settings(self.options)
        self.window = MainWindow(self, settings, public=self.options.public)
        self.window.load_settings(settings)
        self.window.show_all()
        self.window.notebook.hide()

        if self.options.edit:
            self.window.options_btn.set_active(True)
        if load_error:
            dialogs.show_error(self.window, "Cannot open file", load_error)
        elif self.options.open_file:
            # Desktop action "Open a connection file...": vào thẳng hộp thoại
            # chọn file, cửa sổ chính vẫn nằm sau đó.
            GLib.idle_add(self.window.on_open)
        elif self.options.auto_connect:
            GLib.idle_add(self.window.on_connect)

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        GLib.set_prgname(WM_CLASS)
        _install_css()


def _install_css() -> None:
    """Nạp style.css để ép metric giống Windows 11.

    Bỏ qua nếu LUMENRDC_NATIVE_THEME được đặt (giữ nguyên giao diện GTK gốc) hoặc
    nếu không có màn hình (chạy test headless). Provider dùng mức APPLICATION
    nên vẫn thấp hơn CSS người dùng đặt tay và không đụng ứng dụng khác.
    """
    if env("NATIVE_THEME"):
        return
    screen = Gdk.Screen.get_default()
    if screen is None:
        return
    css_path = os.path.join(os.path.dirname(__file__), "style.css")
    if not os.path.isfile(css_path):
        return
    provider = Gtk.CssProvider()
    try:
        provider.load_from_path(css_path)
    except GLib.Error:
        return
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    _force_light_theme()


def _force_light_theme() -> None:
    """Luôn dùng giao diện sáng, y như mstsc trên Windows.

    style.css chỉ tô những widget ta dựng; popup combo, tree, thanh cuộn… vẫn
    lấy màu từ theme GTK. Desktop để theme tối thì chữ tối của ta rơi trên nền
    tối của chúng, đọc không nổi — nên ép GTK render bản sáng cho *riêng tiến
    trình này*. Không đụng tới thiết lập chung của desktop.
    """
    settings = Gtk.Settings.get_default()
    if settings is None:
        return
    settings.set_property("gtk-application-prefer-dark-theme", False)
    name = settings.get_property("gtk-theme-name") or ""
    if name.endswith("-dark"):
        settings.set_property("gtk-theme-name", name[: -len("-dark")])


def _initial_settings(opts: Options) -> tuple[Settings, str | None]:
    """Settings khởi đầu: file được chỉ định, hoặc Default.rdp, hoặc mặc định."""
    error = None
    settings = None

    if opts.path:
        try:
            settings = Settings.load(opts.path)
        except OSError as exc:
            error = f"{opts.path}\n\n{exc.strerror or exc}"

    if settings is None and not opts.path:
        default_path = config.default_rdp_path()
        if os.path.isfile(default_path):
            try:
                settings = Settings.load(default_path)
                # Default.rdp chỉ là giá trị khởi đầu, không phải file đang mở:
                # Save vẫn phải hỏi tên như với một kết nối mới.
                settings.rdp.path = None
            except OSError:
                settings = None

    if settings is None:
        settings = Settings.new_default()

    _apply_overrides(settings, opts)

    if not opts.public:
        settings.password = creds.load(settings)
        settings.save_credentials = settings.password is not None
    return settings, error


def _apply_overrides(st: Settings, opts: Options) -> None:
    """Tham số dòng lệnh đè lên giá trị đọc từ file."""
    if opts.server:
        st.full_address = opts.server
    if opts.width and opts.height:
        st.desktopwidth = opts.width
        st.desktopheight = opts.height
        st.fullscreen = False
    if opts.fullscreen:
        st.fullscreen = True
    if opts.multimon:
        st.use_multimon = True
    if opts.span:
        st.rdp.set_bool("span monitors", True)
    if opts.admin:
        st.administrative_session = True
    if opts.restricted_admin:
        st.restricted_admin = True
    if opts.prompt:
        st.prompt_for_credentials = True
        st.password = None
