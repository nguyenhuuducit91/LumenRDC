"""Budgets for the expensive things the interface does on the main loop.

These count calls rather than measure time, because time on a fast idle machine
says nothing about the case that hurts: a locked keyring, a spinning disk, a
``secret-tool`` fallback with a ten-second timeout. What matters is how *many*
of those the interface asks for on a path the user is waiting on.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

from lumenrdc_app import creds, freerdp, profiles
from lumenrdc_app.settings import Settings
from lumenrdc_app.ui import main_window as mw
from lumenrdc_app.ui import remote_window

from .gtk_support import fake_keyring, gtk_or_skip, isolated_config


class ProfileScanCacheTest(unittest.TestCase):
    """hosts() reads and parses every profile; the drop-down refills constantly."""

    def setUp(self):
        config = isolated_config()
        config.__enter__()
        self.addCleanup(config.__exit__, None, None, None)
        for i in range(5):
            st = Settings.new_default()
            st.full_address = f"host-{i}.example.com"
            profiles.save(st)

    def test_repeated_calls_hit_the_disk_once(self):
        with mock.patch.object(
            profiles, "_scan_hosts", wraps=profiles._scan_hosts
        ) as scan:
            first = profiles.hosts()
            for _ in range(10):
                profiles.hosts()
        self.assertEqual(scan.call_count, 1)
        self.assertEqual(len(first), 5)

    def test_saving_a_profile_is_noticed(self):
        """Rewriting a file leaves the directory's mtime alone, so save() must say so."""
        before = profiles.hosts()
        st = Settings.new_default()
        st.full_address = "brand-new.example.com"
        profiles.save(st)
        after = profiles.hosts()
        self.assertNotIn("brand-new.example.com", before)
        self.assertIn("brand-new.example.com", after)

    def test_deleting_a_profile_is_noticed(self):
        profiles.hosts()
        profiles.delete("host-0.example.com")
        self.assertNotIn("host-0.example.com", profiles.hosts())

    def test_the_caller_cannot_corrupt_the_cache(self):
        """hosts() hands out a copy; mutating it must not poison the next call."""
        first = profiles.hosts()
        first.append("injected.example.com")
        self.assertNotIn("injected.example.com", profiles.hosts())

    def test_a_different_config_directory_is_not_served_stale(self):
        """Two empty directories have no mtime at all and must not share an answer."""
        original = profiles.hosts()
        self.assertTrue(original)
        with isolated_config():
            self.assertEqual(profiles.hosts(), [])


class KeyringCallBudgetTest(unittest.TestCase):
    """Each keyring lookup is a blocking round trip, and a locked keyring prompts."""

    def setUp(self):
        config = isolated_config()
        config.__enter__()
        self.addCleanup(config.__exit__, None, None, None)
        creds.invalidate()
        self.addCleanup(creds.invalidate)
        self.st = Settings.new_default()
        self.st.full_address = "pc.example.com"
        self.st.username = "alice"

    def test_repeated_has_saved_asks_the_keyring_once(self):
        with mock.patch.object(creds, "_lookup", return_value="secret") as lookup:
            for _ in range(5):
                self.assertTrue(creds.has_saved(self.st))
        lookup.assert_called_once()

    def test_a_negative_answer_is_cached_too(self):
        with mock.patch.object(creds, "_lookup", return_value=None) as lookup:
            for _ in range(5):
                self.assertFalse(creds.has_saved(self.st))
        lookup.assert_called_once()

    def test_load_primes_the_answer_for_free(self):
        with mock.patch.object(creds, "_lookup", return_value="secret") as lookup:
            creds.load(self.st)
            creds.has_saved(self.st)
            creds.has_saved(self.st)
        lookup.assert_called_once()

    def test_deleting_a_password_is_never_reported_as_still_there(self):
        with mock.patch.object(creds, "_lookup", return_value="secret"):
            self.assertTrue(creds.has_saved(self.st))
        with mock.patch.object(creds, "_clear", return_value=True):
            self.assertTrue(creds.delete(self.st))
        # Known to be gone, so this needs no keyring round trip at all.
        with mock.patch.object(creds, "_lookup") as lookup:
            self.assertFalse(creds.has_saved(self.st))
        lookup.assert_not_called()

    def test_a_failed_delete_leaves_the_answer_unknown_not_no(self):
        """Recording "no" would hide the Forget button and strand the password."""
        with mock.patch.object(creds, "_lookup", return_value="secret"):
            self.assertTrue(creds.has_saved(self.st))
        with mock.patch.object(creds, "_clear", return_value=False):
            self.assertFalse(creds.delete(self.st))
        # The truth is unknown now, so the next ask must go and find out.
        with mock.patch.object(creds, "_lookup", return_value="secret") as lookup:
            self.assertTrue(creds.has_saved(self.st))
        lookup.assert_called_once()

    def test_saving_a_password_is_visible_at_once(self):
        with mock.patch.object(creds, "_lookup", return_value=None):
            self.assertFalse(creds.has_saved(self.st))
        with mock.patch.object(creds, "_store", return_value=True):
            creds.save(self.st, "secret")
        with mock.patch.object(creds, "_lookup") as lookup:
            self.assertTrue(creds.has_saved(self.st))
        lookup.assert_not_called()

    def test_different_accounts_on_one_host_are_kept_apart(self):
        other = Settings.new_default()
        other.full_address = "pc.example.com"
        other.username = "bob"
        with mock.patch.object(creds, "_lookup", return_value="secret"):
            self.assertTrue(creds.has_saved(self.st))
        with mock.patch.object(creds, "_lookup", return_value=None) as lookup:
            self.assertFalse(creds.has_saved(other))
        lookup.assert_called_once()


