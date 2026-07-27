"""Update checks: version comparison, release JSON parsing, throttle, settings.

No network access — the download function takes a fake ``opener``, and the
config part uses a temporary directory via XDG_CONFIG_HOME.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

from lumenrdc_app import updates


# A trimmed sample of the GitHub /releases/latest response.
SAMPLE = {
    "tag_name": "v1.2.0",
    "name": "LumenRDC 1.2.0",
    "html_url": "https://github.com/nguyenhuuducit91/LumenRDC/releases/tag/v1.2.0",
    "body": "Bug fixes and a new tab.",
    "published_at": "2026-08-01T00:00:00Z",
    "assets": [
        {"name": "lumenrdc_1.2.0.deb.sha256",
         "browser_download_url": "https://example/lumenrdc_1.2.0.deb.sha256"},
        {"name": "lumenrdc_1.2.0.deb",
         "browser_download_url": "https://example/lumenrdc_1.2.0.deb"},
    ],
}


def fake_opener(payload, *, status=200, http_error=None, url_error=None):
    """Return a function to use in place of urlopen."""
    def opener(request, timeout=None):
        if http_error is not None:
            raise urllib.error.HTTPError(
                request.full_url, http_error, "err", {}, None
            )
        if url_error is not None:
            raise urllib.error.URLError(url_error)
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        resp = io.BytesIO(body)
        resp.__enter__ = lambda: resp
        resp.__exit__ = lambda *a: False
        return resp
    return opener


class VersionCompareTest(unittest.TestCase):
    def test_basic_ordering(self):
        self.assertTrue(updates.is_newer("1.2.0", "1.1.0"))
        self.assertTrue(updates.is_newer("1.0.2", "1.0.1"))
        self.assertTrue(updates.is_newer("2.0.0", "1.9.9"))
        self.assertFalse(updates.is_newer("1.0.1", "1.0.1"))
        self.assertFalse(updates.is_newer("1.0.0", "1.0.1"))

    def test_v_prefix_ignored(self):
        self.assertFalse(updates.is_newer("v1.0.1", "1.0.1"))
        self.assertTrue(updates.is_newer("v1.1.0", "v1.0.1"))

    def test_differing_length(self):
        self.assertTrue(updates.is_newer("1.0.1", "1.0"))
        self.assertFalse(updates.is_newer("1.0", "1.0.1"))
        self.assertFalse(updates.is_newer("1.0.0", "1.0"))

    def test_prerelease_is_older_than_stable(self):
        self.assertTrue(updates.is_newer("1.2.0", "1.2.0-rc1"))
        self.assertFalse(updates.is_newer("1.2.0-rc1", "1.2.0"))
        self.assertTrue(updates.is_newer("1.2.0-rc2", "1.2.0-rc1"))

    def test_garbage_does_not_crash(self):
        # A malformed string must still compare without raising.
        updates.version_key("")
        updates.version_key("not-a-number")
        self.assertFalse(updates.is_newer("", "1.0.0"))


class ApiUrlTest(unittest.TestCase):
    def test_derived_from_github_url(self):
        url = updates.releases_api_url()
        self.assertEqual(
            url,
            "https://api.github.com/repos/nguyenhuuducit91/LumenRDC/releases/latest",
        )

    def test_env_override(self):
        with mock.patch.dict(os.environ, {"LUMENRDC_UPDATE_API": "https://x/y"}):
            self.assertEqual(updates.releases_api_url(), "https://x/y")


class DisableTest(unittest.TestCase):
    def test_disabled_flag(self):
        for value in ("1", "true", "yes", "TRUE"):
            with mock.patch.dict(os.environ, {"LUMENRDC_NO_UPDATE_CHECK": value}):
                self.assertTrue(updates.update_disabled())
        for value in ("", "0", "false", "no"):
            with mock.patch.dict(os.environ, {"LUMENRDC_NO_UPDATE_CHECK": value}):
                self.assertFalse(updates.update_disabled())


class FetchTest(unittest.TestCase):
    def test_parses_release_and_picks_deb_asset(self):
        rel = updates.fetch_latest(url="https://x", opener=fake_opener(SAMPLE))
        self.assertEqual(rel.version, "1.2.0")
        self.assertEqual(rel.tag, "v1.2.0")
        self.assertEqual(rel.deb_url, "https://example/lumenrdc_1.2.0.deb")
        self.assertIn("releases/tag", rel.url)
        self.assertIn("Bug fixes", rel.notes)

    def test_no_deb_asset(self):
        payload = {**SAMPLE, "assets": []}
        rel = updates.fetch_latest(url="https://x", opener=fake_opener(payload))
        self.assertIsNone(rel.deb_url)

    def test_missing_tag_is_error(self):
        with self.assertRaises(updates.UpdateError):
            updates.fetch_latest(url="https://x", opener=fake_opener({"assets": []}))

    def test_404_no_releases(self):
        with self.assertRaises(updates.UpdateError):
            updates.fetch_latest(url="https://x", opener=fake_opener(None, http_error=404))

    def test_network_error(self):
        with self.assertRaises(updates.UpdateError):
            updates.fetch_latest(
                url="https://x", opener=fake_opener(None, url_error="down")
            )

    def test_bad_json(self):
        with self.assertRaises(updates.UpdateError):
            updates.fetch_latest(url="https://x", opener=fake_opener(b"{not json"))


class DownloadTest(unittest.TestCase):
    """download() writes to a temp file then renames; swallows errors into UpdateError."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _dest(self, name="lumenrdc.deb"):
        return os.path.join(self.tmp.name, name)

    def test_writes_file_and_returns_path(self):
        dest = self._dest()
        path = updates.download(
            "https://example/x.deb", dest, opener=fake_opener(b"DEBDATA")
        )
        self.assertEqual(path, dest)
        with open(dest, "rb") as fh:
            self.assertEqual(fh.read(), b"DEBDATA")

    def test_progress_is_reported(self):
        seen = []
        updates.download(
            "https://example/x.deb",
            self._dest(),
            opener=fake_opener(b"abcd"),
            progress=lambda done, total: seen.append((done, total)),
        )
        # At least one block was read, and the final total matches the byte count.
        self.assertTrue(seen)
        self.assertEqual(seen[-1][0], 4)

    def test_rejects_non_https(self):
        for url in ("http://example/x.deb", "file:///etc/passwd", "ftp://x/y"):
            with self.assertRaises(updates.UpdateError):
                updates.download(url, self._dest(), opener=fake_opener(b"x"))
        # Rejected before touching the network, so no .part file is left behind.
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_network_error_leaves_no_partial(self):
        dest = self._dest()
        with self.assertRaises(updates.UpdateError):
            updates.download(
                "https://example/x.deb", dest, opener=fake_opener(None, url_error="down")
            )
        self.assertFalse(os.path.exists(dest))
        self.assertFalse(os.path.exists(dest + ".part"))

    def test_http_error_leaves_no_partial(self):
        dest = self._dest()
        with self.assertRaises(updates.UpdateError):
            updates.download(
                "https://example/x.deb", dest, opener=fake_opener(None, http_error=500)
            )
        self.assertFalse(os.path.exists(dest + ".part"))


