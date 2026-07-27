"""Per-machine connection profiles.

Every test points XDG_CONFIG_HOME at a temporary directory, so it doesn't touch
the real configuration of whoever runs the tests.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from lumenrdc_app import profiles
from lumenrdc_app.settings import Settings


class ProfileTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _settings(self, host: str = "pc.example.com") -> Settings:
        st = Settings.new_default()
        st.full_address = host
        st.set_display_username("CONTOSO\\alice")
        st.desktopwidth, st.desktopheight = 1280, 800
        st.fullscreen = False
        return st


class SlugTest(ProfileTestCase):
    def test_case_and_separators_are_normalised(self):
        self.assertEqual(profiles.slug("PC.Example.COM"), "pc.example.com")

    def test_port_and_unsafe_characters_become_underscore(self):
        self.assertEqual(profiles.slug("10.0.0.1:3390"), "10.0.0.1_3390")

    def test_path_traversal_cannot_escape_the_directory(self):
        path = profiles.path_for("../../etc/passwd")
        self.assertEqual(os.path.dirname(path), profiles.profiles_dir())

    def test_empty_host_still_yields_a_name(self):
        self.assertEqual(profiles.slug("   "), "unnamed")


class SaveLoadTest(ProfileTestCase):
    def test_round_trip_keeps_username_and_settings(self):
        st = self._settings()
        st.redirectprinters = False
        st.session_bpp = 16
        self.assertTrue(profiles.save(st))

        back = profiles.load("pc.example.com")
        self.assertIsNotNone(back)
        self.assertEqual(back.display_username, "CONTOSO\\alice")
        self.assertEqual((back.desktopwidth, back.desktopheight), (1280, 800))
        self.assertFalse(back.redirectprinters)
        self.assertEqual(back.session_bpp, 16)

    def test_lookup_is_case_insensitive(self):
        profiles.save(self._settings("PC.Example.com"))
        self.assertIsNotNone(profiles.load("pc.example.COM"))

    def test_loaded_profile_is_not_treated_as_an_open_file(self):
        # A profile is only a starting value: Save must still ask for a file name.
        profiles.save(self._settings())
        self.assertIsNone(profiles.load("pc.example.com").path)

    def test_saving_does_not_change_the_open_file_path(self):
        st = self._settings()
        st.rdp.path = "/home/someone/work.rdp"
        profiles.save(st)
        self.assertEqual(st.rdp.path, "/home/someone/work.rdp")

    def test_password_never_reaches_the_profile_file(self):
        st = self._settings()
        st.password = "hunter2"
        profiles.save(st)
        # The .rdp file is written in UTF-16 like on Windows, so read it raw and
        # check both encodings to be sure.
        with open(profiles.path_for("pc.example.com"), "rb") as fh:
            raw = fh.read()
        self.assertNotIn(b"hunter2", raw)
        self.assertNotIn("hunter2".encode("utf-16-le"), raw)

    def test_missing_profile_returns_none(self):
        self.assertIsNone(profiles.load("never-seen"))

    def test_host_without_a_name_is_not_saved(self):
        st = Settings.new_default()
        self.assertFalse(profiles.save(st))


class HostsTest(ProfileTestCase):
    def test_lists_saved_hosts_newest_first(self):
        for host, mtime in (("old.example", 1000), ("new.example", 2000)):
            profiles.save(self._settings(host))
            os.utime(profiles.path_for(host), (mtime, mtime))
        self.assertEqual(profiles.hosts(), ["new.example", "old.example"])

    def test_empty_when_nothing_saved(self):
        self.assertEqual(profiles.hosts(), [])

    def test_delete_removes_the_profile(self):
        profiles.save(self._settings())
        self.assertTrue(profiles.delete("pc.example.com"))
        self.assertFalse(profiles.exists("pc.example.com"))


if __name__ == "__main__":
    unittest.main()
