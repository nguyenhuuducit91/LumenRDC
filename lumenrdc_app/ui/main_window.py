"""Cửa sổ chính — hộp thoại kết nối.

Ban đầu chỉ hiện ô "Máy tính" và "Tên đăng nhập"; bấm "Hiện tuỳ chọn" mới
mở ra năm tab tuỳ chọn, cộng thêm tab About. Hai chế độ
dùng widget riêng nên khi chuyển qua lại ta ghi model rồi nạp lại — model là
nơi duy nhất giữ sự thật.
"""

from __future__ import annotations

import os
import sys
import threading

from gi.repository import Gdk, GLib, Gtk

from .. import APP_BRAND, APP_NAME, certs, config, creds, freerdp, profiles
from .. import settings as S
from ..session import Session
from ..settings import Settings, default_rdp_dir
from . import common as c
from . import dialogs
from . import embed
from . import remote_window
from .tabs import (
    AboutTab,
    AdvancedTab,
    DisplayTab,
    ExperienceTab,
    GeneralTab,
    LocalResourcesTab,
)

COLLAPSED_SIZE = (430, -1)
EXPANDED_SIZE = (470, 620)

# mstsc hỏi lại mật khẩu tối đa ba lần rồi mới bỏ cuộc; lần đầu tính luôn vào
# đây nên còn hai lần gõ lại.
MAX_AUTH_ATTEMPTS = 3

