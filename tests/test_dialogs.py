"""The pure-logic parts of the dialogs — the widgets are checked by screenshot."""

from __future__ import annotations

import unittest

from lumenrdc_app.ui.dialogs import split_user_domain


class SplitUserDomainTest(unittest.TestCase):
    def test_plain_user(self):
        self.assertEqual(split_user_domain("alice"), ("alice", ""))

    def test_down_level_logon(self):
        self.assertEqual(split_user_domain("CONTOSO\\bob"), ("bob", "CONTOSO"))

    def test_user_principal_name(self):
        self.assertEqual(
            split_user_domain("carol@corp.example.com"),
            ("carol", "corp.example.com"),
        )

    def test_backslash_wins_over_at(self):
        # "DOM\\a@b" is the down-level form; the part after "\\" keeps the "@".
        self.assertEqual(split_user_domain("DOM\\a@b"), ("a@b", "DOM"))

    def test_whitespace_trimmed(self):
        self.assertEqual(split_user_domain("  DOM\\u  "), ("u", "DOM"))


if __name__ == "__main__":
    unittest.main()
