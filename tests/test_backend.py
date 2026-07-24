"""Backend GDK phải được chốt *trước* khi có ai import GTK.

``from gi.repository import Gtk`` mở display ngay lúc import (override GTK 3
của PyGObject gọi ``Gtk.init_check`` khi nạp module), nên đặt ``GDK_BACKEND``
sau đó là vô tác dụng: GDK đã chọn xong backend. Lỗi này từng làm chế độ nhúng
không bao giờ bật trên phiên Wayland — thanh kết nối lặng lẽ quay về floatbar
của FreeRDP.

Test dưới đây dựng một module ``gi`` giả để ghi lại giá trị ``GDK_BACKEND``
đúng khoảnh khắc ứng dụng import gi lần đầu.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class BackendIsChosenBeforeGtkImportTest(unittest.TestCase):
    def _run(self, env_extra: dict[str, str]) -> str:
        """Chạy `python -m lumenrdc_app` với gi giả; trả về GDK_BACKEND lúc import."""
        with tempfile.TemporaryDirectory() as tmp:
            record = os.path.join(tmp, "backend.txt")
            os.makedirs(os.path.join(tmp, "gi"))
            with open(os.path.join(tmp, "gi", "__init__.py"), "w") as fh:
                fh.write(
                    textwrap.dedent(
                        f"""
                        import os
                        with open({record!r}, "w") as fh:
                            fh.write(os.environ.get("GDK_BACKEND", ""))
                        raise ImportError("gi giả — dừng ở đây là đủ")
                        """
                    )
                )
            env = dict(os.environ)
            env["PYTHONPATH"] = os.pathsep.join([tmp, REPO])
            env["DISPLAY"] = ":0"
            env.pop("MSTSC_EMBED", None)
            env.pop("GDK_BACKEND", None)
            env.update(env_extra)
            proc = subprocess.run(
                [sys.executable, "-m", "lumenrdc_app", "/v:pc"],
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            # gi giả ném ImportError -> ứng dụng báo thiếu GTK rồi trả 1.
            self.assertEqual(proc.returncode, 1, proc.stderr)
            with open(record) as fh:
                return fh.read()

    def test_backend_is_x11_when_nothing_is_set(self):
        self.assertEqual(self._run({}), "x11")

    def test_a_wayland_session_variable_is_overridden(self):
        self.assertEqual(self._run({"GDK_BACKEND": "wayland"}), "x11")

    def test_switching_embedding_off_keeps_the_session_backend(self):
        got = self._run({"MSTSC_EMBED": "0", "GDK_BACKEND": "wayland"})
        self.assertEqual(got, "wayland")

    def test_backend_module_never_imports_gi(self):
        """Import gi ở đây là tự đá vào chân mình — chốt lại bằng test.

        Soi cây cú pháp chứ không grep chuỗi: docstring của module có nhắc tới
        ``gi.repository`` để giải thích lý do, và nhắc thì không sao.
        """
        import ast

        with open(os.path.join(REPO, "lumenrdc_app", "backend.py")) as fh:
            tree = ast.parse(fh.read())

        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported += [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)

        self.assertFalse(
            [name for name in imported if name == "gi" or name.startswith("gi.")],
            f"backend.py không được import gi, đang có: {imported}",
        )


if __name__ == "__main__":
    unittest.main()
