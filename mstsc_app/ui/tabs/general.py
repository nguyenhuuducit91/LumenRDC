"""Tab General: máy cần kết nối, tên đăng nhập, và các nút mở/lưu file .rdp."""

from __future__ import annotations

from gi.repository import Gtk

from ... import creds
from ...config import load_recent
from ...settings import Settings
from .. import common as c


class GeneralTab(Gtk.Box):
    """``host`` là cửa sổ chính, cần có on_open / on_save / on_save_as."""

    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.host_window = host
        c.set_margins(self, c.MARGIN)

        # ------------------------------------------------------ Logon settings
        logon = c.vbox()
        logon.pack_start(
            c.label("Nhập tên của máy tính từ xa.", wrap=True), False, False, 0
        )

        labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        self.computer = Gtk.ComboBoxText.new_with_entry()
        self.computer.get_child().set_activates_default(True)
        self.computer.get_child().set_placeholder_text("Ví dụ: computer.fabrikam.com")
        logon.pack_start(c.field_row("Máy _tính:", self.computer, labels), False, False, 0)

        self.username = Gtk.Entry()
        self.username.set_activates_default(True)
        logon.pack_start(
            c.field_row("Tên đăng _nhập:", self.username, labels), False, False, 0
        )

        self.hint = c.dim(
            "Bạn sẽ được hỏi thông tin đăng nhập khi kết nối."
        )
        logon.pack_start(self.hint, False, False, 0)

        self.save_creds = c.check("Cho phép _lưu thông tin đăng nhập")
        logon.pack_start(self.save_creds, False, False, 0)

        self.forget_creds = c.button(
            "_Xoá thông tin đăng nhập đã lưu", self._on_forget_credentials
        )
        self.forget_creds.set_halign(Gtk.Align.START)
        self.forget_creds.set_relief(Gtk.ReliefStyle.NONE)
        # Chỉ hiện khi thật sự có gì để xoá; show_all() không được đè lên.
        self.forget_creds.set_no_show_all(True)
        logon.pack_start(self.forget_creds, False, False, 0)

        self.pack_start(c.group("Thiết lập đăng nhập", logon), False, False, 0)

        # ------------------------------------------------- Connection settings
        conn = c.vbox()
        conn.pack_start(
            c.label(
                "Lưu cấu hình hiện tại ra file .rdp, hoặc mở một kết nối đã lưu.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        buttons = c.hbox()
        buttons.pack_start(c.button("_Lưu", lambda *_: host.on_save()), False, False, 0)
        buttons.pack_start(
            c.button("Lưu _thành...", lambda *_: host.on_save_as()), False, False, 0
        )
        buttons.pack_start(c.button("_Mở...", lambda *_: host.on_open()), False, False, 0)
        conn.pack_start(buttons, False, False, 0)

        self.pack_start(c.group("Thiết lập kết nối", conn), False, False, 0)

    # --------------------------------------------------------------- nạp / ghi

    def load(self, st: Settings) -> None:
        self._fill_recent(st.full_address)
        self.computer.get_child().set_text(st.full_address)
        self.username.set_text(st.display_username)
        allowed = creds.is_available() and not self.host_window.public
        self.save_creds.set_active(st.save_credentials or self._has_saved(st))
        self.save_creds.set_sensitive(allowed)
        if not allowed:
            self.save_creds.set_tooltip_text(
                "Chế độ công cộng hoặc máy chưa có keyring: không lưu mật khẩu."
                if creds.is_available()
                else "Máy chưa có dịch vụ keyring (libsecret) nên không lưu được mật khẩu."
            )
        self._refresh_forget(st)

    def store(self, st: Settings) -> None:
        st.full_address = self.computer.get_child().get_text().strip()
        st.set_display_username(self.username.get_text())
        st.save_credentials = self.save_creds.get_active()

    # ------------------------------------------------------------------ nội bộ

    def _fill_recent(self, current: str) -> None:
        self.computer.remove_all()
        seen = []
        for item in load_recent():
            if item and item not in seen:
                seen.append(item)
                self.computer.append_text(item)
        if current and current not in seen:
            self.computer.prepend_text(current)

    def _has_saved(self, st: Settings) -> bool:
        return not self.host_window.public and creds.has_saved(st)

    def _refresh_forget(self, st: Settings) -> None:
        self.forget_creds.set_visible(self._has_saved(st))

    def _on_forget_credentials(self, _button) -> None:
        st = self.host_window.settings
        self.store(st)
        creds.delete(st)
        st.password = None
        self._refresh_forget(st)
        self.host_window.notify("Đã xoá thông tin đăng nhập đã lưu.")
