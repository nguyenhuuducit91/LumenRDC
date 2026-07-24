"""Tab Advanced: xử lý khi xác thực máy chủ thất bại và RD Gateway."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c
from ..dialogs import GatewayDialog

# Thứ tự đúng như combo của mstsc, không theo thứ tự giá trị số.
AUTH_CHOICES = [
    (S.AUTH_WARN, "Cảnh báo cho tôi"),
    (S.AUTH_DO_NOT_CONNECT, "Không kết nối"),
    (S.AUTH_CONNECT_NO_WARN, "Kết nối và không cảnh báo"),
]


class AdvancedTab(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.host_window = host
        c.set_margins(self, c.MARGIN)

        # -------------------------------------------------- Server authentication
        auth = c.vbox()
        auth.pack_start(
            c.label(
                "Xác thực máy chủ giúp chắc chắn bạn đang kết nối đúng máy tính "
                "cần tới. Mức độ kiểm tra phụ thuộc phiên bản hệ điều hành của "
                "máy chủ.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.auth_level = c.combo(AUTH_CHOICES)
        auth.pack_start(
            c.field_row("Nếu xác thực máy chủ _thất bại:", self.auth_level),
            False,
            False,
            0,
        )
        self.credssp = c.check("Dùng xác thực ở _mức mạng (CredSSP)")
        auth.pack_start(self.credssp, False, False, 0)
        self.pack_start(c.group("Xác thực máy chủ", auth), False, False, 0)

        # --------------------------------------------------- Connect from anywhere
        gw = c.vbox()
        gw.pack_start(
            c.label(
                "Cấu hình để kết nối qua RD Gateway khi làm việc từ xa.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.gw_summary = c.dim("")
        gw.pack_start(self.gw_summary, False, False, 0)
        gw_btn = c.button("Thiết _lập...", self._on_gateway)
        gw_btn.set_halign(Gtk.Align.START)
        gw.pack_start(gw_btn, False, False, 0)
        self.pack_start(c.group("Kết nối từ mọi nơi", gw), False, False, 0)

        # ------------------------------------------------------------ linh tinh
        self.admin_session = c.check("Kết nối tới phiên _quản trị của máy chủ")
        self.pack_start(self.admin_session, False, False, 0)

    # --------------------------------------------------------------- nạp / ghi

    def load(self, st: Settings) -> None:
        c.combo_set(self.auth_level, st.authentication_level)
        self.credssp.set_active(st.enablecredsspsupport)
        self.admin_session.set_active(st.administrative_session)
        self._refresh_gateway_summary(st)

    def store(self, st: Settings) -> None:
        st.authentication_level = c.combo_get(self.auth_level, S.AUTH_WARN)
        st.enablecredsspsupport = self.credssp.get_active()
        st.administrative_session = self.admin_session.get_active()

    # ------------------------------------------------------------------ nội bộ

    def _refresh_gateway_summary(self, st: Settings) -> None:
        if st.gatewayusagemethod in (S.GW_ALWAYS, S.GW_IF_NEEDED) and st.gatewayhostname:
            when = (
                "luôn dùng"
                if st.gatewayusagemethod == S.GW_ALWAYS
                else "chỉ khi kết nối trực tiếp thất bại"
            )
            text = f"{st.gatewayhostname} — {when}."
        else:
            text = "Chưa cấu hình máy chủ gateway."
        self.gw_summary.set_markup(f"<small>{c.escape(text)}</small>")

    def _on_gateway(self, _button) -> None:
        st = self.host_window.settings
        if GatewayDialog(self.host_window, st).run_and_apply():
            self._refresh_gateway_summary(st)
