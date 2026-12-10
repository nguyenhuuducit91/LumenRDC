"""Detect the FreeRDP binary and translate :class:`Settings` into arguments.

The mapping table below is cross-checked directly against libfreerdp-client3's
own argument table (obtained via ``freerdp_client_print_command_line_help``),
not copied from documentation, so it matches the exact FreeRDP build on the machine.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess

from . import settings as S
from . import WM_CLASS, env
from .settings import Settings

# Prefer the X11 client: only it supports /parent-window (embedded mode) and it
# runs fine on Wayland through XWayland.
BINARY_CANDIDATES = [
    ("xfreerdp3", "x11"),
    ("xfreerdp", "x11"),
    ("sdl-freerdp3", "sdl"),
    ("sdl-freerdp", "sdl"),
    ("wlfreerdp3", "wayland"),
    ("wlfreerdp", "wayland"),
]

INSTALL_HINT = "sudo apt install freerdp-x11"


class FreeRdpNotFound(RuntimeError):
    def __init__(self):
        super().__init__(
            "The FreeRDP program was not found.\n\n"
            f"Install it with:\n    {INSTALL_HINT}"
        )


def find_binary() -> tuple[str, str]:
    """Return (path, client kind). Raises FreeRdpNotFound if none is found."""
    override = env("FREERDP") or None
    if override:
        if os.path.isfile(override) and os.access(override, os.X_OK):
            return override, "x11"
        raise FreeRdpNotFound()
    for name, kind in BINARY_CANDIDATES:
        path = shutil.which(name)
        if path:
            return path, kind
    raise FreeRdpNotFound()


def is_available() -> bool:
    try:
        find_binary()
        return True
    except FreeRdpNotFound:
        return False


# --------------------------------------------------------------------------
# Probe the capabilities of the installed FreeRDP build
# --------------------------------------------------------------------------
#
# Some redirection channels (camera, restricted-admin...) exist only in certain
# FreeRDP builds. Rather than guessing, we read the help table of the exact
# binary on the machine and enable features accordingly. That lets the UI stay
# honest: a flag the installed build lacks is disabled with an explanation,
# instead of being clickable and silently doing nothing.

_help_cache: dict[str, str] = {}


def _help_text(binary: str) -> str:
    """The binary's help table (stdout+stderr merged), cached."""
    if binary not in _help_cache:
        text = ""
        for flag in ("/help", "--help"):
            try:
                proc = subprocess.run(
                    [binary, flag], capture_output=True, text=True, timeout=10
                )
                text = proc.stdout + proc.stderr
                if text.strip():
                    break
            except (OSError, subprocess.SubprocessError):
                continue
        _help_cache[binary] = text
    return _help_cache[binary]


def supports(flag: str, binary: str | None = None) -> bool:
    """Whether the installed FreeRDP build has the ``/<flag>`` flag.

    ``flag`` is the flag name without a sigil (e.g. ``"camera"``). If FreeRDP is
    missing, or the help can't be read, returns False — the caller must treat the
    feature as unavailable.
    """
    if binary is None:
        try:
            binary, _kind = find_binary()
        except FreeRdpNotFound:
            return False
    text = _help_text(binary)
    if not text:
        return False
    # FreeRDP lists flags as "/camera", some toggle flags as "camera:...".
    return f"/{flag}" in text or f" {flag}:" in text or f" {flag} " in text


def warm_cache() -> None:
    """Probe the installed FreeRDP once, so nothing else has to wait for it.

    Reading the help table and the version each launches a subprocess with a
    10-second timeout, and both are looked up from the main loop on the way into a
    session (:meth:`~lumenrdc_app.session.Session.start` and :func:`build_args`).
    Left alone, the first connection of the session can stall the interface for as
    long as those timeouts. Call this from a background thread at startup; every
    error is swallowed, since this is only ever an optimisation.
    """
    from . import session as _session

    try:
        binary, _kind = find_binary()
    except FreeRdpNotFound:
        return
    try:
        _help_text(binary)
        _session.probe_version(binary)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Value mapping
# --------------------------------------------------------------------------

# FreeRDP has no separate "satellite" level; satellite is decent bandwidth but
# high latency, so it's grouped with WAN.
NETWORK_BY_CONNECTION_TYPE = {
    S.CONN_MODEM: "modem",
    S.CONN_BROADBAND_LOW: "broadband-low",
    S.CONN_SATELLITE: "wan",
    S.CONN_BROADBAND_HIGH: "broadband-high",
    S.CONN_WAN: "wan",
    S.CONN_LAN: "lan",
    S.CONN_AUTODETECT: "auto",
}

