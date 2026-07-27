"""The Advanced tab: what to do when server authentication fails, and RD Gateway."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c
from ..dialogs import GatewayDialog

# The exact order of mstsc's combo, not the numeric value order.
AUTH_CHOICES = [
    (S.AUTH_WARN, "Warn me"),
    (S.AUTH_DO_NOT_CONNECT, "Do not connect"),
    (S.AUTH_CONNECT_NO_WARN, "Connect and don't warn me"),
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
                "Server authentication verifies that you are connecting to the "
                "intended remote computer. The strength of the verification "
                "required depends on the operating system of the server.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.auth_level = c.combo(AUTH_CHOICES)
        auth.pack_start(
            c.field_row("If server au_thentication fails:", self.auth_level),
            False,
            False,
            0,
        )
        self.credssp = c.check("Use Net_work Level Authentication (CredSSP)")
        auth.pack_start(self.credssp, False, False, 0)
        self.pack_start(c.group("Server authentication", auth), False, False, 0)

        # --------------------------------------------------- Connect from anywhere
        gw = c.vbox()
        gw.pack_start(
            c.label(
                "Configure settings to connect through Remote Desktop Gateway "
                "when I am working remotely.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.gw_summary = c.dim("")
        gw.pack_start(self.gw_summary, False, False, 0)
        gw_btn = c.button("_Settings...", self._on_gateway)
        gw_btn.set_halign(Gtk.Align.START)
        gw.pack_start(gw_btn, False, False, 0)
        self.pack_start(c.group("Connect from anywhere", gw), False, False, 0)

        # ------------------------------------------------------------ linh tinh
        self.admin_session = c.check("Connect to ad_min session")
        self.pack_start(self.admin_session, False, False, 0)

    # --------------------------------------------------------------- load / store

    def load(self, st: Settings) -> None:
        c.combo_set(self.auth_level, st.authentication_level)
        self.credssp.set_active(st.enablecredsspsupport)
        self.admin_session.set_active(st.administrative_session)
        self._refresh_gateway_summary(st)

    def store(self, st: Settings) -> None:
        st.authentication_level = c.combo_get(self.auth_level, S.AUTH_WARN)
        st.enablecredsspsupport = self.credssp.get_active()
        st.administrative_session = self.admin_session.get_active()

    # ------------------------------------------------------------------ internal

    def _refresh_gateway_summary(self, st: Settings) -> None:
        if st.gatewayusagemethod in (S.GW_ALWAYS, S.GW_IF_NEEDED) and st.gatewayhostname:
            when = (
                "always used"
                if st.gatewayusagemethod == S.GW_ALWAYS
                else "used only if the direct connection fails"
            )
            text = f"{st.gatewayhostname} — {when}."
        else:
            text = "No gateway server is configured."
        self.gw_summary.set_markup(f"<small>{c.escape(text)}</small>")

    def _on_gateway(self, _button) -> None:
        st = self.host_window.settings
        if GatewayDialog(self.host_window, st).run_and_apply():
            self._refresh_gateway_summary(st)
