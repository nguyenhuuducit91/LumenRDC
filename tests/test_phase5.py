"""Phase 5 — the pure-logic parts of the recent work.

GTK widgets are tested manually (and with offscreen screenshots); here we only
guard the things that break silently: the MRU list, the exit code that leads to
a password re-ask, gateway keys round-tripping, the new command-line flags, and
the desktop action.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from lumenrdc_app import config, freerdp, profiles
from lumenrdc_app import settings as S
from lumenrdc_app.cli import parse
from lumenrdc_app.settings import Settings


class RecentListTest(unittest.TestCase):
    """config.remove_recent — milestone 2.2."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        patcher = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_remove_one_keeps_the_rest(self):
        config.add_recent("pc-a")
        config.add_recent("pc-b")
        self.assertEqual(config.remove_recent("pc-a"), ["pc-b"])
        self.assertEqual(config.load_recent(), ["pc-b"])

    def test_remove_is_case_insensitive(self):
        # Windows is case-insensitive for host names; so is the list.
        config.add_recent("PC-A.fabrikam.com")
        self.assertEqual(config.remove_recent("pc-a.FABRIKAM.com"), [])

    def test_remove_unknown_host_changes_nothing(self):
        config.add_recent("pc-a")
        self.assertEqual(config.remove_recent("pc-z"), ["pc-a"])

    def test_removing_the_last_host_drops_the_file(self):
        config.add_recent("pc-a")
        config.remove_recent("pc-a")
        self.assertFalse(os.path.exists(config.recent_path()))
        self.assertEqual(config.load_recent(), [])

    def test_remove_empty_name_is_a_no_op(self):
        config.add_recent("pc-a")
        self.assertEqual(config.remove_recent("  "), ["pc-a"])


class ProfileListTest(unittest.TestCase):
    """Machines with a profile are bold in the Computer field — milestone 2.3 gets its data here."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        patcher = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _profile(self, host: str) -> None:
        st = Settings.new_default()
        st.full_address = host
        profiles.save(st)

    def test_hosts_lists_saved_profiles_only(self):
        config.add_recent("only-recent")
        self._profile("has-profile")
        self.assertEqual(profiles.hosts(), ["has-profile"])
        self.assertTrue(profiles.exists("has-profile"))
        self.assertFalse(profiles.exists("only-recent"))

    def test_delete_profile_leaves_recent_alone(self):
        config.add_recent("pc-a")
        self._profile("pc-a")
        profiles.delete("pc-a")
        self.assertFalse(profiles.exists("pc-a"))
        self.assertEqual(config.load_recent(), ["pc-a"])


class AuthRetryTest(unittest.TestCase):
    """Exit code 134 leads to a password re-ask — milestone 3.2."""

    def test_auth_failed_constant_matches_table(self):
        self.assertEqual(freerdp.EXIT_AUTH_FAILED, 134)
        self.assertIn(freerdp.EXIT_AUTH_FAILED, freerdp.EXIT_CODES)

    def test_auth_failure_is_not_a_normal_exit(self):
        # If it landed in NORMAL_EXIT_CODES the session would close silently, with no re-ask.
        self.assertNotIn(freerdp.EXIT_AUTH_FAILED, freerdp.NORMAL_EXIT_CODES)
        self.assertIsNotNone(freerdp.describe_exit(freerdp.EXIT_AUTH_FAILED))

    def test_retry_limit_is_three(self):
        from lumenrdc_app.ui import main_window

        self.assertEqual(main_window.MAX_AUTH_ATTEMPTS, 3)
        self.assertIn("credentials", main_window.AUTH_FAILED_MESSAGE.lower())


class GatewayCredentialSourceTest(unittest.TestCase):
    """gatewaycredentialssource in/out of the .rdp file — milestone 3.3."""

    def test_round_trip(self):
        st = Settings.new_default()
        st.gatewayhostname = "gw.fabrikam.com"
        st.gatewaycredentialssource = S.GW_CRED_SMARTCARD
        self.assertIn("gatewaycredentialssource:i:1", st.rdp.dumps())

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "gw.rdp")
            st.save(path)
            again = Settings.load(path)
        self.assertEqual(again.gatewaycredentialssource, S.GW_CRED_SMARTCARD)

    def test_default_is_select_later(self):
        self.assertEqual(
            Settings.new_default().gatewaycredentialssource, S.GW_CRED_ANY
        )

    def test_dialog_offers_every_documented_source(self):
        from lumenrdc_app.ui.dialogs import GatewayDialog

        values = [value for value, _label in GatewayDialog.CRED_SOURCE]
        self.assertEqual(
            sorted(values), sorted([S.GW_CRED_NTLM, S.GW_CRED_SMARTCARD, S.GW_CRED_ANY])
        )


class OpenFlagTest(unittest.TestCase):
    """The /open flag for the desktop action — milestone 6.2."""

    def test_both_spellings(self):
        self.assertTrue(parse(["/open"]).open_file)
        self.assertTrue(parse(["--open"]).open_file)

    def test_absent_by_default(self):
        self.assertFalse(parse([]).open_file)

    def test_does_not_auto_connect(self):
        # Opening the file chooser must not also connect.
        self.assertFalse(parse(["/open"]).auto_connect)

    def test_listed_in_usage(self):
        from lumenrdc_app.cli import USAGE

        self.assertIn("/open", USAGE)


class DesktopFileTest(unittest.TestCase):
    """The .desktop file — milestone 6.2."""

    def setUp(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        from lumenrdc_app import APP_ID

        path = os.path.join(root, "packaging", f"{APP_ID}.desktop")
        with open(path, encoding="utf-8") as fh:
            self.text = fh.read()

    def test_declares_both_actions(self):
        self.assertIn("Actions=NewConnection;OpenFile;", self.text)
        self.assertIn("[Desktop Action NewConnection]", self.text)
        self.assertIn("[Desktop Action OpenFile]", self.text)

    def test_actions_use_the_substituted_launcher(self):
        # Every Exec must go through @EXEC@, otherwise the action calls a bare
        # "mstsc" and breaks when ~/.local/bin isn't in the desktop session's PATH.
        execs = [l for l in self.text.splitlines() if l.startswith("Exec=")]
        self.assertEqual(len(execs), 3)
        for line in execs:
            self.assertTrue(line.startswith("Exec=@EXEC@"), line)

    def test_open_action_passes_the_flag(self):
        self.assertIn("Exec=@EXEC@ /open", self.text)


class LightThemeOnlyTest(unittest.TestCase):
    """Only one light palette remains — milestone 4.4 settled on dropping the dark branch."""

    def test_no_dark_rules_left_in_css(self):
        # A leftover ".dark" rule would be dead code: nothing adds that class anymore.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(
            os.path.join(root, "lumenrdc_app", "ui", "style.css"), encoding="utf-8"
        ) as fh:
            css = fh.read()
        self.assertNotIn(".dark", css)

    def test_theme_class_never_adds_dark(self):
        # Even if someone still sets the MSTSC_DARK variable out of 0.x habit.
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        from lumenrdc_app.ui import common

        with mock.patch.dict(os.environ, {"MSTSC_DARK": "1"}):
            window = Gtk.Window()
            common.apply_theme_class(window)
            ctx = window.get_style_context()
            self.assertTrue(ctx.has_class("lumenrdc"))
            self.assertFalse(ctx.has_class("dark"))

    def test_dark_switch_is_gone_from_the_code(self):
        from lumenrdc_app.ui import app, common

        self.assertFalse(hasattr(common, "prefers_dark"))
        self.assertTrue(hasattr(app, "_force_light_theme"))


if __name__ == "__main__":
    unittest.main()
