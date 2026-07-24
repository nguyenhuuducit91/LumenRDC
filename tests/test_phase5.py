"""Phase 5 — phần logic thuần của những việc vừa làm.

Widget GTK thì kiểm bằng tay (và bằng ảnh chụp offscreen); ở đây chỉ canh
những chỗ hỏng âm thầm: danh sách MRU, mã thoát dẫn tới hỏi lại mật khẩu,
khoá gateway round-trip, cờ dòng lệnh mới, và desktop action.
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
    """config.remove_recent — mốc 2.2."""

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
        # Windows không phân biệt hoa thường trong tên máy; danh sách cũng vậy.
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
    """Máy có hồ sơ được in đậm trong ô Computer — mốc 2.3 lấy dữ liệu ở đây."""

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
    """Mã thoát 134 dẫn tới hỏi lại mật khẩu — mốc 3.2."""

    def test_auth_failed_constant_matches_table(self):
        self.assertEqual(freerdp.EXIT_AUTH_FAILED, 134)
        self.assertIn(freerdp.EXIT_AUTH_FAILED, freerdp.EXIT_CODES)

    def test_auth_failure_is_not_a_normal_exit(self):
        # Nếu lọt vào NORMAL_EXIT_CODES thì phiên đóng im lặng, không ai hỏi lại.
        self.assertNotIn(freerdp.EXIT_AUTH_FAILED, freerdp.NORMAL_EXIT_CODES)
        self.assertIsNotNone(freerdp.describe_exit(freerdp.EXIT_AUTH_FAILED))

    def test_retry_limit_is_three(self):
        from lumenrdc_app.ui import main_window

        self.assertEqual(main_window.MAX_AUTH_ATTEMPTS, 3)
        self.assertIn("credentials", main_window.AUTH_FAILED_MESSAGE.lower())


class GatewayCredentialSourceTest(unittest.TestCase):
    """gatewaycredentialssource ra/vào file .rdp — mốc 3.3."""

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
    """Cờ /open cho desktop action — mốc 6.2."""

    def test_both_spellings(self):
        self.assertTrue(parse(["/open"]).open_file)
        self.assertTrue(parse(["--open"]).open_file)

    def test_absent_by_default(self):
        self.assertFalse(parse([]).open_file)

    def test_does_not_auto_connect(self):
        # Mở hộp thoại chọn file thì không được kết nối luôn.
        self.assertFalse(parse(["/open"]).auto_connect)

    def test_listed_in_usage(self):
        from lumenrdc_app.cli import USAGE

        self.assertIn("/open", USAGE)


class DesktopFileTest(unittest.TestCase):
    """File .desktop — mốc 6.2."""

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
        # Mọi Exec phải đi qua @EXEC@, kẻo action gọi "mstsc" trần và hỏng khi
        # ~/.local/bin không nằm trong PATH của phiên desktop.
        execs = [l for l in self.text.splitlines() if l.startswith("Exec=")]
        self.assertEqual(len(execs), 3)
        for line in execs:
            self.assertTrue(line.startswith("Exec=@EXEC@"), line)

    def test_open_action_passes_the_flag(self):
        self.assertIn("Exec=@EXEC@ /open", self.text)


class LightThemeOnlyTest(unittest.TestCase):
    """Chỉ còn một bảng màu sáng — mốc 4.4 chốt lại là bỏ hẳn nhánh tối."""

    def test_no_dark_rules_left_in_css(self):
        # Rule ".dark" mà còn sót thì thành mã chết: không ai gắn lớp đó nữa.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(
            os.path.join(root, "lumenrdc_app", "ui", "style.css"), encoding="utf-8"
        ) as fh:
            css = fh.read()
        self.assertNotIn(".dark", css)

    def test_theme_class_never_adds_dark(self):
        # Kể cả khi ai đó vẫn đặt biến MSTSC_DARK theo thói quen của bản 0.x.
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
