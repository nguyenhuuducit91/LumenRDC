"""The GDK backend must be locked in *before* anyone imports GTK.

``from gi.repository import Gtk`` opens the display at import time (PyGObject's
GTK 3 override calls ``Gtk.init_check`` when the module loads), so setting
``GDK_BACKEND`` after that has no effect: GDK has already picked its backend.
This bug once made embedded mode never turn on in a Wayland session — the
connection bar silently fell back to FreeRDP's floatbar.

The test below builds a fake ``gi`` module to record the value of
``GDK_BACKEND`` at the exact moment the app first imports gi.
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
        """Run `python -m lumenrdc_app` with a fake gi; return GDK_BACKEND at import time."""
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
                        raise ImportError("fake gi — stopping here is enough")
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
            # The fake gi raises ImportError -> the app reports missing GTK and returns 1.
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
        """Importing gi here would shoot ourselves in the foot — lock it with a test.

        Inspect the syntax tree rather than grepping strings: the module's
        docstring mentions ``gi.repository`` to explain why, and a mention is fine.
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
            f"backend.py must not import gi, but has: {imported}",
        )


if __name__ == "__main__":
    unittest.main()
