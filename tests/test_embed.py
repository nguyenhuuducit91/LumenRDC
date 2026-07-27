"""The decision logic of embedded-session mode.

Only the pure logic is tested — the on/off toggle via LUMENRDC_EMBED, forcing
the X11 backend, and the can_embed() condition. Actually embedding a session
(Gtk.Socket + XID + FreeRDP) must be tested end-to-end with X11 and an RDP
server, which is part of manual verification.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

from lumenrdc_app.ui import embed


class WantsEmbedTest(unittest.TestCase):
    def _with_env(self, value):
        env = dict(os.environ)
        if value is None:
            env.pop("MSTSC_EMBED", None)
        else:
            env["MSTSC_EMBED"] = value
        return mock.patch.dict(os.environ, env, clear=True)

    def test_unset_is_on(self):
        # Embed by default: only when embedded can we draw the connection bar ourselves.
        with self._with_env(None):
            self.assertTrue(embed.wants_embed())

    def test_truthy_values_on(self):
        for value in ("1", "true", "yes", "on"):
            with self._with_env(value):
                self.assertTrue(embed.wants_embed(), value)

    def test_falsey_values_off(self):
        for value in ("0", "false", "no", "off"):
            with self._with_env(value):
                self.assertFalse(embed.wants_embed(), value)

    def test_empty_string_falls_back_to_the_default(self):
        with self._with_env(""):
            self.assertTrue(embed.wants_embed())


class ForceX11Test(unittest.TestCase):
    def test_sets_backend_when_embedding_on_x_display(self):
        env = {"MSTSC_EMBED": "1", "DISPLAY": ":0"}
        with mock.patch.dict(os.environ, env, clear=True):
            embed.force_x11_if_requested()
            self.assertEqual(os.environ["GDK_BACKEND"], "x11")

    def test_no_op_when_embedding_is_switched_off(self):
        env = {"MSTSC_EMBED": "0", "DISPLAY": ":0"}
        with mock.patch.dict(os.environ, env, clear=True):
            embed.force_x11_if_requested()
            self.assertNotIn("GDK_BACKEND", os.environ)

    def test_overrides_a_wayland_backend_from_the_session(self):
        """A desktop session often presets GDK_BACKEND=wayland system-wide.

        Respecting it means Gtk.Socket can never be used and embedded mode
        silently doesn't turn on — exactly the bug seen on a real machine.
        """
        env = {"DISPLAY": ":0", "GDK_BACKEND": "wayland"}
        with mock.patch.dict(os.environ, env, clear=True):
            embed.force_x11_if_requested()
            self.assertEqual(os.environ["GDK_BACKEND"], "x11")

    def test_leaves_an_explicit_x11_choice_alone(self):
        for value in ("x11", "x11,wayland"):
            env = {"DISPLAY": ":0", "GDK_BACKEND": value}
            with mock.patch.dict(os.environ, env, clear=True):
                embed.force_x11_if_requested()
                self.assertEqual(os.environ["GDK_BACKEND"], value)

    def test_switching_embedding_off_leaves_the_backend_alone(self):
        env = {"MSTSC_EMBED": "0", "DISPLAY": ":0", "GDK_BACKEND": "wayland"}
        with mock.patch.dict(os.environ, env, clear=True):
            embed.force_x11_if_requested()
            self.assertEqual(os.environ["GDK_BACKEND"], "wayland")

    def test_no_op_without_display(self):
        with mock.patch.dict(os.environ, {"MSTSC_EMBED": "1"}, clear=True):
            embed.force_x11_if_requested()
            self.assertNotIn("GDK_BACKEND", os.environ)


class CanEmbedTest(unittest.TestCase):
    def test_needs_all_three_conditions(self):
        with mock.patch.object(embed, "wants_embed", return_value=True), \
             mock.patch.object(embed, "backend_is_x11", return_value=True), \
             mock.patch.object(embed, "socket_available", return_value=True):
            self.assertTrue(embed.can_embed())

        # Missing any condition -> fall back to a separate window.
        for wants, x11, sock in [
            (False, True, True),
            (True, False, True),
            (True, True, False),
        ]:
            with mock.patch.object(embed, "wants_embed", return_value=wants), \
                 mock.patch.object(embed, "backend_is_x11", return_value=x11), \
                 mock.patch.object(embed, "socket_available", return_value=sock):
                self.assertFalse(embed.can_embed())


class ShouldEmbedTest(unittest.TestCase):
    """Embedding and "Use all my monitors" are mutually exclusive — function wins."""

    class _Settings:
        def __init__(self, use_multimon):
            self.use_multimon = use_multimon

    def test_multimon_wins_over_embedding(self):
        with mock.patch.object(embed, "can_embed", return_value=True):
            self.assertFalse(embed.should_embed(self._Settings(True)))
            self.assertTrue(embed.should_embed(self._Settings(False)))

    def test_still_needs_the_technical_conditions(self):
        with mock.patch.object(embed, "can_embed", return_value=False):
            self.assertFalse(embed.should_embed(self._Settings(False)))


def _gtk_or_skip():
    """Return Gtk if a display can be opened, otherwise tell unittest to skip."""
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except (ImportError, ValueError) as exc:  # pragma: no cover - machine lacks GTK
        raise unittest.SkipTest(f"no GTK: {exc}") from None
    if not Gtk.init_check()[0]:
        raise unittest.SkipTest("can't open a display (running headless)")
    return Gtk


class ConnectionBarLayoutTest(unittest.TestCase):
    """Connection bar layout. Needs a real display, so it self-skips when headless."""

    def setUp(self):
        self.Gtk = _gtk_or_skip()

    def test_title_is_centred_between_two_equal_sides(self):
        """Only with equal-width sides does the text sit centered on the bar."""
        bar = embed.ConnectionBar("pc.fabrikam.com - Remote Desktop Connection")
        window = self.Gtk.OffscreenWindow()
        window.add(bar)
        window.show_all()
        while self.Gtk.events_pending():
            self.Gtk.main_iteration()

        self.assertEqual(bar.title_label.get_xalign(), 0.5)
        left, title, right = bar.get_children()
        self.assertEqual(
            left.get_allocated_width(),
            right.get_allocated_width(),
            "if the sides differ the text is pushed off-center",
        )
        centre = title.get_allocation().x + title.get_allocated_width() / 2
        self.assertAlmostEqual(centre, bar.get_allocated_width() / 2, delta=1)
        window.destroy()


class FullscreenButtonTest(unittest.TestCase):
    """The middle button must survive periodic state updates.

    Non-embedded mode polls FreeRDP's window state every half second and calls
    set_fullscreen_state(). An early version detached the button's child and
    attached a new one on each call — clicking right then made GTK lose the
    click, so the button "didn't respond".
    """

    def setUp(self):
        self.Gtk = _gtk_or_skip()
        self.clicks = []
        self.bar = embed.ConnectionBar(
            "pc - Remote Desktop Connection",
            on_toggle_fullscreen=lambda: self.clicks.append(1),
        )
        window = self.Gtk.OffscreenWindow()
        window.add(self.bar)
        window.show_all()
        self.addCleanup(window.destroy)
        while self.Gtk.events_pending():
            self.Gtk.main_iteration()

    def test_updating_the_state_never_replaces_the_child_widget(self):
        icon = self.bar.fullscreen_btn.get_child()
        for state in (True, False, True, True, False):
            self.bar.set_fullscreen_state(state)
            self.assertIs(
                self.bar.fullscreen_btn.get_child(),
                icon,
                "changing the icon must edit the content, not swap the child widget",
            )

    def test_clicks_still_land_while_the_state_is_polled(self):
        for i in range(10):
            self.bar.set_fullscreen_state(i % 2 == 0)
            self.bar.fullscreen_btn.clicked()
            while self.Gtk.events_pending():
                self.Gtk.main_iteration()
        self.assertEqual(len(self.clicks), 10)

    def test_repeated_same_state_is_a_no_op(self):
        self.bar.set_fullscreen_state(True)
        tooltip = self.bar.fullscreen_btn.get_tooltip_text()
        self.bar.set_fullscreen_state(True)
        self.assertEqual(self.bar.fullscreen_btn.get_tooltip_text(), tooltip)


class HiddenFullscreenButtonTest(unittest.TestCase):
    """Multimon mode: better no button than one that doesn't respond."""

    def setUp(self):
        self.Gtk = _gtk_or_skip()

    def test_button_is_absent_when_not_allowed(self):
        bar = embed.ConnectionBar("pc", allow_fullscreen=False)
        self.assertIsNone(bar.fullscreen_btn)
        # Pin + host name + the other two buttons; no full-screen button.
        right = bar.get_children()[2]
        self.assertEqual(len(right.get_children()), 2)

    def test_state_updates_are_harmless_without_the_button(self):
        bar = embed.ConnectionBar("pc", allow_fullscreen=False)
        bar.set_fullscreen_state(True)      # must not raise
        bar.set_fullscreen_state(False)

    def test_button_is_present_by_default(self):
        bar = embed.ConnectionBar("pc")
        self.assertIsNotNone(bar.fullscreen_btn)


