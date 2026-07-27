"""Store passwords in the desktop keyring.

Windows keeps passwords in Credential Manager under ``TERMSRV/<host>``; the
Linux equivalent is libsecret (gnome-keyring, kwallet via the Secret Service).
We use that mechanism instead of rolling our own encryption, so the password is
locked to the user's login session.

The ``password 51`` key in a .rdp file is Windows' DPAPI blob: only the Windows
machine that produced it can decrypt it. We neither read nor write it, only
preserve it on round-trip (:mod:`~lumenrdc_app.rdpfile` handles that).
"""

from __future__ import annotations

import shutil
import subprocess

from . import APP_ID, LEGACY_ID
from .settings import Settings

SCHEMA_NAME = f"{APP_ID}.Credential"

# The 0.x schema. Read-only: passwords saved before the project rename must
# still be found, otherwise the user thinks they're all gone.
LEGACY_SCHEMA_NAME = f"{LEGACY_ID}.Credential"

_secret = None          # the gi.repository.Secret module, loaded lazily
_schema = None
_legacy_schema = None
_probed = False


def _load_secret():
    """Load libsecret once; return None if the machine doesn't have it."""
    global _secret, _schema, _probed
    if _probed:
        return _secret
    _probed = True
    try:
        import gi

        gi.require_version("Secret", "1")
        from gi.repository import Secret
    except (ImportError, ValueError):
        return None
    global _legacy_schema
    attributes = {
        "server": Secret.SchemaAttributeType.STRING,
        "user": Secret.SchemaAttributeType.STRING,
        "domain": Secret.SchemaAttributeType.STRING,
    }
    _schema = Secret.Schema.new(SCHEMA_NAME, Secret.SchemaFlags.NONE, attributes)
    _legacy_schema = Secret.Schema.new(
        LEGACY_SCHEMA_NAME, Secret.SchemaFlags.NONE, dict(attributes)
    )
    _secret = Secret
    return _secret


def _attrs(st: Settings) -> dict[str, str]:
    # Normalize to lowercase so "SERVER" and "server" aren't two separate entries.
    return {
        "server": st.host.lower(),
        "user": st.username.lower(),
        "domain": st.domain.lower(),
    }


def _label(st: Settings) -> str:
    who = st.display_username or "?"
    return f"Remote Desktop: {who}@{st.host}"


def is_available() -> bool:
    """Whether there is anywhere to store a password long-term."""
    return _load_secret() is not None or shutil.which("secret-tool") is not None


# --------------------------------------------------------------------------
# Main API — every function swallows keyring errors and treats them as
# "couldn't store", because a broken keyring isn't worth blocking a connection.
# --------------------------------------------------------------------------


def load(st: Settings) -> str | None:
    """The saved password for this connection, or None."""
    if not st.host or not st.username:
        return None
    Secret = _load_secret()
    if Secret is not None:
        try:
            found = Secret.password_lookup_sync(_schema, _attrs(st), None)
        except Exception:
            return None
        if found is not None:
            return found
        return _migrate_legacy(st)
    return _secret_tool_lookup(_attrs(st))


def save(st: Settings, password: str) -> bool:
    """Store the password; True on success."""
    if not st.host or not st.username or password is None:
        return False
    Secret = _load_secret()
    if Secret is not None:
        try:
            return bool(
                Secret.password_store_sync(
                    _schema,
                    _attrs(st),
                    Secret.COLLECTION_DEFAULT,
                    _label(st),
                    password,
                    None,
                )
            )
        except Exception:
            return False
    return _secret_tool_store(_attrs(st), _label(st), password)


def delete(st: Settings) -> bool:
    """Delete the saved password (mstsc's "delete credentials" button)."""
    if not st.host:
        return False
    Secret = _load_secret()
    if Secret is not None:
        try:
            return bool(Secret.password_clear_sync(_schema, _attrs(st), None))
        except Exception:
            return False
    return _secret_tool_clear(_attrs(st))


def has_saved(st: Settings) -> bool:
    return load(st) is not None


def _migrate_legacy(st: Settings) -> str | None:
    """Find a password saved by the 0.x build and, if found, copy it to the new schema.

    Copy, not move: the old entry is left in place for anyone still running the
    old build alongside, and a wrongly deleted password can't be recovered.
    """
    if _secret is None or _legacy_schema is None:
        return None
    try:
        found = _secret.password_lookup_sync(_legacy_schema, _attrs(st), None)
    except Exception:
        return None
    if found is None:
        return None
    save(st, found)
    return found


# --------------------------------------------------------------------------
# Fallback: call secret-tool when there's no Python binding for libsecret
# --------------------------------------------------------------------------


def _pairs(attrs: dict[str, str]) -> list[str]:
    out: list[str] = []
    for k, v in attrs.items():
        out += [k, v]
    return out


def _secret_tool_lookup(attrs: dict[str, str]) -> str | None:
    if not shutil.which("secret-tool"):
        return None
    try:
        proc = subprocess.run(
            ["secret-tool", "lookup", *_pairs(attrs)],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    # secret-tool prints the password exactly, with no trailing newline added.
    return proc.stdout or None


def _secret_tool_store(attrs: dict[str, str], label: str, password: str) -> bool:
    if not shutil.which("secret-tool"):
        return False
    try:
        proc = subprocess.run(
            ["secret-tool", "store", "--label", label, *_pairs(attrs)],
            input=password,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def _secret_tool_clear(attrs: dict[str, str]) -> bool:
    if not shutil.which("secret-tool"):
        return False
    try:
        proc = subprocess.run(
            ["secret-tool", "clear", *_pairs(attrs)],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0
