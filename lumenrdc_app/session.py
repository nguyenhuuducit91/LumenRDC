"""Run FreeRDP for a session and watch it until it ends.

The delicate part is the password: every command-line argument is readable via
``/proc/<pid>/cmdline``, so ``/p:`` is never put there. FreeRDP 3 has
``/args-from:stdin`` to receive all arguments through a pipe, FreeRDP 2 has
``/from-stdin`` to receive just the password; we use the right mechanism per build.

This module does not depend on GTK. Callbacks are invoked from a background
thread; the UI is responsible for hopping back to the main thread
(``GLib.idle_add``).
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

# Number of stderr lines kept to append to the error message when a session fails.
STDERR_TAIL_LINES = 60

_version_cache: dict[str, tuple[int, ...]] = {}


def probe_version(binary: str) -> tuple[int, ...]:
    """The FreeRDP version, e.g. (3, 5, 1). Returns () if it can't be read."""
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
    """A FreeRDP session that is running (or about to run).

    ``on_exit(code, message)`` is called exactly once when the process ends;
    ``message`` is None if the session closed normally.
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
        # False when the app draws the connection bar itself — two overlapping bars is wrong.
        self.floatbar = floatbar
        self.window_title = window_title
        self.on_exit = on_exit
        # Called when FreeRDP reports it's auto-reconnecting. The UI hops back to the main thread.
        self.on_status = on_status

        self.binary: str | None = None
        self.client_kind: str | None = None
        self.process: subprocess.Popen | None = None
        self.exit_code: int | None = None
        self._stderr: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        self._lock = threading.Lock()
        self._stopping = False

    # ------------------------------------------------------------------ run

    @property
    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    @property
    def stderr_tail(self) -> str:
        with self._lock:
            return "\n".join(self._stderr)

    def command_preview(self) -> list[str]:
        """The command line for display/debugging — always hides the password."""
        binary, _kind = freerdp.find_binary()
        args = self._build_args(include_password=False)
        return [binary, *args]

    def start(self) -> None:
        """Launch FreeRDP. Raises FreeRdpNotFound or OSError on failure."""
        if self.is_running:
            return
        self.binary, self.client_kind = freerdp.find_binary()
        version = probe_version(self.binary)
        major = version[0] if version else 3

        args = self._build_args(include_password=major >= 3)
        argv = [self.binary]
        stdin_payload: str | None = None

        if self.password and major >= 3:
            # FreeRDP 3: load all arguments via stdin, one argument per line.
            argv.append("/args-from:stdin")
            stdin_payload = "\n".join(args) + "\n"
        else:
            argv += args
            if self.password:
                # FreeRDP 2: only the password goes through stdin.
                argv.append("/from-stdin:force")
                stdin_payload = self.password + "\n"

        env = dict(os.environ)
        # Don't let FreeRDP open its own certificate prompt: we already asked the
        # user first and pass the fingerprint down with /cert:fingerprint.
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

    # ----------------------------------------------------------------- stop

    def stop(self, timeout: float = 5.0) -> None:
        """Close the session: ask nicely, then force it once patience runs out."""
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

    # --------------------------------------------------------------- background threads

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
            # The user closed the session: don't report an error for the signal we sent.
            message = None
        else:
            message = freerdp.describe_exit(code, self.stderr_tail)
        if self.on_exit is not None:
            self.on_exit(code, message)
