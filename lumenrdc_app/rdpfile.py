"""Read/write .rdp files in Microsoft Remote Desktop Connection's exact format.

Format: each line is ``key:type:value`` with type in {s, i, b}.

  s  string
  i  integer
  b  binary data, hex or base64 (we keep it verbatim, without interpreting it)

mstsc.exe writes files as UTF-16 little-endian with a BOM and CRLF line endings.
We write them identically so the file opens on Windows; when reading we also
accept UTF-8 (many other tools produce UTF-8 files).

Round-trip principle: every unrecognized key is preserved in its original
order, so reopening on Windows loses no data.
"""

from __future__ import annotations

import codecs
from collections import OrderedDict

# The key order mstsc.exe writes when you press "Save As...". Keeping this order
# makes the diff between a file we write and one Windows writes clean.
MSTSC_KEY_ORDER = [
    "screen mode id",
    "use multimon",
    "desktopwidth",
    "desktopheight",
    "session bpp",
    "winposstr",
    "compression",
    "keyboardhook",
    "audiocapturemode",
    "videoplaybackmode",
    "connection type",
    "networkautodetect",
    "bandwidthautodetect",
    "displayconnectionbar",
    "enableworkspacereconnect",
    "disable wallpaper",
    "allow font smoothing",
    "allow desktop composition",
    "disable full window drag",
    "disable menu anims",
    "disable themes",
    "disable cursor setting",
    "bitmapcachepersistenable",
    "full address",
    "audiomode",
    "redirectprinters",
    "redirectlocation",
    "redirectcomports",
    "redirectsmartcards",
    "redirectwebauthn",
    "redirectclipboard",
    "redirectposdevices",
    "drivestoredirect",
    "autoreconnection enabled",
    "authentication level",
    "prompt for credentials",
    "negotiate security layer",
    "remoteapplicationmode",
    "alternate shell",
    "shell working directory",
    "gatewayhostname",
    "gatewayusagemethod",
    "gatewaycredentialssource",
    "gatewayprofileusagemethod",
    "promptcredentialonce",
    "gatewaybrokeringtype",
    "use redirection server name",
    "rdgiskdcproxy",
    "kdcproxyname",
    "username",
    "domain",
    "administrative session",
    "smart sizing",
    "dynamic resolution",
    "desktopscalefactor",
    "devicescalefactor",
    "enablecredsspsupport",
    "enablerdsaadauth",
    "selectedmonitors",
    "maximizetocurrentdisplays",
    "singlemoninwindowedmode",
    "audioqualitymode",
    "camerastoredirect",
    "remoteapplicationname",
    "remoteapplicationprogram",
    "remoteapplicationcmdline",
    "remoteapplicationicon",
    "remoteapplicationexpandcmdline",
    "remoteapplicationexpandworkingdir",
    "disableconnectionsharing",
    "disableremoteappcapscheck",
    "loadbalanceinfo",
    "pinconnectionbar",
    "span monitors",
    "keyboardlayout",
    "password 51",
]

_ORDER_INDEX = {k: i for i, k in enumerate(MSTSC_KEY_ORDER)}

VALID_TYPES = ("s", "i", "b")


class RdpParseError(ValueError):
    """Invalid .rdp file."""


