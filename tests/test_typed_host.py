"""Typing a machine name restores its profile, the same as picking it from the list.

Before this, only the drop-down restored anything: someone who types the name
they have used a hundred times got default settings and no saved account, with
nothing on screen to say why.
"""

from __future__ import annotations

import unittest
from unittest import mock

from lumenrdc_app import profiles
from lumenrdc_app.settings import Settings
from lumenrdc_app.ui import main_window as mw

from .gtk_support import fake_keyring, gtk_or_skip, isolated_config


class TypedHostTest(unittest.TestCase):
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

    def save_profile(self, host: str, **fields) -> Settings:
        st = Settings.new_default()
        st.full_address = host
        st.username = "alice"
        for key, value in fields.items():
            setattr(st, key, value)
        profiles.save(st)
        return st

    # ------------------------------------------------------------------ tests

    def test_typing_a_known_machine_restores_its_settings(self):
        self.save_profile("pc.fabrikam.com", desktopwidth=1280, desktopheight=1024)

        self.assertTrue(self.window.apply_typed_host("pc.fabrikam.com"))
        self.assertEqual(self.window.settings.full_address, "pc.fabrikam.com")
        self.assertEqual(self.window.settings.username, "alice")
        self.assertEqual(self.window.settings.desktopwidth, 1280)

    def test_case_and_spacing_do_not_matter(self):
        self.save_profile("pc.fabrikam.com", desktopwidth=1280)
        self.assertTrue(self.window.apply_typed_host("  PC.Fabrikam.COM  "))
        self.assertEqual(self.window.settings.desktopwidth, 1280)

    def test_an_unknown_machine_leaves_everything_alone(self):
        self.window.settings.desktopwidth = 800
        self.assertFalse(self.window.apply_typed_host("never-seen.example.invalid"))
        self.assertEqual(self.window.settings.desktopwidth, 800)

    def test_an_empty_field_does_nothing(self):
        self.assertFalse(self.window.apply_typed_host(""))
        self.assertFalse(self.window.apply_typed_host("   "))

    def test_edits_made_after_choosing_the_machine_survive(self):
        """The whole risk of this feature: it must not undo the user's own changes."""
        self.save_profile("pc.fabrikam.com", desktopwidth=1280)
        self.window.apply_typed_host("pc.fabrikam.com")

        # The user now picks a different resolution and leaves the field again.
        self.window.settings.desktopwidth = 1920
        self.assertFalse(self.window.apply_typed_host("pc.fabrikam.com"))
        self.assertEqual(self.window.settings.desktopwidth, 1920)

    def test_switching_to_another_machine_does_reload(self):
        self.save_profile("one.example.com", desktopwidth=1280)
        self.save_profile("two.example.com", desktopwidth=1600)

        self.window.apply_typed_host("one.example.com")
        self.assertEqual(self.window.settings.desktopwidth, 1280)
        self.assertTrue(self.window.apply_typed_host("two.example.com"))
        self.assertEqual(self.window.settings.desktopwidth, 1600)

    def test_public_mode_never_restores_anything(self):
        """/public is the shared-computer mode: it must leave no trail to reload."""
        self.save_profile("pc.fabrikam.com", desktopwidth=1280)
        window = mw.MainWindow(None, Settings.new_default(), public=True)
        self.addCleanup(window.destroy)
        self.assertFalse(window.apply_typed_host("pc.fabrikam.com"))

    def test_connect_picks_up_a_name_typed_and_entered(self):
        """Enter in the Computer field never fires focus-out, so Connect must check."""
        self.save_profile("pc.fabrikam.com", desktopwidth=1280)
        self.window.simple.computer.get_child().set_text("pc.fabrikam.com")

        with mock.patch.object(mw.freerdp, "is_available", return_value=False):
            with mock.patch.object(mw.dialogs, "show_error"):
                self.window.on_connect()

        self.assertEqual(self.window.settings.desktopwidth, 1280)
        self.assertEqual(self.window.settings.username, "alice")

    def test_focus_out_on_the_simple_panel_restores_the_profile(self):
        self.save_profile("pc.fabrikam.com", desktopwidth=1280)
        self.window.simple.computer.get_child().set_text("pc.fabrikam.com")
        self.window.simple._on_computer_focus_out()
        self.assertEqual(self.window.settings.desktopwidth, 1280)

    def test_focus_out_on_the_general_tab_restores_the_profile(self):
        self.save_profile("pc.fabrikam.com", desktopwidth=1280)
        general_tab = self.window.tabs[0][0]
        general_tab.computer.get_child().set_text("pc.fabrikam.com")
        general_tab._on_computer_focus_out()
        self.assertEqual(self.window.settings.desktopwidth, 1280)

    def test_the_visible_host_follows_which_panel_is_showing(self):
        """Whichever Computer field is on screen is the one Connect must read.

        Switching panels reloads both from the model (see MainWindow's docstring),
        so each value is set after the switch that makes its panel current.
        """
        self.window.simple.computer.get_child().set_text("simple.example.com")
        self.assertEqual(self.window._visible_host(), "simple.example.com")

        self.window.options_btn.set_active(True)
        self.window.tabs[0][0].computer.get_child().set_text("tab.example.com")
        self.assertEqual(self.window._visible_host(), "tab.example.com")

        self.window.options_btn.set_active(False)
        self.assertEqual(self.window._visible_host(), "tab.example.com")


class OptionsToggleTest(unittest.TestCase):
    """Collapsing the options panel must keep what was typed in the tabs.

    The two panels have separate widgets and the model is the single source of
    truth, so each switch stores one side and reloads the other. Storing the wrong
    side loses the user's work silently — there is no undo and no warning.
    """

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

    def test_hiding_the_options_keeps_what_the_tabs_hold(self):
        self.window.simple.computer.get_child().set_text("old.example.com")
        self.window.options_btn.set_active(True)

        general_tab = self.window.tabs[0][0]
        general_tab.computer.get_child().set_text("new.example.com")
        general_tab.username.set_text("bob")

        self.window.options_btn.set_active(False)

        self.assertEqual(self.window.settings.full_address, "new.example.com")
        self.assertEqual(self.window.settings.username, "bob")
        self.assertEqual(
            self.window.simple.computer.get_child().get_text(), "new.example.com"
        )

    def test_showing_the_options_keeps_what_the_simple_panel_holds(self):
        self.window.simple.computer.get_child().set_text("typed.example.com")
        self.window.simple.username.set_text("carol")

        self.window.options_btn.set_active(True)

        general_tab = self.window.tabs[0][0]
        self.assertEqual(
            general_tab.computer.get_child().get_text(), "typed.example.com"
        )
        self.assertEqual(general_tab.username.get_text(), "carol")

    def test_a_round_trip_through_both_panels_changes_nothing(self):
        self.window.simple.computer.get_child().set_text("pc.example.com")
        self.window.simple.username.set_text("dave")

        for _ in range(3):
            self.window.options_btn.set_active(True)
            self.window.options_btn.set_active(False)

        self.assertEqual(self.window.settings.full_address, "pc.example.com")
        self.assertEqual(self.window.settings.username, "dave")


if __name__ == "__main__":
    unittest.main()
