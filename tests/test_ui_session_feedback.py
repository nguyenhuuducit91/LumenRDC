"""Telling the user what a *running* session is doing.

The connection dialog is hidden for the whole length of a session, so anything
reported only there is reported to nobody. These cover the two places that can
still speak: the connection bar floating over the session, and the placeholder
shown while FreeRDP is still shaking hands.
"""

from __future__ import annotations

import unittest
from unittest import mock

from lumenrdc_app.settings import Settings
from lumenrdc_app.ui import embed
from lumenrdc_app.ui import main_window as mw

from .gtk_support import fake_keyring, gtk_or_skip, isolated_config


class ConnectionBarStatusTest(unittest.TestCase):
    def setUp(self):
        gtk_or_skip()
        self.bar = embed.ConnectionBar("pc.fabrikam.com - Remote Desktop Connection")

    def test_status_replaces_the_host_name_and_restores_it(self):
        original = self.bar.title_label.get_text()

        self.bar.set_status("Attempting to reconnect to your session...")
        self.assertEqual(
            self.bar.title_label.get_text(),
            "Attempting to reconnect to your session...",
        )
        self.assertEqual(
            self.bar.status, "Attempting to reconnect to your session..."
        )

        self.bar.set_status(None)
        self.assertEqual(self.bar.title_label.get_text(), original)
        self.assertIsNone(self.bar.status)

    def test_status_is_marked_so_it_reads_differently_from_a_host_name(self):
        context = self.bar.title_label.get_style_context()
        self.assertFalse(context.has_class("lumen-connection-status"))
        self.bar.set_status("Attempting to reconnect...")
        self.assertTrue(context.has_class("lumen-connection-status"))
        self.bar.set_status(None)
        self.assertFalse(context.has_class("lumen-connection-status"))

    def test_the_full_text_is_always_in_the_tooltip(self):
        """The label ellipsizes on a narrow bar; the tooltip must not."""
        message = "Attempting to reconnect to your session... Attempt 3 of 20."
        self.bar.set_status(message)
        self.assertEqual(self.bar.title_label.get_tooltip_text(), message)

    def test_retitling_during_a_status_does_not_wipe_it(self):
        self.bar.set_status("Attempting to reconnect...")
        self.bar.set_title("other - Remote Desktop Connection")
        self.assertEqual(self.bar.title_label.get_text(), "Attempting to reconnect...")
        self.bar.set_status(None)
        self.assertEqual(
            self.bar.title_label.get_text(), "other - Remote Desktop Connection"
        )


class ConnectingPlaceholderTest(unittest.TestCase):
    def setUp(self):
        self.Gtk = gtk_or_skip()

    def test_the_view_says_which_machine_it_is_waiting_for(self):
        view = embed.SessionView("pc.fabrikam.com")
        self.assertIn("pc.fabrikam.com", view.placeholder.label.get_text())
        self.assertTrue(view.placeholder.spinner.get_property("active"))

    def test_the_socket_stays_in_the_widget_tree_under_the_overlay(self):
        """It must be a real, realizable child — its XID is what FreeRDP is given.

        An overlay, not a stack: a stack would leave the socket unrealized while
        another page is showing, and then there is no XID to hand over.
        """
        view = embed.SessionView("pc.fabrikam.com")
        overlay = view.socket.get_parent()
        self.assertIsInstance(overlay, self.Gtk.Overlay)
        self.assertIs(overlay.get_parent(), view)
        self.assertIn(view.placeholder, overlay.get_children())

    def test_the_placeholder_gets_out_of_the_way_once_freerdp_plugs_in(self):
        view = embed.SessionView("pc.fabrikam.com")
        view.placeholder.show()
        view._on_plug_added(view.socket)
        self.assertFalse(view.placeholder.get_visible())
        self.assertFalse(view.placeholder.spinner.get_property("active"))


