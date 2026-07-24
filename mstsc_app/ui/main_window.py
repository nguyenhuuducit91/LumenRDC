"""Cửa sổ chính — hộp thoại Remote Desktop Connection.

Ban đầu chỉ hiện ô "Máy tính" và "Tên đăng nhập"; bấm "Hiện tuỳ chọn" mới
mở ra năm tab, đúng như mstsc. Hai chế độ dùng widget riêng nên khi chuyển
qua lại ta ghi model rồi nạp lại — model là nơi duy nhất giữ sự thật.
"""

from __future__ import annotations

import os
import threading

from gi.repository import Gdk, GLib, Gtk

from .. import APP_NAME, certs, config, creds, freerdp
from .. import settings as S
from ..session import Session
from ..settings import Settings, default_rdp_dir
from . import common as c
from . import dialogs
from . import embed
from .tabs import (
    AdvancedTab,
    DisplayTab,
    ExperienceTab,
    GeneralTab,
    LocalResourcesTab,
)

COLLAPSED_SIZE = (430, -1)
EXPANDED_SIZE = (470, 620)


class MainWindow(Gtk.ApplicationWindow):
    def __init__(
        self,
        application,
        settings: Settings | None = None,
        *,
        public: bool = False,
    ):
        super().__init__(application=application, title=APP_NAME)
        self.settings = settings or Settings.new_default()
        self.session: Session | None = None
        self._session_window = None      # cửa sổ phiên nhúng (chế độ MSTSC_EMBED)
        # Chế độ /public: không đụng tới keyring lẫn lịch sử máy đã kết nối.
        self.public = public
        self._connecting = False

        self.set_resizable(True)
        self.set_default_size(*COLLAPSED_SIZE)
        self.set_icon_name("preferences-desktop-remote-desktop")
        self._apply_style_classes()

        root = c.vbox(spacing=0)
        self.add(root)

        self.info = Gtk.InfoBar()
        self.info.set_no_show_all(True)
        self.info_label = c.label("")
        self.info.get_content_area().add(self.info_label)
        self.info.connect("response", lambda bar, _r: bar.hide())
        self.info.set_show_close_button(True)
        root.pack_start(self.info, False, False, 0)

        root.pack_start(self._build_header(), False, False, 0)
        self.simple = _SimplePanel(self)
        root.pack_start(self.simple, False, False, 0)

        self.notebook = Gtk.Notebook()
        self.notebook.set_no_show_all(True)
        c.set_margins(self.notebook, c.SPACING)
        self.tabs = [
            (GeneralTab(self), "_General"),
            (DisplayTab(self), "_Display"),
            (LocalResourcesTab(self), "_Local Resources"),
            (ExperienceTab(self), "E_xperience"),
            (AdvancedTab(self), "_Advanced"),
        ]
        for tab, title in self.tabs:
            label = Gtk.Label()
            label.set_text_with_mnemonic(title)
            self.notebook.append_page(tab, label)
        root.pack_start(self.notebook, True, True, 0)

        root.pack_start(self._build_actions(), False, False, 0)

        self.connect("delete-event", self._on_delete)
        self.connect("key-press-event", self._on_key_press)
        self.simple.load(self.settings)

    # ------------------------------------------------------------------ dựng UI

    def _apply_style_classes(self) -> None:
        """Đánh dấu cửa sổ để style.css nhận diện; thêm .dark nếu theme tối."""
        ctx = self.get_style_context()
        ctx.add_class("mstsc")
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None and gtk_settings.get_property(
            "gtk-application-prefer-dark-theme"
        ):
            ctx.add_class("dark")

    def _build_header(self) -> Gtk.Widget:
        box = c.hbox(spacing=c.MARGIN, margin=c.MARGIN)
        box.pack_start(c.icon("preferences-desktop-remote-desktop"), False, False, 0)
        title = Gtk.Label()
        title.set_markup(
            "<span size='large'>Remote Desktop</span>\n"
            "<span size='x-large' weight='bold'>Connection</span>"
        )
        title.set_xalign(0.0)
        title.get_style_context().add_class("mstsc-title")
        box.pack_start(title, True, True, 0)
        return box

    def _build_actions(self) -> Gtk.Widget:
        box = c.hbox(margin=c.MARGIN)
        self.options_btn = Gtk.ToggleButton()
        self.options_btn.set_label("Hiện _tuỳ chọn")
        self.options_btn.set_use_underline(True)
        self.options_btn.connect("toggled", self._on_toggle_options)
        box.pack_start(self.options_btn, False, False, 0)

        help_btn = c.button("Trợ _giúp", self._on_help)
        box.pack_end(help_btn, False, False, 0)

        self.connect_btn = c.button("_Kết nối", lambda *_: self.on_connect())
        self.connect_btn.get_style_context().add_class("suggested-action")
        self.connect_btn.set_can_default(True)
        box.pack_end(self.connect_btn, False, False, 0)
        self.set_default(self.connect_btn)
        return box

    # ------------------------------------------------------------ đổi chế độ

    def _on_toggle_options(self, button) -> None:
        expanded = button.get_active()
        if expanded:
            self.simple.store(self.settings)
            self.load_settings(self.settings)
            self.simple.hide()
            # show_all() không làm gì nếu no_show_all còn bật, nên gỡ cờ trước.
            self.notebook.set_no_show_all(False)
            self.notebook.show_all()
            button.set_label("Ẩn _tuỳ chọn")
            self.resize(*EXPANDED_SIZE)
        else:
            self.store_settings()
            self.simple.load(self.settings)
            self.notebook.hide()
            self.notebook.set_no_show_all(True)
            self.simple.show_all()
            button.set_label("Hiện _tuỳ chọn")
            self.resize(COLLAPSED_SIZE[0], 1)

    @property
    def options_shown(self) -> bool:
        return self.options_btn.get_active()

    # ----------------------------------------------------------- model <-> UI

    def load_settings(self, st: Settings) -> None:
        """Nạp model lên toàn bộ giao diện."""
        self.settings = st
        for tab, _title in self.tabs:
            tab.load(st)
        self.simple.load(st)
        self._update_title()

    def store_settings(self) -> None:
        """Ghi những gì đang hiển thị về model."""
        if self.options_shown:
            for tab, _title in self.tabs:
                tab.store(self.settings)
        else:
            self.simple.store(self.settings)

    def _update_title(self) -> None:
        path = self.settings.path
        if path:
            self.set_title(f"{os.path.basename(path)} — {APP_NAME}")
        else:
            self.set_title(APP_NAME)

    def notify(self, message: str) -> None:
        """Dải thông báo mỏng ở đầu cửa sổ, tự ẩn sau vài giây."""
        self.info_label.set_text(message)
        self.info.set_message_type(Gtk.MessageType.INFO)
        self.info.show()
        self.info_label.show()
        GLib.timeout_add_seconds(6, self._hide_info, message)

    def _hide_info(self, message: str) -> bool:
        if self.info_label.get_text() == message:
            self.info.hide()
        return False

    # -------------------------------------------------------------- file .rdp

    def on_open(self) -> None:
        chooser = Gtk.FileChooserDialog(
            title="Mở kết nối đã lưu",
            transient_for=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        chooser.add_button("_Huỷ", Gtk.ResponseType.CANCEL)
        chooser.add_button("_Mở", Gtk.ResponseType.OK)
        chooser.set_current_folder(default_rdp_dir())
        chooser.add_filter(_rdp_filter())
        chooser.add_filter(_all_filter())
        if chooser.run() == Gtk.ResponseType.OK:
            path = chooser.get_filename()
            chooser.destroy()
            self.open_path(path)
        else:
            chooser.destroy()

    def open_path(self, path: str) -> bool:
        try:
            st = Settings.load(path)
        except OSError as exc:
            dialogs.show_error(
                self, "Không mở được file", f"{path}\n\n{exc.strerror or exc}"
            )
            return False
        st.password = creds.load(st)
        st.save_credentials = st.password is not None
        self.load_settings(st)
        return True

    def on_save(self) -> None:
        self.store_settings()
        if not self.settings.path:
            self.on_save_as()
            return
        self._write(self.settings.path)

    def on_save_as(self) -> None:
        self.store_settings()
        chooser = Gtk.FileChooserDialog(
            title="Lưu kết nối",
            transient_for=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        chooser.add_button("_Huỷ", Gtk.ResponseType.CANCEL)
        chooser.add_button("_Lưu", Gtk.ResponseType.OK)
        chooser.set_do_overwrite_confirmation(True)
        chooser.set_current_folder(
            os.path.dirname(self.settings.path) if self.settings.path
            else default_rdp_dir()
        )
        chooser.set_current_name(
            os.path.basename(self.settings.path) if self.settings.path
            else self.settings.suggested_filename()
        )
        chooser.add_filter(_rdp_filter())
        if chooser.run() == Gtk.ResponseType.OK:
            path = chooser.get_filename()
            if not path.lower().endswith(".rdp"):
                path += ".rdp"
            chooser.destroy()
            self._write(path)
        else:
            chooser.destroy()

    def _write(self, path: str) -> None:
        try:
            self.settings.save(path)
        except OSError as exc:
            dialogs.show_error(
                self, "Không lưu được file", f"{path}\n\n{exc.strerror or exc}"
            )
            return
        self._update_title()
        self.notify(f"Đã lưu {os.path.basename(path)}.")

    # --------------------------------------------------------------- trợ giúp

    def _on_help(self, _button) -> None:
        binary_line = "Chưa tìm thấy FreeRDP trên máy."
        try:
            binary, kind = freerdp.find_binary()
            binary_line = f"Dùng {binary} (client {kind})."
        except freerdp.FreeRdpNotFound:
            binary_line += f" Cài bằng: {freerdp.INSTALL_HINT}"

        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=APP_NAME,
        )
        dialog.format_secondary_text(
            "Nhập tên hoặc địa chỉ IP của máy tính Windows cần điều khiển, "
            "rồi bấm Kết nối. Bấm \"Hiện tuỳ chọn\" để chỉnh màn hình, âm "
            "thanh, thiết bị chuyển tiếp và các thiết lập nâng cao; cấu hình "
            "lưu được ra file .rdp dùng chung với mstsc trên Windows.\n\n"
            + binary_line
        )
        dialog.run()
        dialog.destroy()

    # ------------------------------------------------------------- kết nối

    def on_connect(self) -> None:
        if self._connecting or (self.session and self.session.is_running):
            return
        self.store_settings()
        st = self.settings

        if not st.host:
            dialogs.show_error(
                self,
                "Thiếu tên máy tính",
                "Hãy nhập tên hoặc địa chỉ IP của máy tính từ xa.",
            )
            return
        if not freerdp.is_available():
            dialogs.show_error(
                self,
                "Không tìm thấy FreeRDP",
                "Ứng dụng cần FreeRDP để mở phiên làm việc.",
                detail=f"Cài bằng lệnh:\n    {freerdp.INSTALL_HINT}",
            )
            return

        self._connecting = True
        self.connect_btn.set_sensitive(False)
        self._check_certificate()

    # -- bước 1: chứng chỉ ---------------------------------------------------

    def _check_certificate(self) -> None:
        st = self.settings
        if st.authentication_level == S.AUTH_CONNECT_NO_WARN:
            self._ask_credentials(None)
            return

        progress = _ProgressDialog(
            self, f"Đang kiểm tra danh tính của {st.host}..."
        )
        host, port = st.host, st.port
        result: dict = {}

        def work():
            try:
                result["cert"] = certs.fetch(host, port)
            except certs.CertError as exc:
                result["error"] = str(exc)
            except OSError as exc:                    # lỗi mạng ngoài dự tính
                result["error"] = str(exc)
            GLib.idle_add(done)

        def done():
            progress.close_now()
            if progress.cancelled:
                self._reset_connect()
                return False
            self._on_certificate(result.get("cert"), result.get("error"))
            return False

        threading.Thread(target=work, daemon=True).start()
        progress.show_all()

    def _on_certificate(self, cert, error: str | None) -> None:
        st = self.settings
        if cert is None:
            if st.authentication_level == S.AUTH_DO_NOT_CONNECT:
                dialogs.show_error(
                    self,
                    "Không xác minh được máy chủ",
                    error or "Không lấy được chứng chỉ của máy chủ.",
                )
                self._reset_connect()
                return
            # Không lấy được chứng chỉ (máy chủ cũ, mạng chặn...) — để FreeRDP
            # tự kiểm tra như bình thường.
            self._ask_credentials(None)
            return

        if certs.is_trusted(cert.host, cert.port, cert.fingerprint):
            self._ask_credentials(cert.fingerprint)
            return

        if not cert.problems:
            # Chứng chỉ hợp lệ và khớp tên: không có gì để cảnh báo.
            self._ask_credentials(cert.fingerprint)
            return

        if st.authentication_level == S.AUTH_DO_NOT_CONNECT:
            dialogs.show_error(
                self,
                "Không kết nối",
                "Chứng chỉ của máy chủ không hợp lệ và bạn đã chọn không kết "
                "nối trong trường hợp này.",
                detail="\n".join(cert.problems),
            )
            self._reset_connect()
            return

        ok, remember = dialogs.ask_trust_certificate(self, cert)
        if not ok:
            self._reset_connect()
            return
        if remember:
            certs.trust(cert.host, cert.port, cert.fingerprint)
        self._ask_credentials(cert.fingerprint)

    # -- bước 2: thông tin đăng nhập ----------------------------------------

    def _ask_credentials(self, fingerprint: str | None) -> None:
        st = self.settings
        password = st.password or (None if self.public else creds.load(st))
        allow_save = creds.is_available() and not self.public

        if not st.username or not password or st.prompt_for_credentials:
            answer = dialogs.ask_credentials(
                self, st, password=password or "", allow_save=allow_save
            )
            if answer is None:
                self._reset_connect()
                return
            username, domain, password, remember = answer
            st.username = username
            if domain:
                st.domain = domain
            st.password = password
            st.save_credentials = remember and allow_save
            if not allow_save:
                pass
            elif remember and password:
                creds.save(st, password)
            else:
                creds.delete(st)
        else:
            st.password = password

        self._start_session(fingerprint)

    # -- bước 3: chạy FreeRDP ------------------------------------------------

    def _start_session(self, fingerprint: str | None) -> None:
        st = self.settings
        if not self.public:
            config.add_recent(st.full_address)
            self._save_default_rdp()

        # Chế độ nhúng: mở cửa sổ phiên riêng của app, lấy XID rồi truyền cho
        # FreeRDP qua /parent-window. Không lấy được XID thì lùi về cửa sổ rời.
        parent_xid: int | None = None
        if embed.can_embed():
            parent_xid = self._open_embedded_window(st)

        self.session = Session(
            st,
            password=st.password,
            cert_fingerprint=fingerprint,
            parent_window=parent_xid,
            on_exit=self._on_session_exit,
        )
        try:
            self.session.start()
        except (freerdp.FreeRdpNotFound, OSError) as exc:
            self.session = None
            self._close_embedded_window()
            dialogs.show_error(self, "Không mở được phiên làm việc", str(exc))
            self._reset_connect()
            return

        # Cửa sổ ẩn đi trong lúc phiên chạy; giữ ứng dụng sống bằng hold() để
        # GTK không coi là hết việc.
        app = self.get_application()
        if app is not None:
            app.hold()
        self.hide()

    def _open_embedded_window(self, st: Settings) -> int | None:
        """Mở cửa sổ phiên nhúng và trả về XID của ô cắm, hoặc None nếu hỏng."""
        app = self.get_application()
        window = embed.SessionWindow(
            app,
            freerdp.default_window_title(st),
            on_disconnect=self._on_embed_disconnect,
        )
        window.show_all()
        window.realize()
        window.view.socket.realize()
        xid = window.xid
        if not xid:
            window.destroy()
            return None
        self._session_window = window
        return xid

    def _close_embedded_window(self) -> None:
        if self._session_window is not None:
            self._session_window.destroy()
            self._session_window = None

    def _on_embed_disconnect(self, _window) -> None:
        # Người dùng bấm ngắt trên thanh kết nối của cửa sổ nhúng.
        if self.session is not None:
            self.session.stop()

    def _on_session_exit(self, code: int, message: str | None) -> None:
        # Gọi từ luồng nền của Session.
        GLib.idle_add(self._on_session_exit_main, code, message)

    def _on_session_exit_main(self, code: int, message: str | None) -> bool:
        self.session = None
        self._close_embedded_window()
        self._reset_connect()
        app = self.get_application()
        if app is not None:
            app.release()
        self.show()
        self.present()
        if message:
            dialogs.show_error(self, "Phiên làm việc đã kết thúc", message)
        return False

    def _reset_connect(self) -> None:
        self._connecting = False
        self.connect_btn.set_sensitive(True)

    def _save_default_rdp(self) -> None:
        """Ghi cấu hình lần cuối vào Default.rdp, giống mstsc."""
        if self.settings.path:
            return
        try:
            path = config.default_rdp_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.settings.rdp.dump(path)
            self.settings.rdp.path = None      # vẫn coi là kết nối chưa đặt tên
        except OSError:
            pass

    # --------------------------------------------------------------- đóng cửa

    def _on_key_press(self, _widget, event) -> bool:
        """Esc đóng cửa sổ như hộp thoại mstsc; không đóng khi phiên đang chạy
        (để _on_delete hỏi xác nhận trước)."""
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _on_delete(self, _widget, _event) -> bool:
        if self.session and self.session.is_running:
            if not dialogs.ask_yes_no(
                self,
                "Đang có phiên làm việc",
                "Đóng ứng dụng sẽ ngắt phiên làm việc đang chạy. Tiếp tục?",
            ):
                return True
            self.session.stop()
        return False


class _SimplePanel(Gtk.Box):
    """Phần thân khi chưa mở tuỳ chọn: chỉ máy tính và tên đăng nhập."""

    def __init__(self, window: MainWindow):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.window = window
        c.set_margins(self, c.MARGIN)

        labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.computer = Gtk.ComboBoxText.new_with_entry()
        entry = self.computer.get_child()
        entry.set_activates_default(True)
        entry.set_placeholder_text("Ví dụ: computer.fabrikam.com")
        self.pack_start(c.field_row("Máy _tính:", self.computer, labels), False, False, 0)

        self.username = Gtk.Entry()
        self.username.set_activates_default(True)
        self.pack_start(
            c.field_row("Tên đăng _nhập:", self.username, labels), False, False, 0
        )

        self.hint = c.dim("Bạn sẽ được hỏi thông tin đăng nhập khi kết nối.")
        self.pack_start(self.hint, False, False, 0)

    def load(self, st: Settings) -> None:
        self.computer.remove_all()
        for item in config.load_recent():
            self.computer.append_text(item)
        self.computer.get_child().set_text(st.full_address)
        self.username.set_text(st.display_username)
        if not self.window.public and creds.has_saved(st):
            self.hint.set_markup(
                "<small>Thông tin đăng nhập đã lưu sẽ được dùng khi kết nối.</small>"
            )
        else:
            self.hint.set_markup(
                "<small>Bạn sẽ được hỏi thông tin đăng nhập khi kết nối.</small>"
            )

    def store(self, st: Settings) -> None:
        st.full_address = self.computer.get_child().get_text().strip()
        st.set_display_username(self.username.get_text())


class _ProgressDialog(Gtk.Dialog):
    """Hộp thoại "đang xử lý" có nút Huỷ, dùng khi chờ việc chạy ở luồng nền."""

    def __init__(self, parent, message: str):
        super().__init__(title=APP_NAME, transient_for=parent, modal=True)
        self.cancelled = False
        self.set_deletable(False)
        self.add_button("_Huỷ", Gtk.ResponseType.CANCEL)
        self.connect("response", self._on_response)

        body = c.hbox(spacing=c.MARGIN, margin=c.MARGIN)
        spinner = Gtk.Spinner()
        spinner.start()
        body.pack_start(spinner, False, False, 0)
        body.pack_start(c.label(message, wrap=True), True, True, 0)
        self.get_content_area().add(body)

    def _on_response(self, _dialog, _response) -> None:
        self.cancelled = True
        self.hide()

    def close_now(self) -> None:
        self.destroy()


def _rdp_filter() -> Gtk.FileFilter:
    f = Gtk.FileFilter()
    f.set_name("Kết nối Remote Desktop (*.rdp)")
    f.add_pattern("*.rdp")
    f.add_pattern("*.RDP")
    return f


def _all_filter() -> Gtk.FileFilter:
    f = Gtk.FileFilter()
    f.set_name("Tất cả file")
    f.add_pattern("*")
    return f
