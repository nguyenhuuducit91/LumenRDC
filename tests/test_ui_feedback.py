"""What the connection dialog tells the user, and when it stops telling them.

These cover the notification bar and the connect flow — behaviour that only
exists once the widgets do, so the whole file skips on a machine with no display.
"""

from __future__ import annotations

import unittest
from unittest import mock

from lumenrdc_app.settings import Settings
from lumenrdc_app.ui import main_window as mw

from .gtk_support import fake_keyring, gtk_or_skip, isolated_config


class WindowTestCase(unittest.TestCase):
    """A real MainWindow on a temporary config directory and a fake keyring."""

    def setUp(self):
        self.Gtk = gtk_or_skip()
        config = isolated_config()
        config.__enter__()
        self.addCleanup(config.__exit__, None, None, None)

        from lumenrdc_app.ui.tabs import general

        keyring = fake_keyring(mw, general)
        self.keyring = keyring.__enter__()
        self.addCleanup(keyring.__exit__, None, None, None)

        self.window = mw.MainWindow(None, Settings.new_default())
        self.addCleanup(self.window.destroy)

    def pump(self):
        """Let GTK deliver anything already queued."""
        while self.Gtk.events_pending():
            self.Gtk.main_iteration_do(False)


class UpdateBannerTest(WindowTestCase):
    """The update banner shares the InfoBar with ordinary notifications."""

    def test_view_button_does_not_leak_onto_the_next_message(self):
        """A "Saved x.rdp" message must not carry the update's download button."""
        self.window.show_update_banner("9.9.9", "https://example.invalid/deb")
        self.assertTrue(self.window._update_button.get_visible())

        self.window.notify("Saved office.rdp.")
        self.assertFalse(self.window._update_button.get_visible())
        self.assertIsNone(self.window._update_url)

    def test_view_button_comes_back_for_a_later_update(self):
        self.window.notify("Saved office.rdp.")
        self.window.show_update_banner("9.9.9", "https://example.invalid/deb")
        self.assertTrue(self.window._update_button.get_visible())
        self.assertEqual(self.window._update_url, "https://example.invalid/deb")

    def test_response_without_the_url_opens_nothing(self):
        """After notify() cleared the url, pressing View must not open a page."""
        self.window.show_update_banner("9.9.9", "https://example.invalid/deb")
        self.window.notify("Saved office.rdp.")
        with mock.patch.object(mw.Gtk, "show_uri_on_window") as show:
            self.window._on_info_response(
                self.window.info, mw.MainWindow._RESPONSE_VIEW_UPDATE
            )
        show.assert_not_called()


class NotifyTimeoutTest(WindowTestCase):
    """One auto-hide countdown at a time, not one per message."""

    def test_a_second_message_replaces_the_first_countdown(self):
        self.window.notify("first")
        first = self.window._info_timeout
        self.assertIsNotNone(first)

        with mock.patch.object(mw.GLib, "source_remove") as remove:
            self.window.notify("second")
        remove.assert_called_once_with(first)
        self.assertNotEqual(self.window._info_timeout, first)

    def test_the_update_banner_cancels_any_pending_countdown(self):
        """It waits for the user, so a leftover timer must not pull it away."""
        self.window.notify("first")
        self.window.show_update_banner("9.9.9", "https://example.invalid/deb")
        self.assertIsNone(self.window._info_timeout)

    def test_the_bar_only_hides_for_the_message_still_showing(self):
        self.window.notify("first")
        self.window.notify("second")
        self.window._hide_info("first")
        self.assertTrue(self.window.info.get_visible())
        self.window._hide_info("second")
        self.assertFalse(self.window.info.get_visible())


class ProgressCancelTest(WindowTestCase):
    """Cancelling the certificate check hands the dialog straight back."""

    def test_cancel_re_enables_connect_immediately(self):
        """Not when the socket finally times out, which can be ten seconds later."""
        self.window._connecting = True
        self.window.connect_btn.set_sensitive(False)

        progress = mw._ProgressDialog(
            self.window, "Verifying...", on_cancel=self.window._reset_connect
        )
        self.addCleanup(progress.destroy)
        progress.response(self.Gtk.ResponseType.CANCEL)

        self.assertTrue(progress.cancelled)
        self.assertTrue(self.window.connect_btn.get_sensitive())
        self.assertFalse(self.window._connecting)

    def test_cancel_runs_its_callback_once(self):
        calls = []
        progress = mw._ProgressDialog(
            self.window, "Verifying...", on_cancel=lambda: calls.append(1)
        )
        self.addCleanup(progress.destroy)
        progress.response(self.Gtk.ResponseType.CANCEL)
        progress.response(self.Gtk.ResponseType.CANCEL)
        self.assertEqual(calls, [1])

    def test_a_late_certificate_result_is_ignored_after_cancel(self):
        """The user moved on; don't reopen dialogs on top of them."""
        st = self.window.settings
        st.full_address = "pc.example.invalid"
        with mock.patch.object(mw.certs, "fetch", side_effect=mw.certs.CertError("no")):
            with mock.patch.object(mw.threading, "Thread") as thread:
                self.window._check_certificate()
        # The dialog is up and the worker has not run yet.
        thread.assert_called_once()

        with mock.patch.object(self.window, "_on_certificate") as on_cert:
            # Cancel, then let the worker's completion callback arrive.
            for dialog in self.Gtk.Window.list_toplevels():
                if isinstance(dialog, mw._ProgressDialog):
                    dialog.response(self.Gtk.ResponseType.CANCEL)
            self.pump()
        on_cert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
