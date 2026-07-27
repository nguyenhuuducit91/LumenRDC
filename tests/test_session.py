"""Verification 4: the password never appears in the process list.

Every command-line argument is readable via ``ps aux`` or ``/proc/<pid>/cmdline``,
including by another user on a multi-user machine. The test uses a fake FreeRDP
binary to check both branches (FreeRDP 3 and FreeRDP 2) without a real RDP server.
"""

from __future__ import annotations

import os
import tempfile
import time
import unittest

from lumenrdc_app import session as session_mod
from lumenrdc_app.session import Session
from lumenrdc_app.settings import Settings

PASSWORD = "do-not-leak-this-42"

# Fake binary: answer --version with the version passed in, record the argv and
# stdin it receives, then sit idle waiting to be stopped.
FAKE = """\
#!/bin/sh
if [ "$1" = "--version" ]; then
    echo "This is FreeRDP version {version} (fake)"
    exit 0
fi
: > "$MSTSC_TEST_OUT/argv"
for a in "$@"; do printf '%s\\n' "$a" >> "$MSTSC_TEST_OUT/argv"; done
cat > "$MSTSC_TEST_OUT/stdin"
printf 'done\\n' > "$MSTSC_TEST_OUT/ready"
sleep 30
"""


class PasswordSecrecyTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.session: Session | None = None
        self.addCleanup(lambda: self.session and self.session.stop(timeout=2))
        self._env_backup = dict(os.environ)
        self.addCleanup(self._restore_env)
        session_mod._version_cache.clear()

    def _restore_env(self):
        os.environ.clear()
        os.environ.update(self._env_backup)

    def _run_with_fake(self, version: str) -> Session:
        binary = os.path.join(self.tmp.name, "fake-freerdp")
        with open(binary, "w") as fh:
            fh.write(FAKE.format(version=version))
        os.chmod(binary, 0o755)
        os.environ["MSTSC_FREERDP"] = binary
        os.environ["MSTSC_TEST_OUT"] = self.tmp.name

        st = Settings.new_default()
        st.full_address = "pc.fabrikam.com"
        st.username = "jdoe"

        self.session = Session(st, password=PASSWORD)
        self.session.start()

        ready = os.path.join(self.tmp.name, "ready")
        deadline = time.monotonic() + 10
        while not os.path.exists(ready) and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(os.path.exists(ready), "the fake binary didn't run to completion")
        return self.session

    def _read(self, name: str) -> str:
        with open(os.path.join(self.tmp.name, name), encoding="utf-8") as fh:
            return fh.read()

    def _proc_cmdline(self, pid: int) -> str:
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            return fh.read().decode("utf-8", "replace").replace("\0", " ")

    def test_freerdp3_sends_every_argument_through_stdin(self):
        sess = self._run_with_fake("3.30.0")
        argv = self._read("argv")
        stdin = self._read("stdin")

        self.assertNotIn(PASSWORD, argv)
        self.assertIn("/args-from:stdin", argv.split("\n"))
        # Both the ordinary arguments and the password go through the pipe.
        self.assertIn(f"/p:{PASSWORD}", stdin.split("\n"))
        self.assertIn("/v:pc.fabrikam.com", stdin.split("\n"))

        cmdline = self._proc_cmdline(sess.process.pid)
        self.assertNotIn(PASSWORD, cmdline)

    def test_freerdp2_sends_only_the_password_through_stdin(self):
        sess = self._run_with_fake("2.11.7")
        argv = self._read("argv")
        stdin = self._read("stdin")

        self.assertNotIn(PASSWORD, argv)
        self.assertIn("/from-stdin:force", argv.split("\n"))
        self.assertIn("/v:pc.fabrikam.com", argv.split("\n"))
        self.assertEqual(stdin.strip(), PASSWORD)

        cmdline = self._proc_cmdline(sess.process.pid)
        self.assertNotIn(PASSWORD, cmdline)

    def test_command_preview_hides_the_password(self):
        binary = os.path.join(self.tmp.name, "fake-freerdp")
        with open(binary, "w") as fh:
            fh.write(FAKE.format(version="3.30.0"))
        os.chmod(binary, 0o755)
        os.environ["MSTSC_FREERDP"] = binary

        st = Settings.new_default()
        st.full_address = "pc.fabrikam.com"
        preview = Session(st, password=PASSWORD).command_preview()
        self.assertNotIn(PASSWORD, " ".join(preview))


class ExitCodeTest(unittest.TestCase):
    """Which exit codes are a normal end, and which need reporting to the user."""

    def test_normal_exits_are_silent(self):
        from lumenrdc_app import freerdp

        for code in (0, 2, 11, 12):
            self.assertIsNone(freerdp.describe_exit(code), code)

    def test_known_failures_have_a_message(self):
        from lumenrdc_app import freerdp

        # 134 = wrong account; wording tracks mstsc ("credentials did not work").
        self.assertIn("credentials did not work", freerdp.describe_exit(134))
        # 140 = computer not found.
        self.assertIn("can't find the computer", freerdp.describe_exit(140))
        # 141/147 = mstsc's classic block of three reasons.
        self.assertIn("one of these reasons", freerdp.describe_exit(141))
        self.assertEqual(freerdp.describe_exit(141), freerdp.describe_exit(147))

    def test_unknown_code_still_reports_something(self):
        from lumenrdc_app import freerdp

        message = freerdp.describe_exit(99, "err line 1\nerr line 2")
        self.assertIn("99", message)
        self.assertIn("err line 2", message)

    def test_signal_is_reported_as_such(self):
        from lumenrdc_app import freerdp

        self.assertIn("signal 9", freerdp.describe_exit(-9))


class ReconnectStatusTest(unittest.TestCase):
    def test_attempt_with_count(self):
        from lumenrdc_app import freerdp

        msg = freerdp.reconnect_status(
            "[INFO][com.freerdp.core] reconnect attempt 3 of 20"
        )
        self.assertIn("Attempt 3 of 20", msg)

    def test_slash_form(self):
        from lumenrdc_app import freerdp

        self.assertIn("Attempt 1 of 20", freerdp.reconnect_status("reconnect 1/20"))

    def test_generic_reconnect_line(self):
        from lumenrdc_app import freerdp

        self.assertIsNotNone(freerdp.reconnect_status("Network disconnect, reconnecting"))

    def test_ordinary_line_is_ignored(self):
        from lumenrdc_app import freerdp

        # "connection" must not be treated as a reconnect.
        self.assertIsNone(freerdp.reconnect_status("establishing connection to host"))


if __name__ == "__main__":
    unittest.main()
