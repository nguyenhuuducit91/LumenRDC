"""The rename to LumenRDC — guard the spots where a careless change loses user data.

The three identifiers below are data-lookup keys, not display labels: changing
them without a migration step makes saved profiles, history and passwords
effectively vanish from the app.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

import lumenrdc_app
from lumenrdc_app import config, creds


class IdentityTest(unittest.TestCase):
    def test_app_id_has_no_company_prefix(self):
        # APP_ID determines the .desktop file name, the icon name and the MIME file.
        self.assertEqual(
            lumenrdc_app.APP_ID, "io.github.nguyenhuuducit91.LumenRDC"
        )
        self.assertNotIn("vietis", lumenrdc_app.APP_ID.lower())

    def test_version(self):
        self.assertEqual(lumenrdc_app.__version__, "1.0.3")

    def test_wm_class_matches_desktop_file(self):
        # A mismatch makes the dock split our window and FreeRDP's into two icons.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(root, "packaging", f"{lumenrdc_app.APP_ID}.desktop")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn(f"StartupWMClass={lumenrdc_app.WM_CLASS}", text)
        self.assertIn(f"Icon={lumenrdc_app.APP_ID}", text)

    def test_github_url_points_at_the_project(self):
        self.assertEqual(
            lumenrdc_app.GITHUB_URL,
            "https://github.com/nguyenhuuducit91/LumenRDC",
        )


class EnvFallbackTest(unittest.TestCase):
    """Environment variables: the new name takes priority, the old one still accepted."""

    def test_new_name_wins(self):
        with mock.patch.dict(
            os.environ, {"LUMENRDC_EMBED": "1", "MSTSC_EMBED": "0"}, clear=True
        ):
            self.assertEqual(lumenrdc_app.env("EMBED"), "1")

    def test_old_name_still_read(self):
        with mock.patch.dict(os.environ, {"MSTSC_EMBED": "0"}, clear=True):
            self.assertEqual(lumenrdc_app.env("EMBED"), "0")

    def test_default_when_neither_is_set(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(lumenrdc_app.env("EMBED", "fallback"), "fallback")


class ConfigMigrationTest(unittest.TestCase):
    """~/.config/mstsc -> ~/.config/lumenrdc."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        patcher = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _legacy_dir(self) -> str:
        old = os.path.join(self.tmp, "mstsc")
        os.makedirs(old, exist_ok=True)
        return old

    def test_old_directory_is_renamed(self):
        old = self._legacy_dir()
        with open(os.path.join(old, "recent"), "w", encoding="utf-8") as fh:
            fh.write("pc-a\n")

        path = config.config_dir()
        self.assertEqual(os.path.basename(path), config.CONFIG_NAME)
        self.assertFalse(os.path.exists(old))
        # The data comes along, not just the empty directory.
        self.assertEqual(config.load_recent(), ["pc-a"])

    def test_both_directories_present_keeps_them_apart(self):
        # Already ran the new build but the old directory lingers: don't merge
        # them, or the old history would overwrite the one in use.
        old = self._legacy_dir()
        os.makedirs(os.path.join(self.tmp, config.CONFIG_NAME))
        self.assertEqual(os.path.basename(config.config_dir()), config.CONFIG_NAME)
        self.assertTrue(os.path.isdir(old))

    def test_no_old_directory_is_fine(self):
        self.assertEqual(os.path.basename(config.config_dir()), config.CONFIG_NAME)


class KeyringSchemaTest(unittest.TestCase):
    """The keyring schema is renamed but can still read the old build's entries."""

    def test_schema_names(self):
        self.assertEqual(creds.SCHEMA_NAME, f"{lumenrdc_app.APP_ID}.Credential")
        self.assertEqual(
            creds.LEGACY_SCHEMA_NAME, f"{lumenrdc_app.LEGACY_ID}.Credential"
        )
        self.assertNotEqual(creds.SCHEMA_NAME, creds.LEGACY_SCHEMA_NAME)

    def test_migration_helper_exists(self):
        # The lookup path must call it, otherwise the old passwords become
        # invisible. load() delegates to _lookup(); what matters is that the
        # migration is somewhere on the way to the keyring, not which function.
        self.assertTrue(callable(creds._migrate_legacy))
        import inspect

        path = inspect.getsource(creds.load) + inspect.getsource(creds._lookup)
        self.assertIn("_migrate_legacy", path)


if __name__ == "__main__":
    unittest.main()
