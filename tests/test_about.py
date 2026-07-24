"""Tab About — kiểm phần thuần dữ liệu.

Dựng widget thật cần GTK và một display, thuộc phần kiểm thủ công; ở đây chỉ
canh mấy thứ dễ hỏng âm thầm: file ảnh QR có thật trong gói, phiên bản hiện
trên tab đúng là phiên bản của gói, và các đường liên kết đúng dạng.
"""

from __future__ import annotations

import os
import unittest

from lumenrdc_app.ui.tabs import about


class AssetsTest(unittest.TestCase):
    def test_qr_files_shipped(self):
        # install.sh và build-deb.sh chép nguyên lumenrdc_app, nên ảnh phải nằm
        # trong gói chứ không phải ngoài repo.
        for _caption, filename in about.DONATE_QR:
            path = about.asset(filename)
            self.assertTrue(os.path.isfile(path), f"thiếu {filename}")
            self.assertIn("lumenrdc_app", path)

    def test_assets_inside_package(self):
        package = os.path.dirname(os.path.dirname(os.path.abspath(about.__file__)))
        self.assertTrue(about.ASSETS.startswith(package))


class ContentTest(unittest.TestCase):
    def test_version_matches_package(self):
        from lumenrdc_app import __version__

        self.assertTrue(__version__)
        # Tab hiện "v" + __version__; đọc thẳng biến để khỏi lệch khi lên bản.
        self.assertEqual(about.__dict__["__version__"], __version__)

    def test_links_well_formed(self):
        self.assertIn("@", about.EMAIL)
        self.assertTrue(about.PHONE.isdigit())
        # Số hiển thị chỉ khác số quay ở dấu cách.
        self.assertEqual(about.PHONE_TEXT.replace(" ", ""), about.PHONE)

    def test_github_link_present(self):
        # Dòng GitHub trong khối Developer lấy URL từ gói, không hard-code.
        from lumenrdc_app import GITHUB_URL

        self.assertTrue(GITHUB_URL.startswith("https://github.com/"))
        self.assertIn("LumenRDC", GITHUB_URL)


class LanguageTest(unittest.TestCase):
    """Chữ hiển thị phải là tiếng Anh — bắt lỗi sót lại chuỗi tiếng Việt."""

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
            self.assertEqual(found, [], f"còn tiếng Việt trong: {text}")

    def test_developer_name_kept_as_is(self):
        # Tên riêng thì giữ nguyên dấu, không phiên âm.
        self.assertEqual(about.DEVELOPER, "Nguyễn Hữu Đức")


if __name__ == "__main__":
    unittest.main()