# Use names, not numbers: FreeRDP's help numbers them the opposite way from the
# RDP spec's AUDIO_MODE_* constants, whereas the names are unambiguous.
AUDIO_MODE_NAME = {
    S.AUDIO_PLAY_LOCAL: "redirect",
    S.AUDIO_PLAY_REMOTE: "server",
    S.AUDIO_PLAY_NONE: "none",
}

# The seven Experience-tab effects -> the matching FreeRDP toggle flags.
# A None element means that effect is handled separately (persistent bitmap cache).
EFFECT_FLAGS = [
    "wallpaper",      # Desktop background
    "fonts",          # Font smoothing
    "aero",           # Desktop composition
    "window-drag",    # Show window contents while dragging
    "menu-anims",     # Menu and window animation
    "themes",         # Visual styles
    None,             # Persistent bitmap caching -> /cache:persist
]

# The scale factors FreeRDP accepts for /scale.
ALLOWED_SCALES = (100, 140, 180)


def _scale_for(percent: int) -> int:
    return min(ALLOWED_SCALES, key=lambda s: abs(s - percent))


def _toggle(flag: str, enabled: bool) -> str:
    return f"{'+' if enabled else '-'}{flag}"


def _drive_args(entries: list[str]) -> list[str]:
    """Translate the drivestoredirect drive list into FreeRDP /drive flags."""
    args: list[str] = []
    seen_all = False
    for entry in entries:
        entry = entry.strip().rstrip(";")
        if not entry:
            continue
        if entry == "*":
            # mstsc: every current drive + ones plugged in later.
            if not seen_all:
                args.append("+drives")
                args.append("/drive:hotplug,*")
                seen_all = True
            continue
        if entry.lower() in ("dynamicdrives", "dynamic drives"):
            args.append("/drive:hotplug,*")
            continue
        if "=" in entry:
            name, path = entry.split("=", 1)
        else:
            path = entry
            name = os.path.basename(path.rstrip("/")) or "root"
        args.append(f"/drive:{name},{path}")
    return args


