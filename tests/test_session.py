"""Kiểm chứng 4: mật khẩu không bao giờ xuất hiện trong danh sách tiến trình.

Mọi tham số dòng lệnh đều đọc được bằng ``ps aux`` hay ``/proc/<pid>/cmdline``,
kể cả của người dùng khác trên máy nhiều người dùng. Test dùng một binary
FreeRDP giả để kiểm được cả hai nhánh (FreeRDP 3 và FreeRDP 2) mà không cần
máy chủ RDP thật.
"""

from __future__ import annotations

import os
import tempfile
import time
import unittest

from lumenrdc_app import session as session_mod
from lumenrdc_app.session import Session
from lumenrdc_app.settings import Settings

PASSWORD = "khong-duoc-lo-ra-ngoai-42"

# Binary giả: trả lời --version theo phiên bản được truyền vào, ghi lại argv và
# stdin nhận được rồi nằm im chờ bị dừng.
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
        self.assertTrue(os.path.exists(ready), "binary giả không chạy tới nơi")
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
        # Cả tham số bình thường lẫn mật khẩu đều đi qua đường ống.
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
    """Mã thoát nào là kết thúc bình thường, mã nào cần báo cho người dùng."""

    def test_normal_exits_are_silent(self):
        from lumenrdc_app import freerdp

        for code in (0, 2, 11, 12):
            self.assertIsNone(freerdp.describe_exit(code), code)

    def test_known_failures_have_a_message(self):
        from lumenrdc_app import freerdp

        # 134 = sai tài khoản; câu chữ bám mstsc ("credentials did not work").
        self.assertIn("credentials did not work", freerdp.describe_exit(134))
        # 140 = không tìm thấy máy.
        self.assertIn("can't find the computer", freerdp.describe_exit(140))
        # 141/147 = khối ba lý do kinh điển của mstsc.
        self.assertIn("one of these reasons", freerdp.describe_exit(141))
        self.assertEqual(freerdp.describe_exit(141), freerdp.describe_exit(147))

    def test_unknown_code_still_reports_something(self):
        from lumenrdc_app import freerdp

        message = freerdp.describe_exit(99, "loi dong 1\nloi dong 2")
        self.assertIn("99", message)
        self.assertIn("loi dong 2", message)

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

        # "connection" không được coi là reconnect.
        self.assertIsNone(freerdp.reconnect_status("establishing connection to host"))


if __name__ == "__main__":
    unittest.main()
