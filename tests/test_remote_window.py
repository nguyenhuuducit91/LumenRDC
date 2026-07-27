"""Find and control the window FreeRDP opens itself (multimon mode).

Only the pure logic is tested: parsing xprop output and the available()
condition. Actual control (fullscreen / iconify via a foreign GdkWindow) must be
tested with a real window, which is part of manual verification.
"""

from __future__ import annotations

import unittest
from unittest import mock

from lumenrdc_app.ui import remote_window


class AvailableTest(unittest.TestCase):
    def test_needs_xprop(self):
        with mock.patch.object(remote_window.shutil, "which", return_value=None):
            self.assertFalse(remote_window.available())

    def test_needs_an_x11_display(self):
        with mock.patch.object(
            remote_window.shutil, "which", return_value="/usr/bin/xprop"
        ), mock.patch.object(remote_window, "_x11_window_class", return_value=None):
            self.assertFalse(remote_window.available())

    def test_available_when_both_present(self):
        with mock.patch.object(
            remote_window.shutil, "which", return_value="/usr/bin/xprop"
        ), mock.patch.object(remote_window, "_x11_window_class", return_value=object()):
            self.assertTrue(remote_window.available())


class ParsingTest(unittest.TestCase):
    def test_client_list_is_read_as_window_ids(self):
        out = "_NET_CLIENT_LIST(WINDOW): window id # 0x1600003, 0x2200005\n"
        with mock.patch.object(remote_window, "_xprop", return_value=out):
            self.assertEqual(
                remote_window._client_list(), [0x1600003, 0x2200005]
            )

    def test_client_list_survives_junk(self):
        for out in ("", "nothing here\n", "_NET_CLIENT_LIST: not found.\n"):
            with mock.patch.object(remote_window, "_xprop", return_value=out):
                self.assertEqual(remote_window._client_list(), [])

    def test_pid_is_read_from_the_property(self):
        out = "_NET_WM_PID(CARDINAL) = 12345\n"
        with mock.patch.object(remote_window, "_xprop", return_value=out):
            self.assertEqual(remote_window._pid_of(0x1), 12345)

    def test_missing_pid_property_is_none(self):
        with mock.patch.object(remote_window, "_xprop", return_value=""):
            self.assertIsNone(remote_window._pid_of(0x1))

    def test_find_gives_up_quietly_without_x11(self):
        with mock.patch.object(remote_window, "_x11_window_class", return_value=None):
            self.assertIsNone(remote_window.RemoteWindow.find_for_pid(1234))


if __name__ == "__main__":
    unittest.main()