def build_args(
    st: Settings,
    *,
    password: str | None = None,
    parent_window: int | None = None,
    floatbar: bool = True,
    window_title: str | None = None,
    cert_fingerprint: str | None = None,
) -> list[str]:
    """Build the argument list for FreeRDP (without the program name).

    ``password`` should only be passed when arguments are loaded via
    ``/args-from``, otherwise the password would leak into the process list.
    """
    a: list[str] = []

    # ------------------------------------------------------------ connection
    host = st.host
    port = st.port
    a.append(f"/v:{host}:{port}" if port != 3389 else f"/v:{host}")

    if st.username:
        a.append(f"/u:{st.username}")
    if st.domain:
        a.append(f"/d:{st.domain}")
    if password is not None:
        a.append(f"/p:{password}")

    # ------------------------------------------------------------ display
    if st.fullscreen:
        a.append("/f")
    else:
        a.append(f"/size:{st.desktopwidth}x{st.desktopheight}")

    if st.use_multimon:
        a.append("/multimon")
        monitors = st.selectedmonitors.strip()
        if monitors:
            a.append(f"/monitors:{monitors}")
    elif st.rdp.get_bool("span monitors"):
        a.append("+span")

    a.append(f"/bpp:{st.session_bpp}")
    if st.session_bpp >= 32:
        # Ask for the RDP8 graphics pipeline explicitly. xfreerdp3 3.33 stops
        # advertising it once /bpp is given, and some servers require it:
        # GNOME Remote Desktop logs "Client did not advertise support for the
        # Graphics Pipeline" and drops the connection during the capability
        # exchange. The pipeline only works at 32 bpp; Windows servers that
        # lack it fall back to the classic path on their own.
        a.append("/gfx")

    # FreeRDP refuses to enable both of these at once.
    if st.dynamic_resolution:
        a.append("+dynamic-resolution")
    elif st.smart_sizing:
        a.append("+smart-sizing")

    scale = st.desktopscalefactor
    if scale and scale != 100:
        # /scale only accepts 100|140|180, so it must round to the nearest step,
        # while /scale-desktop accepts 100..500 and thus keeps the exact ratio
        # the user chose for desktop apps (where small text and icons hurt most).
        a.append(f"/scale:{_scale_for(scale)}")
        a.append(f"/scale-desktop:{max(100, min(500, scale))}")

    if not floatbar:
        # The connection bar is drawn by the app itself, in a separate X11
        # window. FreeRDP *grabs* the mouse by default, and while grabbed every
        # click goes straight to it no matter which window the pointer is over —
        # the bar shows but its buttons don't respond. Turning off the grab lets
        # the mouse reach the buttons.
        #
        # Trade-off: in full screen the pointer is no longer confined to the
        # session. This isn't needed with FreeRDP's own floatbar because it
        # handles the events inside its own process.
        a.append("-grab-mouse")

    if parent_window is not None:
        # Embedded mode: the connection bar is one we draw ourselves
        # (ui/embed.py). Don't enable FreeRDP's floatbar too, or there would be
        # two overlapping bars.
        a.append(f"/parent-window:{parent_window}")
        # The session lives inside the app's window, and the window can be
        # resized: without one of these two flags, enlarging the window just adds
        # black borders. Respect the user's choice if they already ticked a flag.
        if not st.dynamic_resolution and not st.smart_sizing:
            a.append("+dynamic-resolution")
    elif st.display_connection_bar and floatbar:
        sticky = "on" if st.pin_connection_bar else "off"
        # show:always, not show:fullscreen. With show:fullscreen, pressing the
        # restore button in the middle makes the bar vanish along with full
        # screen, leaving no button to get back — only Ctrl+Alt+Enter.
        a.append(f"/floatbar:sticky:{sticky},default:visible,show:always")

    a.append(f"/t:{window_title or default_window_title(st)}")
    a.append(f"/wm-class:{WM_CLASS}")

    # ------------------------------------------------------ local resources
    a.append(f"/audio-mode:{AUDIO_MODE_NAME.get(st.audiomode, 'redirect')}")
    if st.audiomode == S.AUDIO_PLAY_LOCAL:
        a.append("/sound:sys:pulse")
    if st.audiocapturemode == S.AUDIO_RECORD_LOCAL:
        a.append("/microphone:sys:pulse")

    a.append(_toggle("clipboard", st.redirectclipboard))
    # keyboardhook: 0 = key combinations apply on this computer -> don't grab the keyboard.
    a.append(_toggle("grab-keyboard", st.keyboardhook != S.KBD_LOCAL))

    if st.redirectprinters:
        a.append("/printer")
    if st.redirectsmartcards:
        a.append("/smartcard")
    if st.redirectcomports:
        a.append("/serial")
    # camerastoredirect: camera redirection [MS-RDPECAM] exists only in newer
    # FreeRDP. Only emit the flag when the binary actually has /camera (probed via
    # supports()); on older builds the key is still preserved in the .rdp for
    # round-trip, and the UI disables the matching checkbox with an explanation.
    if st.camerastoredirect.strip() and supports("camera"):
        a.append("/camera")
    a.extend(_drive_args(st.drives))

    # ------------------------------------------------------------ experience
    a.append(f"/network:{NETWORK_BY_CONNECTION_TYPE.get(st.connection_type, 'auto')}")
    for index, flag in enumerate(EFFECT_FLAGS):
        if flag is None:
            continue
        a.append(_toggle(flag, st.get_effect(index)))
    if st.get_effect(6):                      # Persistent bitmap caching
        a.append("/cache:persist")

    a.append(_toggle("compression", st.compression))
    a.append(_toggle("auto-reconnect", st.autoreconnection_enabled))
    if st.videoplaybackmode:
        a.append("+video")

    # ------------------------------------------------------------- security
    if cert_fingerprint:
        # The certificate the user already accepted in our dialog.
        a.append(f"/cert:fingerprint:sha256:{cert_fingerprint}")
    elif st.authentication_level == S.AUTH_CONNECT_NO_WARN:
        a.append("/cert:ignore")
    elif st.authentication_level == S.AUTH_DO_NOT_CONNECT:
        a.append("/cert:deny")

    if not st.enablecredsspsupport:
        a.append("/sec:tls")
    if not st.negotiate_security_layer:
        a.append("-nego")
    if st.administrative_session:
        a.append("/admin")
    # mstsc's /restrictedAdmin: FreeRDP has an equivalent /restricted-admin. Only
    # emit it when the binary has the flag (older builds don't) to avoid breaking
    # the command line.
    if st.restricted_admin and supports("restricted-admin"):
        a.append("/restricted-admin")

    # ------------------------------------------------------------- gateway
    if st.gateway_enabled:
        gw = [f"g:{st.gatewayhostname}"]
        if st.gatewayusername:
            gw.append(f"u:{st.gatewayusername}")
        if st.gatewaydomain:
            gw.append(f"d:{st.gatewaydomain}")
        gw.append("type:auto")
        # "detect" = try a direct connection first, then go through the gateway,
        # matching both "only if needed" and "bypass gateway for local addresses".
        direct_first = st.gatewayusagemethod in (S.GW_IF_NEEDED, S.GW_BYPASS_LOCAL)
        gw.append("usage-method:" + ("detect" if direct_first else "direct"))
        a.append("/gateway:" + ",".join(gw))

    # ------------------------------------------------- startup program
    if st.remoteapplicationmode and st.remoteapplicationprogram:
        app = [f"program:{st.remoteapplicationprogram}"]
        if st.remoteapplicationname:
            app.append(f"name:{st.remoteapplicationname}")
        if st.remoteapplicationcmdline:
            app.append(f"cmd:{st.remoteapplicationcmdline}")
        a.append("/app:" + ",".join(app))
    elif st.alternate_shell:
        a.append(f"/shell:{st.alternate_shell}")
        if st.shell_working_directory:
            a.append(f"/shell-dir:{st.shell_working_directory}")

    return a