class SettingsReloadBudgetTest(unittest.TestCase):
    """One settings reload = one keyring lookup and one profile scan, not several.

    The real ``creds`` is used here with only its backend call stubbed out, since
    the thing being measured *is* its cache: the interface has several honest
    reasons to ask "is there a password" during one reload (the hint line, the
    check box, the Forget button) and only the cache stops each one becoming a
    blocking round trip.
    """

    def setUp(self):
        gtk_or_skip()
        config = isolated_config()
        config.__enter__()
        self.addCleanup(config.__exit__, None, None, None)
        creds.invalidate()
        self.addCleanup(creds.invalidate)

        self.lookup = mock.patch.object(creds, "_lookup", return_value=None)
        self.lookup.start()
        self.addCleanup(self.lookup.stop)

        self.window = mw.MainWindow(None, Settings.new_default())
        self.addCleanup(self.window.destroy)

    def test_a_reload_asks_the_keyring_at_most_once(self):
        st = Settings.new_default()
        st.full_address = "pc.example.com"
        st.username = "alice"

        self.window.options_btn.set_active(True)   # every tab is now live
        creds.invalidate()
        with mock.patch.object(creds, "_lookup", return_value=None) as lookup:
            self.window.load_settings(st)

        self.assertLessEqual(
            lookup.call_count,
            1,
            f"a single reload made {lookup.call_count} keyring lookups",
        )

    def test_a_reload_scans_the_profile_directory_at_most_once(self):
        st = Settings.new_default()
        st.full_address = "pc.example.com"

        self.window.options_btn.set_active(True)
        with mock.patch.object(
            profiles, "_scan_hosts", wraps=profiles._scan_hosts
        ) as scan:
            self.window.load_settings(st)

        self.assertLessEqual(
            scan.call_count,
            1,
            f"a single reload scanned the profile directory {scan.call_count} times",
        )


class RemoteWindowPollBudgetTest(unittest.TestCase):
    """This runs on a timer for the whole session, so each process counts."""

    def test_a_snapshot_costs_one_xprop_process(self):
        window = remote_window.RemoteWindow.__new__(remote_window.RemoteWindow)
        window.xid = 0x1600003

        with mock.patch.object(
            remote_window, "_xprop_query", return_value=(True, "")
        ) as query:
            window.snapshot()
        query.assert_called_once()

    def test_a_closed_window_is_reported_dead_without_a_second_query(self):
        """xprop fails with BadWindow once the window is gone — that is the signal."""
        window = remote_window.RemoteWindow.__new__(remote_window.RemoteWindow)
        window.xid = 0x1600003

        with mock.patch.object(
            remote_window, "_xprop_query", return_value=(False, "")
        ) as query:
            self.assertEqual(window.snapshot(), (False, False, False))
        query.assert_called_once()

    def test_a_live_window_with_no_state_is_not_mistaken_for_a_dead_one(self):
        window = remote_window.RemoteWindow.__new__(remote_window.RemoteWindow)
        window.xid = 0x1600003

        with mock.patch.object(
            remote_window, "_xprop_query", return_value=(True, "_NET_WM_STATE:  not found.")
        ):
            self.assertEqual(window.snapshot(), (True, False, False))

    def test_the_state_flags_are_still_read(self):
        window = remote_window.RemoteWindow.__new__(remote_window.RemoteWindow)
        window.xid = 0x1600003
        state = "_NET_WM_STATE(ATOM) = _NET_WM_STATE_HIDDEN, _NET_WM_STATE_FULLSCREEN"

        with mock.patch.object(
            remote_window, "_xprop_query", return_value=(True, state)
        ):
            self.assertEqual(window.snapshot(), (True, True, True))

    def test_the_poll_interval_is_not_every_second(self):
        self.assertGreaterEqual(mw.REMOTE_POLL_SECONDS, 2)


class FreeRdpProbeTest(unittest.TestCase):
    """The version and help probes are subprocesses with ten-second timeouts."""

    def test_warm_cache_runs_both_probes(self):
        from lumenrdc_app import session

        with mock.patch.object(
            freerdp, "find_binary", return_value=("/usr/bin/xfreerdp3", "x11")
        ):
            with mock.patch.object(freerdp, "_help_text") as help_text:
                with mock.patch.object(session, "probe_version") as probe:
                    freerdp.warm_cache()
        help_text.assert_called_once_with("/usr/bin/xfreerdp3")
        probe.assert_called_once_with("/usr/bin/xfreerdp3")

    def test_warm_cache_is_silent_when_freerdp_is_missing(self):
        with mock.patch.object(
            freerdp, "find_binary", side_effect=freerdp.FreeRdpNotFound
        ):
            freerdp.warm_cache()      # must not raise

    def test_startup_warms_the_cache_off_the_main_loop(self):
        """On the main loop these probes stall the interface for up to ten seconds."""
        from lumenrdc_app.ui import app as app_module

        with mock.patch("threading.Thread") as thread:
            app_module._warm_freerdp_cache()

        thread.assert_called_once()
        self.assertIs(thread.call_args.kwargs["target"], freerdp.warm_cache)
        self.assertTrue(thread.call_args.kwargs["daemon"])


if __name__ == "__main__":
    unittest.main()
