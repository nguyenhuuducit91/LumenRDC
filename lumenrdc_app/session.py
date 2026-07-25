"""Chạy FreeRDP cho một phiên và theo dõi tới khi nó kết thúc.

Điểm cần cẩn thận là mật khẩu: mọi tham số dòng lệnh đều đọc được qua
``/proc/<pid>/cmdline`` nên không bao giờ đặt ``/p:`` ở đó. FreeRDP 3 có
``/args-from:stdin`` để nhận toàn bộ tham số qua đường ống, FreeRDP 2 có
``/from-stdin`` để nhận riêng mật khẩu; ta dùng đúng cơ chế của từng bản.

Module này không phụ thuộc GTK. Các callback được gọi từ luồng nền, phần
UI có trách nhiệm chuyển về luồng chính (``GLib.idle_add``).
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import threading
from collections import deque
from typing import Callable

from . import freerdp
from .settings import Settings

# Số dòng stderr giữ lại để ghép vào thông báo lỗi khi phiên hỏng.
STDERR_TAIL_LINES = 60

_version_cache: dict[str, tuple[int, ...]] = {}


def probe_version(binary: str) -> tuple[int, ...]:
    """Số phiên bản FreeRDP, ví dụ (3, 5, 1). Trả về () nếu không đọc được."""
    if binary in _version_cache:
        return _version_cache[binary]
    version: tuple[int, ...] = ()
    try:
        proc = subprocess.run(
            [binary, "--version"], capture_output=True, text=True, timeout=10
        )
        match = re.search(r"(\d+)\.(\d+)\.(\d+)", proc.stdout + proc.stderr)
        if match:
            version = tuple(int(g) for g in match.groups())
    except (OSError, subprocess.SubprocessError):
        pass
    _version_cache[binary] = version
    return version


class Session:
    """Một phiên FreeRDP đang chạy (hoặc sắp chạy).

    ``on_exit(code, message)`` được gọi đúng một lần khi tiến trình kết thúc;
    ``message`` là None nếu phiên đóng bình thường.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        password: str | None = None,
        cert_fingerprint: str | None = None,
        parent_window: int | None = None,
        floatbar: bool = True,
        window_title: str | None = None,
        on_exit: Callable[[int, str | None], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ):
        self.settings = settings
        self.password = password
        self.cert_fingerprint = cert_fingerprint
        self.parent_window = parent_window
        # False khi thanh kết nối do ứng dụng tự vẽ — hai thanh chồng nhau là sai.
        self.floatbar = floatbar
        self.window_title = window_title
        self.on_exit = on_exit
        # Gọi khi FreeRDP báo đang tự kết nối lại. UI tự lo đưa về main thread.
        self.on_status = on_status

        self.binary: str | None = None
        self.client_kind: str | None = None
        self.process: subprocess.Popen | None = None
        self.exit_code: int | None = None
        self._stderr: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        self._lock = threading.Lock()
        self._stopping = False

    # ------------------------------------------------------------------ chạy

    @property
    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    @property
    def stderr_tail(self) -> str:
        with self._lock:
            return "\n".join(self._stderr)

    def command_preview(self) -> list[str]:
        """Dòng lệnh để hiển thị/gỡ lỗi — luôn giấu mật khẩu."""
        binary, _kind = freerdp.find_binary()
        args = self._build_args(include_password=False)
        return [binary, *args]

    def start(self) -> None:
        """Khởi chạy FreeRDP. Ném FreeRdpNotFound hoặc OSError nếu thất bại."""
        if self.is_running:
            return
        self.binary, self.client_kind = freerdp.find_binary()
        version = probe_version(self.binary)
        major = version[0] if version else 3

        args = self._build_args(include_password=major >= 3)
        argv = [self.binary]
        stdin_payload: str | None = None

        if self.password and major >= 3:
            # FreeRDP 3: nạp toàn bộ tham số qua stdin, mỗi dòng một tham số.
            argv.append("/args-from:stdin")
            stdin_payload = "\n".join(args) + "\n"
        else:
            argv += args
            if self.password:
                # FreeRDP 2: chỉ mật khẩu đi qua stdin.
                argv.append("/from-stdin:force")
                stdin_payload = self.password + "\n"

        env = dict(os.environ)
        # Không để FreeRDP mở hộp thoại hỏi chứng chỉ của riêng nó: ta đã hỏi
        # người dùng trước rồi và truyền vân tay xuống bằng /cert:fingerprint.
        env.setdefault("FREERDP_NO_PROMPT", "1")

        self.process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE if stdin_payload is not None else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=True,
            text=True,
            bufsize=1,
        )

        if stdin_payload is not None and self.process.stdin is not None:
            try:
                self.process.stdin.write(stdin_payload)
                self.process.stdin.flush()
            except OSError:
                pass
            finally:
                try:
                    self.process.stdin.close()
                except OSError:
                    pass

        threading.Thread(target=self._pump_stderr, daemon=True).start()
        threading.Thread(target=self._wait, daemon=True).start()

    def _build_args(self, *, include_password: bool) -> list[str]:
        return freerdp.build_args(
            self.settings,
            password=self.password if include_password else None,
            parent_window=self.parent_window,
            window_title=self.window_title,
            cert_fingerprint=self.cert_fingerprint,
            floatbar=self.floatbar,
        )

    # ----------------------------------------------------------------- dừng

    def stop(self, timeout: float = 5.0) -> None:
        """Đóng phiên: xin nghỉ tử tế, hết kiên nhẫn thì buộc dừng."""
        proc = self.process
        if proc is None or proc.poll() is not None:
            return
        self._stopping = True
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            proc.terminate()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                proc.kill()

    # --------------------------------------------------------------- luồng nền

    def _pump_stderr(self) -> None:
        stream = self.process.stderr if self.process else None
        if stream is None:
            return
        try:
            for line in stream:
                line = line.rstrip("\n")
                with self._lock:
                    self._stderr.append(line)
                if self.on_status is not None:
                    status = freerdp.reconnect_status(line)
                    if status is not None:
                        self.on_status(status)
        except (OSError, ValueError):
            pass
        finally:
            try:
                stream.close()
            except OSError:
                pass

    def _wait(self) -> None:
        proc = self.process
        if proc is None:
            return
        code = proc.wait()
        self.exit_code = code
        if self._stopping:
            # Người dùng tự đóng phiên: đừng báo lỗi vì tín hiệu ta gửi.
            message = None
        else:
            message = freerdp.describe_exit(code, self.stderr_tail)
        if self.on_exit is not None:
            self.on_exit(code, message)
