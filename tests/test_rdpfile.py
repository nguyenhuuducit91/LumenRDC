"""Verification 1: a .rdp file round-trips through the app unchanged.

This is the most important part of two-way compatibility with Windows: open a
file mstsc created, save it, and it must still run identically on Windows.
"""

from __future__ import annotations

import codecs
import os
import tempfile
import unittest

from lumenrdc_app.rdpfile import MSTSC_KEY_ORDER, RdpFile
from lumenrdc_app.settings import Settings

# Excerpted from a file mstsc on Windows 11 exported, plus a few keys this app
# has no UI to edit (remoteapplication*, loadbalanceinfo) and one entirely
# unknown key to make sure no key is dropped.
WINDOWS_FILE = "\r\n".join([
    "screen mode id:i:2",
    "use multimon:i:0",
    "desktopwidth:i:1920",
    "desktopheight:i:1080",
    "session bpp:i:32",
    "winposstr:s:0,3,0,0,800,600",
    "compression:i:1",
    "keyboardhook:i:2",
    "audiocapturemode:i:0",
    "videoplaybackmode:i:1",
    "connection type:i:7",
    "networkautodetect:i:1",
    "bandwidthautodetect:i:1",
    "displayconnectionbar:i:1",
    "full address:s:pc.fabrikam.com",
    "username:s:CONTOSO\\jdoe",
    "drivestoredirect:s:*",
    "authentication level:i:2",
    "gatewayhostname:s:",
    "loadbalanceinfo:s:tsv://MS Terminal Services Plugin.1.Sessions",
    "remoteapplicationmode:i:0",
    "password 51:b:01000000d08c9ddf0115d1118c7a00c04fc297eb",
    "khoa-la-hoac-tu-ban-moi:s:giu-nguyen",
]) + "\r\n"


def _write(tmpdir: str, text: str, encoding: str, bom: bytes = b"") -> str:
    path = os.path.join(tmpdir, "in.rdp")
    with open(path, "wb") as fh:
        fh.write(bom + text.encode(encoding))
    return path


class DecodeTest(unittest.TestCase):
    """mstsc writes UTF-16LE+BOM, other tools write UTF-8 — read both."""

    def _roundtrip(self, encoding: str, bom: bytes = b""):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, WINDOWS_FILE, encoding, bom)
            f = RdpFile.load(path)
        self.assertEqual(f.get_str("full address"), "pc.fabrikam.com")
        self.assertEqual(f.get_int("session bpp"), 32)

    def test_utf16le_bom(self):
        self._roundtrip("utf-16-le", codecs.BOM_UTF16_LE)

    def test_utf16be_bom(self):
        self._roundtrip("utf-16-be", codecs.BOM_UTF16_BE)

    def test_utf8_bom(self):
        self._roundtrip("utf-8", codecs.BOM_UTF8)

    def test_utf8_plain(self):
        self._roundtrip("utf-8")

    def test_utf16le_no_bom(self):
        # No BOM: recognized by the density of NUL bytes.
        self._roundtrip("utf-16-le")


class WriteFormatTest(unittest.TestCase):
    def test_writes_utf16le_bom_and_crlf(self):
        f = RdpFile.loads(WINDOWS_FILE)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.rdp")
            f.dump(path)
            with open(path, "rb") as fh:
                raw = fh.read()

        self.assertTrue(raw.startswith(codecs.BOM_UTF16_LE))
        text = raw[2:].decode("utf-16-le")
        # Every line must use Windows line endings, with no line ending in just \n.
        self.assertIn("\r\n", text)
        self.assertEqual(text.count("\n"), text.count("\r\n"))

    def test_key_order_matches_mstsc(self):
        f = RdpFile.loads(WINDOWS_FILE)
        keys = [line.split(":", 1)[0] for line in f.dumps().strip().splitlines()]
        known = [k for k in keys if k in MSTSC_KEY_ORDER]
        self.assertEqual(known, sorted(known, key=MSTSC_KEY_ORDER.index))
        # Unknown keys are pushed to the end, not inserted in the middle.
        self.assertEqual(keys[-1], "khoa-la-hoac-tu-ban-moi")


class RoundTripTest(unittest.TestCase):
    def test_nothing_is_lost(self):
        """Every key, type and value is preserved after a read-write-read round."""
        with tempfile.TemporaryDirectory() as tmp:
            src = _write(tmp, WINDOWS_FILE, "utf-16-le", codecs.BOM_UTF16_LE)
            before = RdpFile.load(src)
            out = os.path.join(tmp, "out.rdp")
            before.dump(out)
            after = RdpFile.load(out)

        self.assertEqual(set(before.keys()), set(after.keys()))
        for key in before.keys():
            self.assertEqual(before.raw(key), after.raw(key), key)
            self.assertEqual(before.type_of(key), after.type_of(key), key)

    def test_dpapi_password_blob_is_untouched(self):
        """password 51 is Windows' DPAPI blob: preserved, not interpreted."""
        with tempfile.TemporaryDirectory() as tmp:
            src = _write(tmp, WINDOWS_FILE, "utf-16-le", codecs.BOM_UTF16_LE)
            st = Settings.load(src)
            st.password = "khong-duoc-ghi-vao-file"
            out = os.path.join(tmp, "out.rdp")
            st.save(out)
            after = RdpFile.load(out)
            with open(out, "rb") as fh:
                text = fh.read().decode("utf-16-le", "replace")

        self.assertEqual(after.type_of("password 51"), "b")
        self.assertEqual(
            after.raw("password 51"),
            "01000000d08c9ddf0115d1118c7a00c04fc297eb",
        )
        self.assertNotIn("khong-duoc-ghi-vao-file", text)

    def test_settings_only_adds_defaults(self):
        """Settings.load overlays defaults on the file: adding keys is fine, losing them isn't."""
        with tempfile.TemporaryDirectory() as tmp:
            src = _write(tmp, WINDOWS_FILE, "utf-16-le", codecs.BOM_UTF16_LE)
            original = RdpFile.load(src)
            st = Settings.load(src)

        self.assertTrue(set(original.keys()) <= set(st.rdp.keys()))
        for key in original.keys():
            self.assertEqual(original.raw(key), st.rdp.raw(key), key)

    def test_unknown_key_survives_an_edit(self):
        f = RdpFile.loads(WINDOWS_FILE)
        f.set_str("full address", "other.example.com")
        again = RdpFile.loads(f.dumps())
        self.assertEqual(again.get_str("khoa-la-hoac-tu-ban-moi"), "giu-nguyen")
        self.assertEqual(again.get_str("full address"), "other.example.com")


class ParseTest(unittest.TestCase):
    def test_case_insensitive_lookup_keeps_original_spelling(self):
        f = RdpFile.loads("Full Address:s:pc\r\n")
        self.assertEqual(f.get_str("full address"), "pc")
        f.set_str("FULL ADDRESS", "pc2")
        self.assertEqual(f.dumps().strip(), "Full Address:s:pc2")

    def test_garbage_lines_are_skipped(self):
        f = RdpFile.loads(
            "; ghi chu\r\n"
            "\r\n"
            "khong-co-dau-hai-cham\r\n"
            "kieu-la:z:1\r\n"
            "full address:s:pc\r\n"
        )
        self.assertEqual(list(f.keys()), ["full address"])

    def test_value_may_contain_colons(self):
        f = RdpFile.loads("full address:s:pc.example.com:3390\r\n")
        self.assertEqual(f.get_str("full address"), "pc.example.com:3390")


if __name__ == "__main__":
    unittest.main()