class CheckTest(unittest.TestCase):
    """check() wraps any error in the result instead of raising."""

    def test_available(self):
        result = updates.check(
            current="1.0.1", url="https://x", opener=fake_opener(SAMPLE)
        )
        self.assertIsNone(result.error)
        self.assertTrue(result.available)
        self.assertEqual(result.latest, "1.2.0")

    def test_up_to_date(self):
        result = updates.check(
            current="1.2.0", url="https://x", opener=fake_opener(SAMPLE)
        )
        self.assertFalse(result.available)
        self.assertIsNone(result.error)

    def test_error_is_swallowed(self):
        result = updates.check(
            current="1.0.1", url="https://x", opener=fake_opener(None, url_error="x")
        )
        self.assertIsNotNone(result.error)
        self.assertFalse(result.available)


class ConfigStateTest(unittest.TestCase):
    """Update-check settings written to / read from state.json."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def _config(self):
        from lumenrdc_app import config

        return config

    def test_auto_default_true(self):
        self.assertTrue(self._config().update_auto_enabled())

    def test_auto_round_trip(self):
        config = self._config()
        config.set_update_auto(False)
        self.assertFalse(config.update_auto_enabled())
        config.set_update_auto(True)
        self.assertTrue(config.update_auto_enabled())

    def test_last_check_round_trip(self):
        config = self._config()
        self.assertEqual(config.update_last_check(), 0.0)
        config.set_update_last_check(1234.5)
        self.assertEqual(config.update_last_check(), 1234.5)

    def test_notified_version_round_trip(self):
        config = self._config()
        self.assertEqual(config.update_notified_version(), "")
        config.set_update_notified_version("1.2.0")
        self.assertEqual(config.update_notified_version(), "1.2.0")

    def test_state_keys_are_independent(self):
        config = self._config()
        config.set_update_auto(False)
        config.set_update_last_check(99.0)
        config.set_update_notified_version("2.0.0")
        # Writing three keys must not clobber each other.
        self.assertFalse(config.update_auto_enabled())
        self.assertEqual(config.update_last_check(), 99.0)
        self.assertEqual(config.update_notified_version(), "2.0.0")

    def test_corrupt_state_file_is_treated_as_empty(self):
        config = self._config()
        os.makedirs(config.config_dir(), exist_ok=True)
        with open(config.state_path(), "w") as fh:
            fh.write("{ this is not json")
        self.assertEqual(config.load_state(), {})
        self.assertTrue(config.update_auto_enabled())     # back to the default


if __name__ == "__main__":
    unittest.main()