def default_window_title(st: Settings) -> str:
    """The session window title, in the format mstsc uses."""
    host = st.host or "Remote Desktop"
    return f"{host} - Remote Desktop Connection"


# --------------------------------------------------------------------------
# Exit codes
# --------------------------------------------------------------------------

# A normal session end: mstsc shows no dialog in these cases, and neither do we.
# Code 12 is ERRINFO_LOGOFF_BY_USER — the server reports the session was logged
# off; this is a valid end, not an error.
NORMAL_EXIT_CODES = frozenset({0, 2, 11, 12})

# The codes below were measured directly on xfreerdp3 3.30.0 by reproducing each
# situation, not copied from documentation. A code not in the table is shown with
# the tail of stderr so the cause can still be traced.
# Wrong account/password. Split into a constant because the main window catches
# this code specifically to re-ask for credentials, just like mstsc.
EXIT_AUTH_FAILED = 134

# The wording tracks mstsc's exact messages on Windows for each situation, so
# someone used to mstsc reads the same thing. In particular the "can't connect"
# error is mstsc's classic block of three reasons.
CANNOT_CONNECT = (
    "Remote Desktop can't connect to the remote computer for one of these "
    "reasons:\n"
    "  1) Remote access to the server is not enabled\n"
    "  2) The remote computer is turned off\n"
    "  3) The remote computer is not available on the network\n\n"
    "Make sure the remote computer is turned on and connected to the network, "
    "and that remote access is enabled."
)

EXIT_CODES = {
    1: "The connection to the remote computer ended.",
    24: "Invalid command line arguments.",
    133: "The remote computer and this computer could not agree on a security "
         "method. Check the Network Level Authentication setting on both sides.",
    EXIT_AUTH_FAILED: "Your credentials did not work. The user name or password "
         "is incorrect.",
    136: "No credentials were supplied for the remote computer.",
    140: "Remote Desktop can't find the computer. Check the computer name and "
         "try again.",
    141: CANNOT_CONNECT,
    143: "The remote computer's certificate could not be validated, or the "
         "secure channel could not be established.",
    147: CANNOT_CONNECT,
}


# On a dropped connection, FreeRDP (with auto-reconnect on) prints lines to
# stderr like "reconnect attempt 3 of 20" / "Network disconnect, reconnecting".
# We detect these to show an mstsc-style message rather than leaving the user
# staring at a frozen screen. The wording varies by FreeRDP version, so match broadly.
_RECONNECT_ATTEMPT = re.compile(r"reconnect.*?(\d+)\s*(?:of|/)\s*(\d+)", re.I)
_RECONNECT_HINT = re.compile(r"\breconnect", re.I)


