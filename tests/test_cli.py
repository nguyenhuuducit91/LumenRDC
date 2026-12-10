"""mstsc-style command-line arguments and how they override the .rdp file."""

from __future__ import annotations

import os
import tempfile
import unittest

from lumenrdc_app import cli
from lumenrdc_app import settings as S
from lumenrdc_app.ui import app as ui_app


class ParseTest(unittest.TestCase):
    def test_empty(self):
        opts = cli.parse([])
        self.assertIsNone(opts.server)
        self.assertIsNone(opts.path)
        self.assertFalse(opts.auto_connect)

    def test_server(self):
        self.assertEqual(cli.parse(["/v:pc.fabrikam.com"]).server, "pc.fabrikam.com")
        self.assertEqual(cli.parse(["/v:pc:3390"]).server, "pc:3390")
        self.assertTrue(cli.parse(["/v:pc"]).auto_connect)

    def test_size(self):
        opts = cli.parse(["/v:pc", "/w:1920", "/h:1080"])
        self.assertEqual((opts.width, opts.height), (1920, 1080))
        with self.assertRaises(cli.CliError):
            cli.parse(["/w:1920"])           # missing /h
        with self.assertRaises(cli.CliError):
            cli.parse(["/w:0", "/h:0"])

    def test_switches(self):
        opts = cli.parse(["/f", "/span", "/multimon", "/admin", "/prompt", "/public"])
        self.assertTrue(opts.fullscreen and opts.span and opts.multimon)
        self.assertTrue(opts.admin and opts.prompt and opts.public)

    def test_restricted_admin(self):
        opts = cli.parse(["/restrictedAdmin"])
        self.assertTrue(opts.restricted_admin)
        self.assertFalse(opts.prompt)              # not confused with /prompt

    def test_file_argument(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "conn.rdp")
            open(path, "w").close()
            self.assertEqual(cli.parse([path]).path, path)
            # An absolute path also starts with "/" like an mstsc argument.
            self.assertEqual(cli.parse(["/edit", path]).path, path)
            self.assertTrue(cli.parse(["/edit", path]).edit)
            self.assertFalse(cli.parse(["/edit", path]).auto_connect)

    def test_relative_path_becomes_absolute(self):
        self.assertTrue(os.path.isabs(cli.parse(["conn.rdp"]).path))

    def test_unknown_option(self):
        with self.assertRaises(cli.CliError):
            cli.parse(["/khong-co-that"])

    def test_two_files(self):
        with self.assertRaises(cli.CliError):
            cli.parse(["a.rdp", "b.rdp"])

    def test_help_and_version(self):
        self.assertTrue(cli.parse(["/?"]).help)
        self.assertTrue(cli.parse(["--help"]).help)
        self.assertTrue(cli.parse(["--version"]).version)


class OverrideTest(unittest.TestCase):
    """Command-line arguments must beat the values read from the file, like mstsc."""

    def _apply(self, argv):
        from lumenrdc_app.settings import Settings

        st = Settings.new_default()
        st.full_address = "trong-file.example.com"
        ui_app._apply_overrides(st, cli.parse(argv))
        return st

    def test_server_overrides_file(self):
        self.assertEqual(self._apply(["/v:pc"]).full_address, "pc")

    def test_size_forces_windowed(self):
        st = self._apply(["/w:1280", "/h:800"])
        self.assertEqual((st.desktopwidth, st.desktopheight), (1280, 800))
        self.assertFalse(st.fullscreen)

    def test_fullscreen_wins_over_size(self):
        st = self._apply(["/w:1280", "/h:800", "/f"])
        self.assertTrue(st.fullscreen)

    def test_admin_and_span_and_multimon(self):
        st = self._apply(["/admin", "/span", "/multimon"])
        self.assertTrue(st.administrative_session)
        self.assertTrue(st.use_multimon)
        self.assertTrue(st.rdp.get_bool("span monitors"))

    def test_restricted_admin_override(self):
        self.assertTrue(self._apply(["/restrictedAdmin"]).restricted_admin)

    def test_prompt_drops_saved_password(self):
        from lumenrdc_app.settings import Settings

        st = Settings.new_default()
        st.password = "hunter2"
        ui_app._apply_overrides(st, cli.parse(["/prompt"]))
        self.assertIsNone(st.password)
        self.assertTrue(st.prompt_for_credentials)


class SettingsHelperTest(unittest.TestCase):
    """A few error-prone spots in the model: splitting host/port and the user name."""

    def _st(self, address):
        from lumenrdc_app.settings import Settings

        st = Settings.new_default()
        st.full_address = address
        return st

    def test_host_and_port(self):
        for address, host, port in [
            ("pc.fabrikam.com", "pc.fabrikam.com", 3389),
            ("pc.fabrikam.com:3390", "pc.fabrikam.com", 3390),
            ("192.168.1.10", "192.168.1.10", 3389),
            ("[2001:db8::1]", "[2001:db8::1]", 3389),
            ("[2001:db8::1]:3390", "[2001:db8::1]", 3390),
        ]:
            st = self._st(address)
            self.assertEqual((st.host, st.port), (host, port), address)

    def test_display_username(self):
        st = self._st("pc")
        st.set_display_username("CONTOSO\\jdoe")
        self.assertEqual((st.domain, st.username), ("CONTOSO", "jdoe"))
        self.assertEqual(st.display_username, "CONTOSO\\jdoe")

        st.set_display_username("jdoe@fabrikam.com")
        self.assertEqual(st.domain, "")
        self.assertEqual(st.display_username, "jdoe@fabrikam.com")

    def test_bare_username_clears_old_domain(self):
        # Typing just "user" after a domain was saved must not turn into
        # DOMAIN\user in the password prompt.
        st = self._st("pc")
        st.set_display_username("vietis.vn\\duc.nguyenhuu")
        st.set_display_username("duc.nguyenhuu")
        self.assertEqual((st.domain, st.username), ("", "duc.nguyenhuu"))
        self.assertEqual(st.display_username, "duc.nguyenhuu")

    def test_experience_preset_follows_speed(self):
        st = self._st("pc")
        st.apply_experience_preset(S.CONN_MODEM)
        self.assertFalse(st.get_effect(0))          # Desktop background
        st.apply_experience_preset(S.CONN_LAN)
        self.assertTrue(all(st.get_effect(i) for i in range(7)))

    def test_effect_inversion(self):
        """A "disable ..." key is stored with the inverse meaning of the checkbox."""
        st = self._st("pc")
        st.set_effect(0, True)                      # Desktop background
        self.assertEqual(st.rdp.get_int("disable wallpaper"), 0)
        st.set_effect(0, False)
        self.assertEqual(st.rdp.get_int("disable wallpaper"), 1)


if __name__ == "__main__":
    unittest.main()
