"""Gtk.Application: dựng Settings ban đầu từ tham số dòng lệnh rồi mở cửa sổ."""

from __future__ import annotations

import os

from gi.repository import Gio, GLib, Gtk

from .. import APP_ID, APP_NAME, config, creds
from ..cli import Options
from ..settings import Settings
from . import dialogs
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
            dialogs.show_error(self.window, "Không mở được file", load_error)
        elif self.options.auto_connect:
            GLib.idle_add(self.window.on_connect)

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        GLib.set_prgname("mstsc")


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
    if opts.prompt:
        st.prompt_for_credentials = True
        st.password = None