def reconnect_status(line: str) -> str | None:
    """If the stderr line signals auto-reconnect, return a sentence to show the
    user (mstsc voice); otherwise return None.

    Two levels: with an "N of M" show the attempt count, otherwise a generic line.
    """
    m = _RECONNECT_ATTEMPT.search(line)
    if m:
        return f"Attempting to reconnect to your session… Attempt {m.group(1)} of {m.group(2)}."
    if _RECONNECT_HINT.search(line):
        return "Attempting to reconnect to your session…"
    return None


# The exit code alone is not enough: when the domain controller refuses a
# Kerberos logon, xfreerdp3 3.33 exits with 147 (transport failed), the same
# code as an unreachable host. The reason is only in stderr, so look there.
FAIL_ACCOUNT_LOCKED = "account-locked"
FAIL_PASSWORD_EXPIRED = "password-expired"
FAIL_BAD_PASSWORD = "bad-password"
FAIL_CAPABILITIES = "capabilities"

_FAILURE_PATTERNS = [
    # Checked in order: a locked account often logs a bad-password line too.
    (FAIL_ACCOUNT_LOCKED, re.compile(
        r"credentials have been revoked|ACCOUNT_LOCKED_OUT|ACCOUNT_DISABLED"
        r"|ACCOUNT_RESTRICTION|clients? credentials have been revoked", re.I)),
    (FAIL_PASSWORD_EXPIRED, re.compile(
        r"PASSWORD_EXPIRED|PASSWORD_MUST_CHANGE|Password has expired", re.I)),
    (FAIL_BAD_PASSWORD, re.compile(
        r"Preauthentication failed|LOGON_FAILURE|WRONG_PASSWORD"
        r"|ERRCONNECT_AUTHENTICATION_FAILED", re.I)),
    (FAIL_CAPABILITIES, re.compile(r"CAPABILITIES_EXCHANGE", re.I)),
]

FAILURE_MESSAGES = {
    FAIL_ACCOUNT_LOCKED: (
        "The account is locked out or disabled on the domain.\n\n"
        "Don't try again yet: every attempt keeps the lock in place. Ask your "
        "administrator to unlock it, or wait for the lockout period to pass."
    ),
    FAIL_PASSWORD_EXPIRED: (
        "The password for this account has expired or must be changed.\n\n"
        "Change it from a Windows computer (Ctrl+Alt+Del → Change a password) "
        "or ask your administrator, then connect again."
    ),
    FAIL_BAD_PASSWORD: EXIT_CODES[EXIT_AUTH_FAILED],
    FAIL_CAPABILITIES: (
        "The remote computer ended the connection while the display settings "
        "were being agreed, right after you signed in.\n\n"
        "Some servers, such as GNOME Remote Desktop on Ubuntu, require the "
        "graphics pipeline, which needs 32-bit colour. In Show Options:\n"
        "  • Display: choose Highest Quality (32 bit) colour, untick "
        "\"Use all my monitors\"\n"
        "  • Experience: untick \"Persistent bitmap caching\"\n"
        "  • Local Resources: untick smart cards and printers"
    ),
}


def classify_failure(code: int, stderr_tail: str = "") -> str | None:
    """A ``FAIL_*`` constant when stderr says why the session failed, else None."""
    if code in NORMAL_EXIT_CODES:
        return None
    for kind, pattern in _FAILURE_PATTERNS:
        if pattern.search(stderr_tail):
            return kind
    if code == EXIT_AUTH_FAILED:
        return FAIL_BAD_PASSWORD
    return None


def is_bad_password(code: int, stderr_tail: str = "") -> bool:
    """True when re-asking for the password makes sense (never for a locked account)."""
    return classify_failure(code, stderr_tail) == FAIL_BAD_PASSWORD


def describe_exit(code: int, stderr_tail: str = "") -> str | None:
    """Describe why the session ended; return None if it ended normally."""
    if code in NORMAL_EXIT_CODES:
        return None
    kind = classify_failure(code, stderr_tail)
    if kind is not None:
        message = FAILURE_MESSAGES[kind]
    elif code < 0:
        # Popen.wait() returns -N when the process is killed by signal N.
        message = f"FreeRDP was terminated by signal {-code}."
    else:
        message = EXIT_CODES.get(code) or f"FreeRDP exited with code {code}."
    tail = stderr_tail.strip()
    if tail:
        lines = [l for l in tail.splitlines() if l.strip()][-4:]
        if lines:
            message += "\n\n" + "\n".join(lines)
    return message
