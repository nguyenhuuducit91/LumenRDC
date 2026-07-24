"""Logic quyết định của chế độ nhúng phiên (Phase 4).

Chỉ kiểm phần thuần logic — bật/tắt qua MSTSC_EMBED, ép backend X11, và điều
kiện can_embed(). Việc nhúng phiên thật (Gtk.Socket + XID + FreeRDP) phải thử
end-to-end với X11 và một máy chủ RDP, thuộc phần verification thủ công.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

from mstsc_app.ui import embed


class WantsEmbedTest(unittest.TestCase):
    def _with_env(self, value):
        env = dict(os.environ)
        if value is None:
            env.pop("MSTSC_EMBED", None)
        else:
            env["MSTSC_EMBED"] = value
        return mock.patch.dict(os.environ, env, clear=True)

    def test_unset_is_off(self):
        with self._with_env(None):
            self.assertFalse(embed.wants_embed())

    def test_truthy_values_on(self):
        for value in ("1", "true", "yes", "on"):
            with self._with_env(value):
                self.assertTrue(embed.wants_embed(), value)

    def test_falsey_values_off(self):
        for value in ("", "0", "false", "no"):
            with self._with_env(value):
                self.assertFalse(embed.wants_embed(), value)


class ForceX11Test(unittest.TestCase):
    def test_sets_backend_when_embedding_on_x_display(self):
        env = {"MSTSC_EMBED": "1", "DISPLAY": ":0"}
        with mock.patch.dict(os.environ, env, clear=True):
            embed.force_x11_if_requested()
            self.assertEqual(os.environ["GDK_BACKEND"], "x11")

    def test_no_op_without_embed(self):
        with mock.patch.dict(os.environ, {"DISPLAY": ":0"}, clear=True):
            embed.force_x11_if_requested()
            self.assertNotIn("GDK_BACKEND", os.environ)

    def test_respects_existing_backend(self):
        env = {"MSTSC_EMBED": "1", "DISPLAY": ":0", "GDK_BACKEND": "wayland"}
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


if __name__ == "__main__":
    unittest.main()
