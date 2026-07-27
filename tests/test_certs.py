"""Fetching the server certificate: every network failure must become a CertError.

The main window only catches CertError and OSError; if a socket error leaks out
raw, the user sees Python's English string instead of the app's own sentence.
"""

from __future__ import annotations

import socket
import struct
import threading
import unittest

from lumenrdc_app import certs


def _serve_once(handler) -> tuple[str, int, threading.Thread]:
    """Open a listener on a random port, serving exactly one connection."""
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    host, port = srv.getsockname()

    def run():
        try:
            conn, _addr = srv.accept()
            handler(conn)
        except OSError:
            pass
        finally:
            srv.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return host, port, thread


class FetchFailureTest(unittest.TestCase):
    def test_connection_refused_is_a_certerror(self):
        # A port just closed: almost certainly nobody's listening.
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        _host, port = srv.getsockname()
        srv.close()
        with self.assertRaises(certs.CertError):
            certs.fetch("127.0.0.1", port, timeout=3)

    def test_reset_during_negotiation_is_a_certerror(self):
        """A port-forward pointing at a powered-off machine: accept TCP then cut immediately."""

        def slam(conn):
            # SO_LINGER 0 -> close with RST rather than FIN.
            conn.setsockopt(
                socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
            )
            conn.close()

        host, port, thread = _serve_once(slam)
        self.addCleanup(thread.join, 2)
        with self.assertRaises(certs.CertError):
            certs.fetch(host, port, timeout=3)

    def test_silent_server_is_a_certerror(self):
        """An open port that says nothing: must report a timeout, not hang forever."""

        def stay_quiet(conn):
            import time

            time.sleep(2.5)
            conn.close()

        host, port, thread = _serve_once(stay_quiet)
        self.addCleanup(thread.join, 4)
        with self.assertRaises(certs.CertError):
            certs.fetch(host, port, timeout=1)

    def test_empty_host_is_rejected_before_any_socket(self):
        with self.assertRaises(certs.CertError):
            certs.fetch("")


class FingerprintTest(unittest.TestCase):
    def test_display_form_is_grouped_and_upper_case(self):
        cert = certs.ServerCert(host="pc", port=3389, fingerprint="ab" * 32)
        display = cert.fingerprint_display
        self.assertTrue(display.startswith("AB AB AB"))
        self.assertEqual(len(display.split(" ")), 32)


if __name__ == "__main__":
    unittest.main()
