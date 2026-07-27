"""The About tab — the pure-data parts.

Building the real widgets needs GTK and a display, which is part of manual
testing; here we only guard the things that break silently: the QR image files
really ship in the package, the version shown on the tab is the package version,
and the links are well-formed.
"""

from __future__ import annotations

import os
import unittest

from lumenrdc_app.ui.tabs import about


class AssetsTest(unittest.TestCase):
    def test_qr_files_shipped(self):
        # install.sh and build-deb.sh copy lumenrdc_app whole, so the images must
        # live inside the package, not outside the repo.
        for _caption, filename in about.DONATE_QR:
            path = about.asset(filename)
            self.assertTrue(os.path.isfile(path), f"missing {filename}")
            self.assertIn("lumenrdc_app", path)

    def test_assets_inside_package(self):
        package = os.path.dirname(os.path.dirname(os.path.abspath(about.__file__)))
        self.assertTrue(about.ASSETS.startswith(package))


class ContentTest(unittest.TestCase):
    def test_version_matches_package(self):
        from lumenrdc_app import __version__

        self.assertTrue(__version__)
        # The tab shows "v" + __version__; read the variable directly so it can't drift on a bump.
        self.assertEqual(about.__dict__["__version__"], __version__)

    def test_links_well_formed(self):
        self.assertIn("@", about.EMAIL)
        self.assertTrue(about.PHONE.isdigit())
        # The displayed number differs from the dialing number only by spaces.
        self.assertEqual(about.PHONE_TEXT.replace(" ", ""), about.PHONE)

    def test_github_link_present(self):
        # The GitHub row in the Developer block takes its URL from the package, not hard-coded.
        from lumenrdc_app import GITHUB_URL

        self.assertTrue(GITHUB_URL.startswith("https://github.com/"))
        self.assertIn("LumenRDC", GITHUB_URL)


class LanguageTest(unittest.TestCase):
    """Visible strings must be English — catch any leftover Vietnamese."""

    VIETNAMESE = "ăâđêôơưàảãáạằẳẵắặèẻẽéẹìỉĩíịòỏõóọùủũúụỳỷỹýỵ"

    def test_visible_strings_are_english(self):
        visible = [
            about.TAGLINE,
            about.DEVELOPER_TITLE,
            about.DONATE_TITLE,
            about.DONATE_TEXT,
            about.FOOTER,
            *(caption for caption, _f in about.DONATE_QR),
        ]
        for text in visible:
            lowered = text.lower()
            found = [ch for ch in self.VIETNAMESE if ch in lowered]
            self.assertEqual(found, [], f"Vietnamese left in: {text}")

    def test_developer_name_kept_as_is(self):
        # A personal name keeps its diacritics, not transliterated.
        self.assertEqual(about.DEVELOPER, "Nguyễn Hữu Đức")


if __name__ == "__main__":
    unittest.main()
