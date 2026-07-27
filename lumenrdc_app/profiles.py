"""Per-machine connection profiles — recall the entire setup from last time.

mstsc on Windows only remembers the list of connected machines (MRU) and writes
the most recent configuration to ``Default.rdp``; reselecting an old machine
still gives you the options from the previous connection, not that machine's own.
Here we do a bit better: one .rdp file per machine in
``~/.config/lumenrdc/profiles``, so picking a machine from the drop-down refills
the exact user name, resolution, redirected devices… from last time with that
same machine.

The password is **not** in this file. It still goes into the keyring via
:mod:`~lumenrdc_app.creds`, keyed by (host, account, domain).
"""

from __future__ import annotations

import os
import re

from .config import config_dir
from .settings import Settings

# Characters safe for a file name; everything else is replaced with "_".
_UNSAFE = re.compile(r"[^a-z0-9._-]+")

# hosts() reads and parses *every* profile on disk, and the Computer drop-down is
# refilled on each settings reload — twice, once for the simple panel and once
# for the General tab. That is linear in the number of machines on a path the
# user notices. Cache it, keyed on the directory's own mtime so a profile added
# by another instance is still picked up; save()/delete() invalidate explicitly,
# because rewriting an existing file leaves the directory's mtime untouched.
_hosts_cache: tuple[str, int, list[str]] | None = None


def _dir_mtime_ns() -> int:
    try:
        return os.stat(profiles_dir()).st_mtime_ns
    except OSError:
        return -1


def invalidate() -> None:
    """Forget the cached machine list, so the next :func:`hosts` rereads the disk."""
    global _hosts_cache
    _hosts_cache = None


def profiles_dir() -> str:
    return os.path.join(config_dir(), "profiles")


def slug(host: str) -> str:
    """A file name for a machine: lowercased, odd characters dropped, empty/unsafe names guarded."""
    name = _UNSAFE.sub("_", (host or "").strip().lower()).strip("._-")
    return name[:80] or "unnamed"


def path_for(host: str) -> str:
    return os.path.join(profiles_dir(), f"{slug(host)}.rdp")


def exists(host: str) -> bool:
    return bool(host) and os.path.isfile(path_for(host))


def save(st: Settings) -> bool:
    """Write the profile for the machine in ``st``. True if it was written.

    Called after each successful connection. Disk errors are swallowed: not
    remembering settings is inconvenient, not a reason to block the user.
    """
    host = st.host
    if not host:
        return False
    try:
        os.makedirs(profiles_dir(), exist_ok=True)
        # dump() changes rdp.path; keep it so the main window doesn't think the
        # user has a profile file open.
        keep = st.rdp.path
        st.rdp.dump(path_for(host))
        st.rdp.path = keep
        invalidate()
        return True
    except OSError:
        return False


def load(host: str) -> Settings | None:
    """Read a machine's saved profile, or None if there's none / it's corrupt."""
    if not host:
        return None
    try:
        st = Settings.load(path_for(host))
    except OSError:
        return None
    # A profile is a starting value, not a file the user is editing: Save must
    # still ask for a name as it would for a new connection.
    st.rdp.path = None
    st.full_address = host
    return st


def delete(host: str) -> bool:
    try:
        os.remove(path_for(host))
        invalidate()
        return True
    except OSError:
        return False


def hosts() -> list[str]:
    """The machines that have a profile, most recently saved first."""
    global _hosts_cache
    # The directory is part of the key, not just its mtime: a missing directory
    # has no mtime at all, so two different empty config dirs would otherwise
    # look identical and share one answer.
    directory, mtime = profiles_dir(), _dir_mtime_ns()
    if _hosts_cache is not None and _hosts_cache[:2] == (directory, mtime):
        return list(_hosts_cache[2])
    found = _scan_hosts()
    _hosts_cache = (directory, mtime, found)
    return list(found)


def _scan_hosts() -> list[str]:
    try:
        entries = os.listdir(profiles_dir())
    except OSError:
        return []
    found: list[tuple[float, str]] = []
    for name in entries:
        if not name.endswith(".rdp"):
            continue
        full = os.path.join(profiles_dir(), name)
        try:
            st = Settings.load(full)
            mtime = os.path.getmtime(full)
        except OSError:
            continue
        if st.full_address:
            found.append((mtime, st.full_address))
    found.sort(reverse=True)
    return [host for _mtime, host in found]
