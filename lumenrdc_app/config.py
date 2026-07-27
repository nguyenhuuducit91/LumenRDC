"""Application state that lives outside the .rdp file: config directory and MRU.

Windows keeps the list of connected machines in the registry
(``HKCU\\Software\\Microsoft\\Terminal Server Client\\Default``) and writes the
last configuration to ``Documents\\Default.rdp``. We do the same, only moving
the list into a text file under the XDG config directory.
"""

from __future__ import annotations

import json
import os

from . import LEGACY_NAME
from .settings import default_rdp_dir

MAX_RECENT = 10

# Config directory name. The 0.x builds used "mstsc"; renaming the project
# renames it too, with a migration step so an old user's profiles and history
# don't disappear.
CONFIG_NAME = "lumenrdc"


def config_base() -> str:
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def legacy_config_dir() -> str:
    return os.path.join(config_base(), LEGACY_NAME)


def config_dir() -> str:
    """The config directory, migrating from the old one if needed.

    Only renames when the new directory does **not** yet exist: someone who has
    already run the new build but still has the old directory around keeps both,
    so they are never mixed together.
    """
    path = os.path.join(config_base(), CONFIG_NAME)
    if not os.path.exists(path):
        old = legacy_config_dir()
        if os.path.isdir(old):
            try:
                os.rename(old, path)
            except OSError:
                # If it can't be renamed (different filesystem, no permission…)
                # just use the old directory — a plain name beats lost profiles.
                return old
    return path


def recent_path() -> str:
    return os.path.join(config_dir(), "recent")


def default_rdp_path() -> str:
    """Default.rdp — the configuration of the most recent connection."""
    return os.path.join(default_rdp_dir(), "Default.rdp")


def load_recent() -> list[str]:
    """The list of connected machines, most recent first."""
    try:
        with open(recent_path(), encoding="utf-8") as fh:
            items = [line.strip() for line in fh]
    except OSError:
        return []
    out: list[str] = []
    for item in items:
        if item and item not in out:
            out.append(item)
    return out[:MAX_RECENT]


def add_recent(host: str) -> list[str]:
    """Move ``host`` to the top of the list and write it to disk."""
    host = (host or "").strip()
    if not host:
        return load_recent()
    items = [h for h in load_recent() if h.lower() != host.lower()]
    items.insert(0, host)
    items = items[:MAX_RECENT]
    _write_recent(items)
    return items


def remove_recent(host: str) -> list[str]:
    """Remove a machine from the connected list — the equivalent of deleting an
    MRU key in the Windows registry. Returns the remaining list."""
    host = (host or "").strip()
    if not host:
        return load_recent()
    items = [h for h in load_recent() if h.lower() != host.lower()]
    _write_recent(items)
    return items


def _write_recent(items: list[str]) -> None:
    """Write the whole list to disk. An empty list removes the file entirely."""
    try:
        if not items:
            os.remove(recent_path())
            return
        os.makedirs(config_dir(), exist_ok=True)
        tmp = recent_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write("\n".join(items) + "\n")
        os.replace(tmp, recent_path())
    except OSError:
        pass


def clear_recent() -> None:
    try:
        os.remove(recent_path())
    except OSError:
        pass


# --------------------------------------------------------------------------
# Miscellaneous state (state.json): update-check settings, last-checked time.
# A small JSON file; if corrupt it's treated as empty — nothing here is worth
# crashing the app over if a read fails.
# --------------------------------------------------------------------------


def state_path() -> str:
    return os.path.join(config_dir(), "state.json")


def load_state() -> dict:
    try:
        with open(state_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    try:
        os.makedirs(config_dir(), exist_ok=True)
        tmp = state_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2, sort_keys=True)
        os.replace(tmp, state_path())
    except OSError:
        pass


def _update_state() -> dict:
    section = load_state().get("update")
    return section if isinstance(section, dict) else {}


def _set_update_state(**changes) -> None:
    state = load_state()
    section = state.get("update")
    if not isinstance(section, dict):
        section = {}
    section.update(changes)
    state["update"] = section
    save_state(state)


def update_auto_enabled(default: bool = True) -> bool:
    """Whether to check for updates automatically at startup (default: yes)."""
    value = _update_state().get("auto")
    return bool(value) if isinstance(value, bool) else default


def set_update_auto(enabled: bool) -> None:
    _set_update_state(auto=bool(enabled))


def update_last_check(default: float = 0.0) -> float:
    value = _update_state().get("last_check")
    return float(value) if isinstance(value, (int, float)) else default


def set_update_last_check(when: float) -> None:
    _set_update_state(last_check=float(when))


def update_notified_version(default: str = "") -> str:
    """The latest version already shown to the user — so we don't nag about the
    same one repeatedly."""
    value = _update_state().get("notified")
    return value if isinstance(value, str) else default


def set_update_notified_version(version: str) -> None:
    _set_update_state(notified=str(version))