class SessionStatusRoutingTest(unittest.TestCase):
    """An auto-reconnect must reach the bar the user is actually looking at."""

    def setUp(self):
        self.Gtk = gtk_or_skip()
        config = isolated_config()
        config.__enter__()
        self.addCleanup(config.__exit__, None, None, None)

        from lumenrdc_app.ui.tabs import general

        keyring = fake_keyring(mw, general)
        keyring.__enter__()
        self.addCleanup(keyring.__exit__, None, None, None)

        self.window = mw.MainWindow(None, Settings.new_default())
        self.addCleanup(self.window.destroy)

    def test_status_reaches_the_embedded_session_bar(self):
        session_window = embed.SessionWindow(None, "pc - Remote Desktop Connection")
        self.addCleanup(session_window.destroy)
        self.window._session_window = session_window

        self.window._on_session_status_main("Attempting to reconnect...")
        self.assertEqual(
            session_window.view.bar.status, "Attempting to reconnect..."
        )

    def test_status_reaches_the_detached_bar(self):
        bar = embed.ConnectionBar("pc - Remote Desktop Connection")
        bar_window = embed.ConnectionBarWindow(None, bar, anchor=lambda: (0, 0, 800))
        self.addCleanup(bar_window.destroy)
        self.window._bar_window = bar_window

        self.window._on_session_status_main("Attempting to reconnect...")
        self.assertEqual(bar.status, "Attempting to reconnect...")

    def test_status_still_lands_in_the_dialog_when_there_is_no_bar(self):
        self.window._on_session_status_main("Attempting to reconnect...")
        self.assertEqual(
            self.window.info_label.get_text(), "Attempting to reconnect..."
        )

    def test_clearing_puts_the_host_name_back_on_every_bar(self):
        session_window = embed.SessionWindow(None, "pc - Remote Desktop Connection")
        self.addCleanup(session_window.destroy)
        self.window._session_window = session_window

        self.window._on_session_status_main("Attempting to reconnect...")
        self.window._clear_session_status()
        self.assertIsNone(session_window.view.bar.status)

    def test_a_status_does_not_stay_on_the_bar_for_ever(self):
        """FreeRDP never says "reconnected", so silence has to be the signal.

        Without a countdown the bar keeps claiming the session is reconnecting
        long after it came back — the worst kind of wrong, because it looks
        authoritative.
        """
        session_window = embed.SessionWindow(None, "pc - Remote Desktop Connection")
        self.addCleanup(session_window.destroy)
        self.window._session_window = session_window

        self.window._on_session_status_main("Attempting to reconnect...")
        self.assertIsNotNone(self.window._status_timeout)

        self.assertFalse(self.window._on_status_linger_done())
        self.assertIsNone(session_window.view.bar.status)
        self.assertIsNone(self.window._status_timeout)

    def test_each_new_line_pushes_the_countdown_back(self):
        """A long retry sequence must not clear itself between two attempts."""
        self.window._on_session_status_main("Attempting to reconnect... Attempt 1 of 20.")
        first = self.window._status_timeout

        with mock.patch.object(mw.GLib, "source_remove") as remove:
            self.window._on_session_status_main(
                "Attempting to reconnect... Attempt 2 of 20."
            )
        # assert_any_call, not assert_called_once: the notification bar's own
        # countdown is replaced in the same breath.
        remove.assert_any_call(first)
        self.assertNotEqual(self.window._status_timeout, first)

    def test_the_countdown_does_not_remove_its_own_source_twice(self):
        self.window._on_session_status_main("Attempting to reconnect...")
        with mock.patch.object(mw.GLib, "source_remove") as remove:
            self.window._on_status_linger_done()
        remove.assert_not_called()

    def test_session_exit_stops_the_countdown(self):
        """The bars are about to be destroyed; the timer has nothing left to clear."""
        self.window._on_session_status_main("Attempting to reconnect...")
        pending = self.window._status_timeout

        with mock.patch.object(mw.GLib, "source_remove") as remove:
            with mock.patch.object(mw.dialogs, "show_error"):
                self.window._on_session_exit_main(0, None)
        remove.assert_any_call(pending)
        self.assertIsNone(self.window._status_timeout)


class DeferredHideTest(unittest.TestCase):
    """The dialog stays up until there is a session window to look at."""

    def setUp(self):
        self.Gtk = gtk_or_skip()
        config = isolated_config()
        config.__enter__()
        self.addCleanup(config.__exit__, None, None, None)

        from lumenrdc_app.ui.tabs import general

        keyring = fake_keyring(mw, general)
        keyring.__enter__()
        self.addCleanup(keyring.__exit__, None, None, None)

        self.window = mw.MainWindow(None, Settings.new_default())
        self.addCleanup(self.window.destroy)

    def test_waiting_says_which_machine_and_arms_a_fallback(self):
        st = Settings.new_default()
        st.full_address = "pc.fabrikam.com"
        self.window._await_remote_window(st)
        self.assertIn("pc.fabrikam.com", self.window.info_label.get_text())
        self.assertIsNotNone(self.window._connecting_hide)

    def test_finding_the_window_hides_the_dialog_and_drops_the_timer(self):
        st = Settings.new_default()
        st.full_address = "pc.fabrikam.com"
        self.window.session = mock.Mock()
        self.window._await_remote_window(st)

        with mock.patch.object(self.window, "hide") as hide:
            self.window._on_remote_window_found()
        hide.assert_called_once()
        self.assertIsNone(self.window._connecting_hide)

    def test_a_session_that_died_first_leaves_the_dialog_alone(self):
        """Otherwise the dialog is snatched away the moment the user gets it back."""
        st = Settings.new_default()
        st.full_address = "pc.fabrikam.com"
        self.window.session = None
        self.window._await_remote_window(st)

        with mock.patch.object(self.window, "hide") as hide:
            self.window._hide_for_session()
        hide.assert_not_called()

    def test_session_exit_cancels_the_pending_hide(self):
        st = Settings.new_default()
        st.full_address = "pc.fabrikam.com"
        self.window.session = mock.Mock()
        self.window._await_remote_window(st)
        pending = self.window._connecting_hide

        with mock.patch.object(mw.GLib, "source_remove") as remove:
            with mock.patch.object(mw.dialogs, "show_error"):
                self.window._on_session_exit_main(0, None)
        remove.assert_any_call(pending)
        self.assertIsNone(self.window._connecting_hide)

    def test_the_fallback_does_not_remove_its_own_source_twice(self):
        """Returning False already destroys it; removing it again is a GLib warning."""
        st = Settings.new_default()
        st.full_address = "pc.fabrikam.com"
        self.window.session = mock.Mock()
        self.window._await_remote_window(st)

        with mock.patch.object(mw.GLib, "source_remove") as remove:
            with mock.patch.object(self.window, "hide"):
                self.assertFalse(self.window._on_connecting_timeout())
        remove.assert_not_called()


if __name__ == "__main__":
    unittest.main()