class RdpFile:
    """The contents of a .rdp file, preserving order and every unknown key.

    Access values via ``get_int`` / ``get_str`` / ``set_int`` / ``set_str``;
    keys are always normalized to lowercase (mstsc is case-insensitive).
    """

    def __init__(self):
        # lowercase key -> (original key as in the file, type, value string)
        self._entries: "OrderedDict[str, tuple[str, str, str]]" = OrderedDict()
        self.path: str | None = None

    # ---------------------------------------------------------------- read

    @staticmethod
    def _decode(raw: bytes) -> str:
        if raw.startswith(codecs.BOM_UTF16_LE):
            return raw[len(codecs.BOM_UTF16_LE):].decode("utf-16-le", "replace")
        if raw.startswith(codecs.BOM_UTF16_BE):
            return raw[len(codecs.BOM_UTF16_BE):].decode("utf-16-be", "replace")
        if raw.startswith(codecs.BOM_UTF8):
            return raw[len(codecs.BOM_UTF8):].decode("utf-8", "replace")
        # No BOM: guess UTF-16LE if there are many interleaved NUL bytes.
        head = raw[:512]
        if head and head.count(b"\x00") > len(head) // 3:
            return raw.decode("utf-16-le", "replace")
        return raw.decode("utf-8", "replace")

    @classmethod
    def loads(cls, text: str) -> "RdpFile":
        f = cls()
        for lineno, line in enumerate(text.splitlines(), 1):
            line = line.strip("﻿ \t\r\n")
            if not line or line.startswith(";") or line.startswith("#"):
                continue
            parts = line.split(":", 2)
            if len(parts) != 3:
                # A garbage line — skip it rather than break the whole file, like mstsc.
                continue
            key, typ, value = parts
            key = key.strip()
            typ = typ.strip().lower()
            if not key or typ not in VALID_TYPES:
                continue
            f._entries[key.lower()] = (key, typ, value)
        return f

    @classmethod
    def load(cls, path: str) -> "RdpFile":
        with open(path, "rb") as fh:
            raw = fh.read()
        f = cls.loads(cls._decode(raw))
        f.path = path
        return f

    # ----------------------------------------------------------------- write

    def dumps(self) -> str:
        """Produce the file contents, in mstsc order, unknown keys pushed to the end."""
        def sort_key(item):
            lower = item[0]
            return (_ORDER_INDEX.get(lower, len(MSTSC_KEY_ORDER)), lower)

        lines = []
        for _lower, (orig_key, typ, value) in sorted(
            self._entries.items(), key=sort_key
        ):
            lines.append(f"{orig_key}:{typ}:{value}")
        return "\r\n".join(lines) + "\r\n"

    def dump(self, path: str, encoding: str = "utf-16-le") -> None:
        """Write to disk. Defaults to UTF-16LE + BOM, exactly like mstsc.exe."""
        text = self.dumps()
        if encoding == "utf-16-le":
            raw = codecs.BOM_UTF16_LE + text.encode("utf-16-le")
        elif encoding == "utf-8":
            raw = codecs.BOM_UTF8 + text.encode("utf-8")
        else:
            raw = text.encode(encoding)
        with open(path, "wb") as fh:
            fh.write(raw)
        self.path = path

    # ------------------------------------------------------------ access

    def __contains__(self, key: str) -> bool:
        return key.lower() in self._entries

    def keys(self):
        return self._entries.keys()

    def items(self):
        """Yield (original key, type, value) in the current order."""
        return list(self._entries.values())

    def raw(self, key: str, default=None) -> str | None:
        e = self._entries.get(key.lower())
        return e[2] if e else default

    def type_of(self, key: str) -> str | None:
        e = self._entries.get(key.lower())
        return e[1] if e else None

    def get_int(self, key: str, default: int = 0) -> int:
        v = self.raw(key)
        if v is None:
            return default
        try:
            return int(v.strip())
        except ValueError:
            return default

    def get_str(self, key: str, default: str = "") -> str:
        v = self.raw(key)
        return default if v is None else v

    def get_bool(self, key: str, default: bool = False) -> bool:
        v = self.raw(key)
        if v is None:
            return default
        try:
            return int(v.strip()) != 0
        except ValueError:
            return default

    def set_int(self, key: str, value: int) -> None:
        self._set(key, "i", str(int(value)))

    def set_str(self, key: str, value: str) -> None:
        self._set(key, "s", "" if value is None else str(value))

    def set_bool(self, key: str, value: bool) -> None:
        self.set_int(key, 1 if value else 0)

    def set_bin(self, key: str, value: str) -> None:
        self._set(key, "b", value)

    def _set(self, key: str, typ: str, value: str) -> None:
        lower = key.lower()
        existing = self._entries.get(lower)
        # Keep the capitalization of a key already present in the original file.
        orig = existing[0] if existing else key
        self._entries[lower] = (orig, typ, value)

    def remove(self, key: str) -> None:
        self._entries.pop(key.lower(), None)