# Dòng đỏ trong hộp thoại credential khi máy chủ từ chối, nguyên văn mstsc.
AUTH_FAILED_MESSAGE = "The credentials did not work. Please try again."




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
        self._session_window = None      # cửa sổ phiên nhúng (chế độ LUMENRDC_EMBED)
        self._bar_window = None          # thanh kết nối nổi khi FreeRDP tự mở cửa sổ
        self._remote = None              # cửa sổ FreeRDP nhìn qua X11
        # Chế độ /public: không đụng tới keyring lẫn lịch sử máy đã kết nối.
        self.public = public
        self._connecting = False
        # Cờ chống đệ quy: nạp hồ sơ -> load_settings -> đổ lại combo -> phát
        # tín hiệu "changed" -> lại nạp hồ sơ.
        self._applying_profile = False
        # Đếm số lần thử đăng nhập của lần kết nối hiện tại, và vân tay chứng
        # chỉ đã duyệt — hỏi lại mật khẩu thì dùng lại, khỏi kiểm chứng chỉ lần
        # nữa (người dùng đã đồng ý rồi).
        self._auth_attempts = 0
        self._fingerprint: str | None = None

        self.set_resizable(True)
        self.set_default_size(*COLLAPSED_SIZE)
        c.apply_window_icon(self)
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
            (AboutTab(self), "A_bout"),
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
        """Đánh dấu cửa sổ để style.css nhận diện. Chỉ có một bảng màu sáng."""
        c.apply_theme_class(self)

    def _build_header(self) -> Gtk.Widget:
        box = c.hbox(spacing=c.MARGIN, margin=c.MARGIN)
        box.pack_start(c.app_image(48), False, False, 0)
        title = Gtk.Label()
        title.set_markup(
            "<span size='large'>Remote Desktop</span>\n"
            f"<span size='x-large' weight='bold'>{APP_BRAND}</span>"
        )
        title.set_xalign(0.0)
        title.get_style_context().add_class("lumen-title")
        box.pack_start(title, True, True, 0)
        return box

    def _build_actions(self) -> Gtk.Widget:
        box = c.hbox(margin=c.MARGIN)
        self.options_btn = Gtk.ToggleButton()
        self.options_btn.set_label("Show _Options")
        self.options_btn.set_use_underline(True)
        self.options_btn.connect("toggled", self._on_toggle_options)
        box.pack_start(self.options_btn, False, False, 0)

        help_btn = c.button("_Help", self._on_help)
        box.pack_end(help_btn, False, False, 0)

        self.connect_btn = c.button("Co_nnect", lambda *_: self.on_connect())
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
            button.set_label("Hide _Options")
            self.resize(*EXPANDED_SIZE)
        else:
            self.store_settings()
            self.simple.load(self.settings)
            self.notebook.hide()
            self.notebook.set_no_show_all(True)
            self.simple.show_all()
            button.set_label("Show _Options")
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

    # ------------------------------------------------------- hồ sơ theo máy

    def apply_profile(self, host: str) -> bool:
        """Chọn một máy trong ô thả xuống: nạp lại thiết lập đã lưu của máy đó.

        Điền cả tên đăng nhập và (nếu keyring có) mật khẩu, nên chọn xong chỉ
        cần bấm Connect. Chưa có hồ sơ thì giữ nguyên những gì đang nhập.
        """
        if self._applying_profile or self.public or not host:
            return False
        st = profiles.load(host)
        if st is None:
            return False
        st.password = creds.load(st)
        st.save_credentials = st.password is not None
        self._applying_profile = True
        try:
            self.load_settings(st)
        finally:
            self._applying_profile = False
        return True

    # ------------------------------------------------- quản lý hồ sơ / lịch sử

    def export_profile(self, host: str) -> None:
        """Xuất hồ sơ của một máy ra file .rdp bình thường.

        Nạp hồ sơ lên giao diện trước rồi mới mở hộp thoại lưu: người dùng thấy
        đúng thứ sắp ghi ra, và file sinh ra dùng lại được ở nơi khác.
        """
        if not profiles.exists(host):
            self.notify(f"No saved settings for {host}.")
            return
        if self.apply_profile(host):
            self.on_save_as()

    def forget_profile(self, host: str) -> bool:
        """Xoá hồ sơ của một máy (có hỏi). Không đụng tới lịch sử."""
        if not dialogs.ask_yes_no(
            self,
            "Delete saved settings",
            f"Delete the settings saved for {host}?\n\n"
            "The computer stays in the list; only the saved display, device "
            "and logon options are removed.",
        ):
            return False
        profiles.delete(host)
        self._refresh_host_lists()
        self.notify(f"Saved settings for {host} were deleted.")
        return True

    def forget_host(self, host: str) -> bool:
        """Bỏ một máy khỏi danh sách, kèm hồ sơ và mật khẩu của nó."""
        if not dialogs.ask_yes_no(
            self,
            "Remove from the list",
            f"Remove {host} from the list of computers?\n\n"
            "Saved settings and saved credentials for this computer are "
            "deleted as well.",
        ):
            return False
        config.remove_recent(host)
        st = profiles.load(host)
        if st is not None and not self.public:
            creds.delete(st)
        profiles.delete(host)
        self._refresh_host_lists()
        self.notify(f"{host} was removed from the list.")
        return True

    def _refresh_host_lists(self) -> None:
        """Vẽ lại ô Computer ở cả hai chế độ sau khi danh sách máy đổi."""
        current = self.settings.full_address
        self.simple.refresh_hosts(current)
        for tab, _title in self.tabs:
            refresh = getattr(tab, "refresh_hosts", None)
            if refresh is not None:
                refresh(current)

    def remember_profile(self) -> None:
        """Lưu thiết lập hiện tại thành hồ sơ của máy đang nhập."""
        if self.public:
            return
        profiles.save(self.settings)
        st = self.settings
        if st.save_credentials and st.password and creds.is_available():
            creds.save(st, st.password)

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
            title="Open a saved connection",
            transient_for=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        chooser.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        chooser.add_button("_Open", Gtk.ResponseType.OK)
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
                self, "Cannot open file", f"{path}\n\n{exc.strerror or exc}"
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
            title="Save connection",
            transient_for=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        chooser.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        chooser.add_button("_Save", Gtk.ResponseType.OK)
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
                self, "Cannot save file", f"{path}\n\n{exc.strerror or exc}"
            )
            return
        # Lưu file cũng là lưu hồ sơ của máy đó: lần sau chọn máy trong ô thả
        # xuống là có lại nguyên thiết lập, kèm tên đăng nhập và mật khẩu.
        self.remember_profile()
        self._update_title()
        self.notify(f"Saved {os.path.basename(path)}.")

    # --------------------------------------------------------------- trợ giúp

    def _on_help(self, _button) -> None:
        binary_line = "FreeRDP was not found on this computer."
        try:
            binary, kind = freerdp.find_binary()
            binary_line = f"Using {binary} ({kind} client)."
        except freerdp.FreeRdpNotFound:
            binary_line += f" Install it with: {freerdp.INSTALL_HINT}"

        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=APP_NAME,
        )
        dialog.format_secondary_text(
            "Type the name or IP address of the computer you want to control, "
            "then click Connect. Click \"Show Options\" to change the display, "
            "audio, redirected devices and advanced settings; the configuration "
            "can be saved to an .rdp file that other RDP clients can read as "
            "well.\n\n"
            "Picking a computer from the drop-down list restores the settings "
            "and credentials saved for that computer.\n\n"
            "In a session:\n"
            "    Ctrl+Alt+Enter\t Enter or leave full screen\n"
            "    Ctrl+Alt+End\t Send Ctrl+Alt+Del to the remote computer\n\n"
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
                "Computer name is missing",
                "Type the name or IP address of the remote computer.",
            )
            return
        if not freerdp.is_available():
            dialogs.show_error(
                self,
                "FreeRDP was not found",
                "This app needs FreeRDP to open a remote session.",
                detail=f"Install it with:\n    {freerdp.INSTALL_HINT}",
            )
            return

        self._connecting = True
        self._auth_attempts = 0
        self.connect_btn.set_sensitive(False)
        self._check_certificate()

    # -- bước 1: chứng chỉ ---------------------------------------------------

    def _check_certificate(self) -> None:
        st = self.settings
        if st.authentication_level == S.AUTH_CONNECT_NO_WARN:
            self._ask_credentials(None)
            return

        progress = _ProgressDialog(
            self, f"Verifying the identity of {st.host}..."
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
                    "The remote computer could not be verified",
                    error or "The server certificate could not be retrieved.",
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
                "Not connected",
                "The server certificate is not valid and you chose not to "
                "connect in that case.",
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
        self._fingerprint = fingerprint
        self._auth_attempts += 1
        if not self.public:
            config.add_recent(st.full_address)
            self._save_default_rdp()
            # Nhớ nguyên thiết lập của lần kết nối này cho riêng máy đó.
            self.remember_profile()

        # Chế độ nhúng: mở cửa sổ phiên riêng của app, lấy XID rồi truyền cho
        # FreeRDP qua /parent-window. Không lấy được XID thì lùi về cửa sổ rời.
        parent_xid: int | None = None
        if embed.should_embed(st):
            parent_xid = self._open_embedded_window(st)
        elif embed.wants_embed():
            # Không nhúng được thì nói rõ lý do, đừng để người dùng ngồi đoán.
            if st.use_multimon:
                reason = (
                    'đang bật "Use all my monitors" — phiên nhúng chỉ dùng được '
                    "một màn hình"
                )
            else:
                reason = (
                    f"backend {'X11' if embed.backend_is_x11() else 'không phải X11'}, "
                    f"Gtk.Socket {'có' if embed.socket_available() else 'thiếu'}"
                )
            print(f"lumenrdc: không nhúng phiên ({reason}).", file=sys.stderr)

        # Thanh kết nối là của ứng dụng trong hai trường hợp: phiên nhúng, và
        # phiên do FreeRDP tự mở nhưng ta điều khiển được cửa sổ của nó qua
        # X11. Cả hai đều cần tắt grab chuột của FreeRDP, nếu không thanh hiện
        # ra mà bấm không ăn — xem build_args.
        detached_bar = (
            parent_xid is None
            and st.display_connection_bar
            and remote_window.available()
        )
        own_bar = parent_xid is not None or detached_bar
        if parent_xid is None and st.display_connection_bar and not detached_bar:
            print(
                "lumenrdc: thiếu xprop (gói x11-utils) nên dùng floatbar của "
                "FreeRDP thay cho thanh kết nối của ứng dụng.",
                file=sys.stderr,
            )

        self.session = Session(
            st,
            password=st.password,
            cert_fingerprint=fingerprint,
            parent_window=parent_xid,
            floatbar=not own_bar,
            on_exit=self._on_session_exit,
            on_status=self._on_session_status,
        )
        try:
            self.session.start()
        except (freerdp.FreeRdpNotFound, OSError) as exc:
            self.session = None
            self._close_embedded_window()
            dialogs.show_error(self, "The remote session could not be started", str(exc))
            self._reset_connect()
            return

        if detached_bar:
            self._attach_detached_bar(st)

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
            # Tab Display quyết định: mở thẳng toàn màn hình, và thanh kết nối
            # có ghim sẵn hay tự ẩn.
            fullscreen=st.fullscreen,
            pinned=st.pin_connection_bar or not st.display_connection_bar,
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

    # -- thanh kết nối khi FreeRDP tự mở cửa sổ (multimon) -------------------

    def _attach_detached_bar(self, st: Settings) -> None:
        """Dựng thanh kết nối nổi trên cửa sổ do FreeRDP mở.

        Cửa sổ đó chỉ xuất hiện sau khi bắt tay xong nên phải dò lại nhiều lần;
        dò được rồi thì thanh bám theo và nút bấm điều khiển nó qua X11.
        """
        bar = embed.ConnectionBar(
            freerdp.default_window_title(st),
            pinned=st.pin_connection_bar,
            on_disconnect=self._on_embed_disconnect_detached,
            on_minimize=self._on_detached_minimize,
            # Không có nút toàn màn hình: cửa sổ là của FreeRDP, đổi
            # _NET_WM_STATE từ bên ngoài thì nó không nghe (nó tự giữ trạng
            # thái bên trong), còn gửi Ctrl+Alt+Enter bằng XTEST thì dưới
            # XWayland phím đi theo focus của compositor chứ không tới đúng
            # cửa sổ — đã đo cả hai. Phím tắt Ctrl+Alt+Enter của chính FreeRDP
            # vẫn dùng được, đó mới là đường chắc chắn.
            allow_fullscreen=False,
        )
        window = embed.ConnectionBarWindow(None, bar, anchor=self._detached_anchor)
        self._bar_window = window
        self._remote = None
        self._remote_tries = 0
        # 500ms trong lúc còn dò cho nhanh thấy cửa sổ; thấy rồi thì giãn ra
        # 1 giây vì mỗi vòng là hai tiến trình xprop.
        GLib.timeout_add(500, self._poll_remote_window)

    def _poll_remote_window(self) -> bool:
        """Dò cửa sổ FreeRDP, rồi giữ thanh khớp với trạng thái của nó."""
        if self.session is None or self._bar_window is None:
            return False

        if self._remote is None:
            pid = self.session.process.pid if self.session.process else None
            if pid is not None:
                self._remote = remote_window.RemoteWindow.find_for_pid(pid)
            self._remote_tries += 1
            if self._remote is None:
                # ~15 giây: đủ cho cả bắt tay chậm, quá thì thôi không dò nữa.
                return self._remote_tries < 30
            self._bar_window.show_bar()
            GLib.timeout_add_seconds(1, self._poll_remote_window)
            return False

        alive, minimised, fullscreen = self._remote.snapshot()
        if not alive:
            self._bar_window.hide()
            return False
        if minimised:
            self._bar_window.hide()
        else:
            self._bar_window.show_bar()
            self._bar_window.bar.set_fullscreen_state(fullscreen)
        return True

    def _detached_anchor(self):
        """(x, y, rộng) để đặt thanh: mép trên màn hình chính, như mstsc.

        Bám theo cửa sổ FreeRDP thì với nhiều màn hình thanh rơi đúng vào chỗ
        nối giữa hai màn hình, nên chọn màn hình chính cho dễ nhìn.
        """
        display = Gdk.Display.get_default()
        monitor = None
        if display is not None:
            monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor is None:
            return 0, 0, 1920
        rect = monitor.get_geometry()
        return rect.x, rect.y, rect.width

    def _on_detached_minimize(self) -> None:
        if self._remote is not None:
            self._remote.iconify()
            self._bar_window.hide()

    def _on_embed_disconnect_detached(self) -> None:
        if self.session is not None:
            self.session.stop()

    def _close_embedded_window(self) -> None:
        if self._session_window is not None:
            self._session_window.destroy()
            self._session_window = None
        if self._bar_window is not None:
            self._bar_window.destroy()
            self._bar_window = None
            self._remote = None

    def _on_embed_disconnect(self, _window) -> None:
        # Người dùng bấm ngắt trên thanh kết nối của cửa sổ nhúng.
        if self.session is not None:
            self.session.stop()

    def _on_session_status(self, message: str) -> None:
        # Gọi từ luồng đọc stderr của Session — đẩy về main thread rồi hiện dải
        # thông báo. Cửa sổ chính đang ẩn lúc phiên chạy, nhưng dải InfoBar vẫn
        # hiện lại khi phiên kết thúc và người dùng quay về; nếu phiên nhúng thì
        # dải nằm sẵn trên cửa sổ phiên.
        GLib.idle_add(self.notify, message)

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
        # Sai mật khẩu: mstsc hỏi lại ngay chứ không đẩy ra màn hình lỗi chung.
        if code == freerdp.EXIT_AUTH_FAILED and self._retry_credentials():
            return False
        if message:
            dialogs.show_error(self, "The remote session has ended", message)
        return False

    def _retry_credentials(self) -> bool:
        """Hỏi lại tài khoản/mật khẩu sau khi máy chủ từ chối.

        True nghĩa là đã mở lại phiên; False thì để luồng cũ báo lỗi. Hết lượt
        thì thôi, đừng để người dùng bị hỏi mãi — quá tam ba bận như mstsc.
        """
        if self._auth_attempts >= MAX_AUTH_ATTEMPTS:
            return False
        st = self.settings
        allow_save = creds.is_available() and not self.public
        answer = dialogs.ask_credentials(
            self, st, password="", error=AUTH_FAILED_MESSAGE, allow_save=allow_save
        )
        if answer is None:
            return False

        username, domain, password, remember = answer
        st.username = username
        if domain:
            st.domain = domain
        st.password = password
        st.save_credentials = remember and allow_save
        if allow_save:
            if remember and password:
                creds.save(st, password)
            else:
                # Mật khẩu cũ đã sai: bỏ luôn khỏi keyring, kẻo lần sau lại tự
                # điền đúng cái sai ấy.
                creds.delete(st)

        self._connecting = True
        self.connect_btn.set_sensitive(False)
        self._start_session(self._fingerprint)
        return True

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
                "A remote session is running",
                "Closing the app will disconnect the running session. Continue?",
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
        self.computer = c.host_combo()
        entry = self.computer.get_child()
        entry.set_activates_default(True)
        entry.set_placeholder_text("Example: computer.fabrikam.com")
        self.computer.connect("changed", self._on_computer_changed)
        c.attach_host_menu(self.computer, window)
        self.pack_start(c.field_row("_Computer:", self.computer, labels), False, False, 0)

        self.username = Gtk.Entry()
        self.username.set_activates_default(True)
        self.pack_start(
            c.field_row("_User name:", self.username, labels), False, False, 0
        )

        self.hint = c.dim("You will be asked for credentials when you connect.")
        self.pack_start(self.hint, False, False, 0)

    def load(self, st: Settings) -> None:
        c.fill_host_combo(self.computer, st.full_address)
        self.username.set_text(st.display_username)
        if not self.window.public and creds.has_saved(st):
            self.hint.set_markup(
                "<small>Saved credentials will be used to connect.</small>"
            )
        else:
            self.hint.set_markup(
                "<small>You will be asked for credentials when you connect.</small>"
            )

    def refresh_hosts(self, current: str) -> None:
        c.fill_host_combo(self.computer, current)

    def store(self, st: Settings) -> None:
        st.full_address = c.host_combo_text(self.computer)
        st.set_display_username(self.username.get_text())

    def _on_computer_changed(self, combo) -> None:
        """Chọn một máy trong danh sách -> điền lại thiết lập đã lưu của máy đó.

        Chỉ phản ứng khi người dùng chọn từ danh sách (``get_active`` khác -1);
        gõ tay thì active là -1 nên không đụng gì.
        """
        if combo.get_active() < 0:
            return
        self.window.apply_profile(c.host_combo_text(combo))


class _ProgressDialog(Gtk.Dialog):
    """Hộp thoại "đang xử lý" có nút Huỷ, dùng khi chờ việc chạy ở luồng nền."""

    def __init__(self, parent, message: str):
        super().__init__(title=APP_NAME, transient_for=parent, modal=True)
        self.cancelled = False
        self.set_deletable(False)
        self.add_button("_Cancel", Gtk.ResponseType.CANCEL)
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
    f.set_name("Remote Desktop Connection files (*.rdp)")
    f.add_pattern("*.rdp")
    f.add_pattern("*.RDP")
    return f


def _all_filter() -> Gtk.FileFilter:
    f = Gtk.FileFilter()
    f.set_name("All files")
    f.add_pattern("*")
    return f
