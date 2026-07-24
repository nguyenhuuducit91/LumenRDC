"""Logic quyết định của chế độ nhúng phiên (Phase 4).

Chỉ kiểm phần thuần logic — bật/tắt qua MSTSC_EMBED, ép backend X11, và điều
kiện can_embed(). Việc nhúng phiên thật (Gtk.Socket + XID + FreeRDP) phải thử
end-to-end với X11 và một máy chủ RDP, thuộc phần verification thủ công.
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
        # Mặc định nhúng: chỉ khi nhúng ta mới tự vẽ được thanh kết nối.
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
        """Phiên desktop hay đặt sẵn GDK_BACKEND=wayland cho cả hệ thống.

        Tôn trọng nó thì Gtk.Socket không bao giờ dùng được và chế độ nhúng
        lặng lẽ không bật — đúng lỗi đã gặp trên máy thật.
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

        # Thiếu bất kỳ điều kiện nào -> lùi về cửa sổ rời.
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
    """Nhúng và "Use all my monitors" loại trừ nhau — tính năng thắng."""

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
    """Trả về Gtk nếu mở được màn hình, không thì bảo unittest bỏ qua."""
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except (ImportError, ValueError) as exc:  # pragma: no cover - máy thiếu GTK
        raise unittest.SkipTest(f"không có GTK: {exc}") from None
    if not Gtk.init_check()[0]:
        raise unittest.SkipTest("không mở được màn hình (chạy headless)")
    return Gtk


class ConnectionBarLayoutTest(unittest.TestCase):
    """Bố cục thanh kết nối. Cần màn hình thật nên tự bỏ qua khi headless."""

    def setUp(self):
        self.Gtk = _gtk_or_skip()

    def test_title_is_centred_between_two_equal_sides(self):
        """Hai bên rộng bằng nhau thì chữ mới nằm đúng tâm thanh."""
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
            "hai bên lệch nhau thì chữ bị đẩy khỏi tâm",
        )
        centre = title.get_allocation().x + title.get_allocated_width() / 2
        self.assertAlmostEqual(centre, bar.get_allocated_width() / 2, delta=1)
        window.destroy()


class FullscreenButtonTest(unittest.TestCase):
    """Nút giữa phải sống sót qua việc cập nhật trạng thái theo chu kỳ.

    Chế độ không nhúng dò trạng thái cửa sổ FreeRDP mỗi nửa giây rồi gọi
    set_fullscreen_state(). Bản đầu tháo widget con của nút ra và lắp cái mới
    mỗi lần gọi — nhấn đúng lúc đó là GTK mất luôn cú nhấn, nút "bấm không ăn".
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
                "đổi icon phải sửa nội dung, không được thay widget con",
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
    """Chế độ multimon: thà không có nút còn hơn có nút bấm không ăn."""

    def setUp(self):
        self.Gtk = _gtk_or_skip()

    def test_button_is_absent_when_not_allowed(self):
        bar = embed.ConnectionBar("pc", allow_fullscreen=False)
        self.assertIsNone(bar.fullscreen_btn)
        # Ghim + tên máy + hai nút còn lại; không có nút toàn màn hình.
        right = bar.get_children()[2]
        self.assertEqual(len(right.get_children()), 2)

    def test_state_updates_are_harmless_without_the_button(self):
        bar = embed.ConnectionBar("pc", allow_fullscreen=False)
        bar.set_fullscreen_state(True)      # không được ném lỗi
        bar.set_fullscreen_state(False)

    def test_button_is_present_by_default(self):
        bar = embed.ConnectionBar("pc")
        self.assertIsNotNone(bar.fullscreen_btn)


class SessionWindowTest(unittest.TestCase):
    def setUp(self):
        self.Gtk = _gtk_or_skip()
        self.window = embed.SessionWindow(None, "pc - Remote Desktop Connection")
        self.addCleanup(self.window.destroy)

    def test_bar_lives_in_its_own_toplevel(self):
        """Nằm chung cửa sổ với Gtk.Socket là bị cửa sổ FreeRDP phủ mất."""
        bar_window = self.window.bar_window
        self.assertIsNot(bar_window, self.window)
        self.assertIsInstance(bar_window, self.Gtk.Window)
        self.assertIs(bar_window.bar, self.window.view.bar)
        self.assertIn(
            self.window.view.bar, bar_window.get_children()
        )
        # Ô cắm là thứ duy nhất trong cửa sổ phiên.
        self.assertEqual(
            self.window.view.get_children(), [self.window.view.socket]
        )

    def test_fullscreen_state_comes_from_the_window_manager(self):
        """Không tự đếm bằng cờ: sự kiện của WM là nguồn sự thật duy nhất."""
        from gi.repository import Gdk

        def state_event(flags):
            # PyGObject không cho emit thẳng EventWindowState; dựng một GdkEvent
            # đúng kiểu rồi điền trường vào.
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
