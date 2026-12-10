"""stderr-based failure classification (FreeRDP 3 hides Kerberos refusals behind 147)."""

import unittest

from lumenrdc_app import freerdp

# Real lines captured from xfreerdp3 3.33.1 against a domain-joined server.
REVOKED = (
    "[ERROR][com.winpr.sspi.Kerberos] - [krb5glue_get_init_creds]: "
    "krb5_init_creds_get (Client's credentials have been revoked [-1765328366])"
)
PREAUTH = (
    "[ERROR][com.winpr.sspi.Kerberos] - [krb5glue_get_init_creds]: "
    "krb5_init_creds_get (Preauthentication failed [-1765328360])"
)
CAPS = (
    "[ERROR][com.freerdp.core.rdp] - [rdp_recv_callback_int][0x59e2dab70ab0]: "
    "CONNECTION_STATE_CAPABILITIES_EXCHANGE_DEMAND_ACTIVE status STATE_RUN_FAILED [-1]"
)


class GraphicsPipelineTest(unittest.TestCase):
    """GNOME Remote Desktop drops clients that don't advertise RDPGFX."""

    def _args(self, bpp):
        from lumenrdc_app.settings import Settings
        st = Settings.new_default()
        st.full_address = "pc"
        st.session_bpp = bpp
        return freerdp.build_args(st)

    def test_gfx_requested_at_32_bpp(self):
        self.assertIn("/gfx", self._args(32))

    def test_no_gfx_below_32_bpp(self):
        self.assertNotIn("/gfx", self._args(16))


class ClassifyFailureTest(unittest.TestCase):
    def test_revoked_is_locked_not_retried(self):
        self.assertEqual(freerdp.classify_failure(147, REVOKED), freerdp.FAIL_ACCOUNT_LOCKED)
        self.assertFalse(freerdp.is_bad_password(147, REVOKED))
        self.assertIn("locked", freerdp.describe_exit(147, REVOKED))

    def test_locked_wins_over_bad_password(self):
        tail = PREAUTH + "\n" + REVOKED
        self.assertEqual(freerdp.classify_failure(147, tail), freerdp.FAIL_ACCOUNT_LOCKED)

    def test_preauth_failed_is_bad_password_even_with_147(self):
        self.assertTrue(freerdp.is_bad_password(147, PREAUTH))
        self.assertNotIn("turned off", freerdp.describe_exit(147, PREAUTH))

    def test_exit_134_still_bad_password(self):
        self.assertTrue(freerdp.is_bad_password(freerdp.EXIT_AUTH_FAILED, ""))

    def test_capabilities_exchange_explained(self):
        message = freerdp.describe_exit(147, CAPS)
        self.assertIn("Use all my monitors", message)
        self.assertFalse(freerdp.is_bad_password(147, CAPS))

    def test_unreachable_host_unchanged(self):
        self.assertIsNone(freerdp.classify_failure(147, "connection refused"))
        self.assertIn("turned off", freerdp.describe_exit(147, "connection refused"))

    def test_normal_exit_ignores_stderr(self):
        self.assertIsNone(freerdp.classify_failure(0, REVOKED))
        self.assertIsNone(freerdp.describe_exit(0, REVOKED))


if __name__ == "__main__":
    unittest.main()
