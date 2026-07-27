"""Check for a newer version on GitHub Releases.

This module deliberately keeps the logic (version comparison, JSON parsing)
apart from any UI: the network function accepts an ``opener`` so tests can feed
in fake data without touching the network. Every network/decoding error is
swallowed into an :class:`UpdateResult` with an ``error`` rather than raised —
a failed update check must never nag the user or crash the app.

On privacy: this is the *only* network contact besides the RDP server itself.
It only reaches api.github.com, sends nothing about the user, and can be turned
off with the checkbox in the About tab or the ``LUMENRDC_NO_UPDATE_CHECK``
environment variable.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import GITHUB_URL, __version__, env

# Automatic-check cadence when "check automatically" is on: at most once a day,
# enough to notice a new build without hammering GitHub on every launch.
CHECK_INTERVAL = 24 * 60 * 60

# GitHub requires a User-Agent; without one it returns 403.
_USER_AGENT = f"LumenRDC/{__version__} (+{GITHUB_URL})"


def releases_api_url() -> str:
    """URL of the 'latest release' API, derived from GITHUB_URL. Can be
    overridden with ``LUMENRDC_UPDATE_API`` for tests or an internal mirror."""
    override = env("UPDATE_API")
    if override:
        return override
    owner_repo = GITHUB_URL.rstrip("/").removeprefix("https://github.com/")
    return f"https://api.github.com/repos/{owner_repo}/releases/latest"


def update_disabled() -> bool:
    """The packager/administrator has disabled update checks entirely."""
    value = env("NO_UPDATE_CHECK").strip().lower()
    return value not in ("", "0", "false", "no")


class UpdateError(RuntimeError):
    """Could not obtain the release information."""


@dataclass
class Release:
    """A GitHub release, trimmed to the parts we use."""

    version: str                       # 'v' prefix stripped, e.g. "1.2.0"
    tag: str                           # original tag, e.g. "v1.2.0"
    url: str                           # release page to open in a browser
    deb_url: str | None = None         # attached .deb file, if any
    notes: str = ""
    published: str = ""


@dataclass
class UpdateResult:
    """The result of one check — always returned, never raised."""

    current: str
    latest: str | None = None
    release: Release | None = None
    error: str | None = None

    @property
    def available(self) -> bool:
        return self.release is not None and is_newer(self.release.version, self.current)


# --------------------------------------------------------------------------
# Version comparison
# --------------------------------------------------------------------------

def _normalize(version: str) -> str:
    v = (version or "").strip()
    if v[:1] in ("v", "V"):
        v = v[1:]
    return v.strip()


def version_key(version: str) -> tuple[list[int], tuple[int, str]]:
    """Comparison key for a version string: (numbers, prerelease rank).

    Cuts the prerelease part after '-' (``1.2.0-rc1``): a stable release always
    ranks above the rc with the same numbers. As many numeric segments as can be
    read are used, odd characters are ignored, so a malformed string won't
    break. The numbers are NOT yet padded to equal length — that is left to
    :func:`is_newer`, because "1.0" and "1.0.0" must compare equal.
    """
    release, _, pre = _normalize(version).partition("-")
    parts = []
    for seg in release.split("."):
        digits = "".join(ch for ch in seg if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    # No '-' => stable => rank 1, sorts after any rc with the same numbers.
    return parts, (1, "") if not pre else (0, pre)


def is_newer(candidate: str, current: str) -> bool:
    """Whether ``candidate`` is newer than ``current``."""
    cand_parts, cand_pre = version_key(candidate)
    cur_parts, cur_pre = version_key(current)
    # Pad with zeros to equal length: 1.0 == 1.0.0, not 1.0 < 1.0.0.
    width = max(len(cand_parts), len(cur_parts))
    cand_parts += [0] * (width - len(cand_parts))
    cur_parts += [0] * (width - len(cur_parts))
    if cand_parts != cur_parts:
        return cand_parts > cur_parts
    return cand_pre > cur_pre


# --------------------------------------------------------------------------
# Network
# --------------------------------------------------------------------------

def fetch_latest(*, url: str | None = None, timeout: float = 8.0, opener=None) -> Release:
    """Download the latest release info from GitHub. Raises :class:`UpdateError`.

    ``opener`` defaults to :func:`urllib.request.urlopen`; tests pass a fake so
    they never touch the network.
    """
    url = url or releases_api_url()
    opener = opener or urllib.request.urlopen
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with opener(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("The repository has no releases yet.") from exc
        raise UpdateError(f"GitHub returned HTTP error {exc.code}.") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise UpdateError(f"Could not reach GitHub: {exc}") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise UpdateError("The release data could not be read.") from exc

    return _release_from_json(data)


def _release_from_json(data: dict) -> Release:
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    if not tag:
        raise UpdateError("The release has no version number.")

    deb_url = None
    for asset in data.get("assets") or []:
        name = str(asset.get("name") or "")
        if name.lower().endswith(".deb"):
            deb_url = asset.get("browser_download_url")
            break

    return Release(
        version=_normalize(tag),
        tag=tag,
        url=str(data.get("html_url") or GITHUB_URL),
        deb_url=deb_url,
        notes=str(data.get("body") or "").strip(),
        published=str(data.get("published_at") or ""),
    )


def download(
    url: str,
    dest: str,
    *,
    timeout: float = 30.0,
    opener=None,
    progress=None,
    chunk: int = 64 * 1024,
) -> str:
    """Download ``url`` to ``dest`` and return the path. Raises :class:`UpdateError`.

    Writes to a temporary ``dest.part`` file and only then renames it to
    ``dest`` — a mid-download network drop must not leave a half-written .deb
    that the installer mistakes for a complete build.

    Only accepts ``https://`` URLs: this file will be handed to an installer
    running as root, and downloading over an unencrypted channel would open the
    door for a man-in-the-middle to swap the file.

    ``progress(done, total)`` (if given) is called as data arrives; ``total`` is
    ``None`` if the server doesn't report Content-Length. ``opener`` defaults to
    :func:`urllib.request.urlopen`; tests pass a fake so they never touch the network.
    """
    if not url.lower().startswith("https://"):
        raise UpdateError("Refusing to download over a non-HTTPS link.")

    opener = opener or urllib.request.urlopen
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    part = dest + ".part"
    try:
        with opener(request, timeout=timeout) as response:
            length = response.headers.get("Content-Length") if hasattr(response, "headers") else None
            total = int(length) if length and length.isdigit() else None
            done = 0
            with open(part, "wb") as out:
                while True:
                    block = response.read(chunk)
                    if not block:
                        break
                    out.write(block)
                    done += len(block)
                    if progress is not None:
                        progress(done, total)
    except urllib.error.HTTPError as exc:
        _discard(part)
        raise UpdateError(f"GitHub returned HTTP error {exc.code}.") from exc
    except (urllib.error.URLError, OSError) as exc:
        _discard(part)
        raise UpdateError(f"Could not download the update: {exc}") from exc

    try:
        import os

        os.replace(part, dest)
    except OSError as exc:
        _discard(part)
        raise UpdateError(f"Could not save the download: {exc}") from exc
    return dest


def _discard(path: str) -> None:
    """Delete a partial file, swallowing errors — cleanup must not break things further."""
    import os

    try:
        os.remove(path)
    except OSError:
        pass


def check(current: str = __version__, **kwargs) -> UpdateResult:
    """Check once, wrapping any error in the result instead of raising."""
    result = UpdateResult(current=current)
    try:
        release = fetch_latest(**kwargs)
    except UpdateError as exc:
        result.error = str(exc)
        return result
    result.release = release
    result.latest = release.version
    return result