def _descendants(widget) -> list:
    """Every widget below ``widget``, at any depth."""
    out = []
    children = getattr(widget, "get_children", None)
    if children is None:
        return out
    for child in children():
        out.append(child)
        out += _descendants(child)
    return out


class SessionWindowTest(unittest.TestCase):
    def setUp(self):
        self.Gtk = _gtk_or_skip()
        self.window = embed.SessionWindow(None, "pc - Remote Desktop Connection")
        self.addCleanup(self.window.destroy)

    def test_bar_lives_in_its_own_toplevel(self):
        """Sharing a window with Gtk.Socket means FreeRDP's window covers it."""
        bar_window = self.window.bar_window
        self.assertIsNot(bar_window, self.window)
        self.assertIsInstance(bar_window, self.Gtk.Window)
        self.assertIs(bar_window.bar, self.window.view.bar)
        self.assertIn(
            self.window.view.bar, bar_window.get_children()
        )
        # Nothing clickable shares a toplevel with the socket. The socket sits in
        # an overlay (with the "connecting" spinner, which goes away as soon as
        # FreeRDP plugs in), so check the bar is absent from the whole subtree
        # rather than just from the immediate children.
        self.assertNotIn(self.window.view.bar, _descendants(self.window.view))
        self.assertIn(self.window.view.socket, _descendants(self.window.view))

    def test_fullscreen_state_comes_from_the_window_manager(self):
        """Don't self-count with a flag: the WM's events are the single source of truth."""
        from gi.repository import Gdk

        def state_event(flags):
            # PyGObject won't let us emit EventWindowState directly; build a
            # GdkEvent of the right type and fill in its fields.
            event = Gdk.Event.new(Gdk.EventType.WINDOW_STATE)
            event.window_state.new_window_state = flags
            event.window_state.changed_mask = Gdk.WindowState.FULLSCREEN
            return event

        self.assertFalse(self.window.is_fullscreen)

        self.window.emit("window-state-event", state_event(Gdk.WindowState.FULLSCREEN))
        self.assertTrue(self.window.is_fullscreen)

        self.window.emit("window-state-event", state_event(Gdk.WindowState(0)))
        self.assertFalse(self.window.is_fullscreen)


if __name__ == "__main__":
    unittest.main()
