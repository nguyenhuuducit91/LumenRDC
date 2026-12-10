"""The connection config model, mapping 1-to-1 onto the keys in a .rdp file.

The source of truth is an internal :class:`~lumenrdc_app.rdpfile.RdpFile`, so
every unknown key produced by mstsc/Windows is preserved on Save As. The
properties below are just a typed access layer for the UI to use.
"""

from __future__ import annotations

import os

from .rdpfile import RdpFile

# --------------------------------------------------------------------------
# Constants with mstsc's exact semantics
# --------------------------------------------------------------------------

SCREEN_MODE_WINDOWED = 1
SCREEN_MODE_FULLSCREEN = 2

# connection type — the exact order of mstsc's "Choose your connection speed" combo
CONN_MODEM = 1              # Modem (56 kbps)
CONN_BROADBAND_LOW = 2      # Low-speed broadband (256 kbps - 2 Mbps)
CONN_SATELLITE = 3          # Satellite (2 Mbps - 16 Mbps with high latency)
CONN_BROADBAND_HIGH = 4     # High-speed broadband (2 Mbps - 10 Mbps)
CONN_WAN = 5                # WAN (10 Mbps or higher with high latency)
CONN_LAN = 6                # LAN (10 Mbps or higher)
CONN_AUTODETECT = 7         # Detect connection quality automatically

CONNECTION_TYPE_LABELS = [
    (CONN_MODEM, "Modem (56 kbps)"),
    (CONN_BROADBAND_LOW, "Low-speed broadband (256 kbps - 2 Mbps)"),
    (CONN_SATELLITE, "Satellite (2 Mbps - 16 Mbps with high latency)"),
    (CONN_BROADBAND_HIGH, "High-speed broadband (2 Mbps - 10 Mbps)"),
    (CONN_WAN, "WAN (10 Mbps or higher with high latency)"),
    (CONN_LAN, "LAN (10 Mbps or higher)"),
    (CONN_AUTODETECT, "Detect connection quality automatically"),
]

# audiomode — "Remote audio playback"
AUDIO_PLAY_LOCAL = 0        # Play on this computer
AUDIO_PLAY_REMOTE = 1       # Play on remote computer
AUDIO_PLAY_NONE = 2         # Do not play

# audiocapturemode — "Remote audio recording"
AUDIO_RECORD_NONE = 0       # Do not record
AUDIO_RECORD_LOCAL = 1      # Record from this computer

# keyboardhook — "Apply Windows key combinations"
KBD_LOCAL = 0               # On this computer
KBD_REMOTE = 1              # On the remote computer
KBD_FULLSCREEN_ONLY = 2     # Only when using the full screen

# authentication level — the "Server authentication" group on the Advanced tab
AUTH_CONNECT_NO_WARN = 0    # Connect and don't warn me
AUTH_DO_NOT_CONNECT = 1     # Do not connect
AUTH_WARN = 2               # Warn me

# gatewayusagemethod
GW_DISABLED = 0             # Do not use an RD Gateway server
GW_ALWAYS = 1               # Always use an RD Gateway server
GW_IF_NEEDED = 2            # Use only if direct connection fails
GW_DEFAULT = 3              # Use the default RD Gateway settings
GW_BYPASS_LOCAL = 4         # Bypass RD Gateway for local addresses (default)

# gatewaycredentialssource
GW_CRED_NTLM = 0            # Ask for password (NTLM)
GW_CRED_SMARTCARD = 1       # Smart card
GW_CRED_ANY = 4             # Allow me to select later

COLOR_DEPTHS = [
    (15, "High Color (15 bit)"),
    (16, "High Color (16 bit)"),
    (24, "True Color (24 bit)"),
    (32, "Highest Quality (32 bit)"),
]

# The steps of the "Display configuration" slider on the Display tab.
RESOLUTION_STEPS = [
    (640, 480), (800, 600), (1024, 768), (1152, 864), (1280, 720),
    (1280, 768), (1280, 800), (1280, 960), (1280, 1024), (1360, 768),
    (1366, 768), (1400, 1050), (1440, 900), (1600, 900), (1600, 1200),
    (1680, 1050), (1920, 1080), (1920, 1200), (2560, 1440), (3840, 2160),
]

# The seven effects on the Experience tab: (display label, .rdp key, inverted?)
# "inverted" = the .rdp key is stored as "disable ..." so ticked = 0.
EXPERIENCE_EFFECTS = [
    ("Desktop background", "disable wallpaper", True),
    ("Font smoothing", "allow font smoothing", False),
    ("Desktop composition", "allow desktop composition", False),
    ("Show window contents while dragging", "disable full window drag", True),
    ("Menu and window animation", "disable menu anims", True),
    ("Visual styles", "disable themes", True),
    ("Persistent bitmap caching", "bitmapcachepersistenable", False),
]

# Which effects are on for each connection speed. This table is reconstructed
# from mstsc's observed behavior; Microsoft publishes no official table, so if
# you compare against a specific Windows build and see a difference, adjust it
# here. Element order matches EXPERIENCE_EFFECTS.
EXPERIENCE_PRESETS = {
    CONN_MODEM:          (False, False, False, False, False, False, True),
    CONN_BROADBAND_LOW:  (False, False, False, False, False, True,  True),
    CONN_SATELLITE:      (True,  False, False, False, False, True,  True),
    CONN_BROADBAND_HIGH: (True,  False, False, False, True,  True,  True),
    CONN_WAN:            (True,  True,  True,  True,  True,  True,  True),
    CONN_LAN:            (True,  True,  True,  True,  True,  True,  True),
}

# Default values for a new connection, exactly as mstsc's Default.rdp produces.
DEFAULTS: list[tuple[str, str, str]] = [
    ("screen mode id", "i", "2"),
    # mstsc leaves "use multimon" = 0; we turn it on because nearly everyone
    # wants to use all their monitors. A saved .rdp file still beats this default.
    ("use multimon", "i", "1"),
    ("desktopwidth", "i", "1920"),
    ("desktopheight", "i", "1080"),
    ("session bpp", "i", "32"),
    ("winposstr", "s", "0,3,0,0,800,600"),
    ("compression", "i", "1"),
    ("keyboardhook", "i", "2"),
    ("audiocapturemode", "i", "0"),
    ("videoplaybackmode", "i", "1"),
    ("connection type", "i", "7"),
    ("networkautodetect", "i", "1"),
    ("bandwidthautodetect", "i", "1"),
    ("displayconnectionbar", "i", "1"),
    # Pin the connection bar by default: most people want it to stay put rather
    # than slide up and have to hunt for it with the mouse. Added to DEFAULTS so
    # the value is written into the .rdp file rather than left for another client
    # to guess when the key is missing. A saved file still wins.
    ("pinconnectionbar", "i", "1"),
    ("enableworkspacereconnect", "i", "0"),
    ("disable wallpaper", "i", "0"),
    ("allow font smoothing", "i", "0"),
    ("allow desktop composition", "i", "0"),
    ("disable full window drag", "i", "1"),
    ("disable menu anims", "i", "1"),
    ("disable themes", "i", "0"),
    ("disable cursor setting", "i", "0"),
    ("bitmapcachepersistenable", "i", "1"),
    ("full address", "s", ""),
    ("audiomode", "i", "0"),
    ("redirectprinters", "i", "1"),
    ("redirectlocation", "i", "0"),
    ("redirectcomports", "i", "0"),
    ("redirectsmartcards", "i", "1"),
    ("redirectwebauthn", "i", "1"),
    ("redirectclipboard", "i", "1"),
    ("redirectposdevices", "i", "0"),
    ("drivestoredirect", "s", ""),
    ("autoreconnection enabled", "i", "1"),
    ("authentication level", "i", "2"),
    ("prompt for credentials", "i", "0"),
    ("negotiate security layer", "i", "1"),
    ("remoteapplicationmode", "i", "0"),
    ("alternate shell", "s", ""),
    ("shell working directory", "s", ""),
    ("gatewayhostname", "s", ""),
    ("gatewayusagemethod", "i", "4"),
    ("gatewaycredentialssource", "i", "4"),
    ("gatewayprofileusagemethod", "i", "0"),
    ("promptcredentialonce", "i", "0"),
    ("gatewaybrokeringtype", "i", "0"),
    ("use redirection server name", "i", "0"),
    ("rdgiskdcproxy", "i", "0"),
    ("kdcproxyname", "s", ""),
    ("enablerdsaadauth", "i", "0"),
]


def _int_prop(key: str, default: int = 0):
    def getter(self):
        return self.rdp.get_int(key, default)

    def setter(self, value):
        self.rdp.set_int(key, int(value))

    return property(getter, setter)


def _bool_prop(key: str, default: bool = False):
    def getter(self):
        return self.rdp.get_bool(key, default)

    def setter(self, value):
        self.rdp.set_bool(key, bool(value))

    return property(getter, setter)


def _str_prop(key: str, default: str = ""):
    def getter(self):
        return self.rdp.get_str(key, default)

    def setter(self, value):
        self.rdp.set_str(key, value or "")

    return property(getter, setter)


class Settings:
    """The configuration of a single RDP connection."""

    def __init__(self, rdp: RdpFile | None = None):
        self.rdp = rdp if rdp is not None else RdpFile()
        # The password is never written into the .rdp in readable form; it's kept
        # in memory for the current session, and stored long-term via the creds
        # module.
        self.password: str | None = None
        self.save_credentials = False
        # Restricted Admin mode (mstsc's /restrictedAdmin): no password logon to
        # the target machine. mstsc only enables it from the command line, there
        # is no standard .rdp key, so this is a per-session flag not written to
        # the file.
        self.restricted_admin = False

    @classmethod
    def new_default(cls) -> "Settings":
        s = cls()
        for key, typ, value in DEFAULTS:
            s.rdp._set(key, typ, value)
        return s

    @classmethod
    def load(cls, path: str) -> "Settings":
        s = cls.new_default()
        loaded = RdpFile.load(path)
        for key, typ, value in loaded.items():
            s.rdp._set(key, typ, value)
        s.rdp.path = path
        return s

    def save(self, path: str) -> None:
        self.rdp.dump(path)

    @property
    def path(self) -> str | None:
        return self.rdp.path

    # ------------------------------------------------------------- General

    full_address = _str_prop("full address")
    username = _str_prop("username")
    domain = _str_prop("domain")
    administrative_session = _bool_prop("administrative session")

    @property
    def host(self) -> str:
        """The host part, with the port removed."""
        addr = self.full_address
        if addr.startswith("["):                       # IPv6 like [::1]:3389
            end = addr.find("]")
            return addr[: end + 1] if end > 0 else addr
        return addr.rsplit(":", 1)[0] if ":" in addr else addr

    @property
    def port(self) -> int:
        addr = self.full_address
        if addr.startswith("["):
            end = addr.find("]")
            tail = addr[end + 1:] if end > 0 else ""
            return int(tail[1:]) if tail.startswith(":") and tail[1:].isdigit() else 3389
        if ":" in addr:
            tail = addr.rsplit(":", 1)[1]
            if tail.isdigit():
                return int(tail)
        return 3389

    @property
    def display_username(self) -> str:
        """The username for display: DOMAIN\\user if there is a domain."""
        if self.domain and "\\" not in self.username and "@" not in self.username:
            return f"{self.domain}\\{self.username}"
        return self.username

    def set_display_username(self, value: str) -> None:
        """Accept DOMAIN\\user, user@domain or user; split into the two fields."""
        value = (value or "").strip()
        if "\\" in value:
            self.domain, self.username = value.split("\\", 1)
        else:
            # The field is the whole truth, as in mstsc: a bare "user" means no
            # domain, so a domain left over from an earlier entry must not stick.
            # user@domain is a UPN — kept whole in username, domain empty.
            self.username = value
            self.domain = ""

    # ------------------------------------------------------------- Display

    screen_mode_id = _int_prop("screen mode id", SCREEN_MODE_FULLSCREEN)
    desktopwidth = _int_prop("desktopwidth", 1920)
    desktopheight = _int_prop("desktopheight", 1080)
    session_bpp = _int_prop("session bpp", 32)
    use_multimon = _bool_prop("use multimon")
    selectedmonitors = _str_prop("selectedmonitors")
    maximize_to_current_displays = _bool_prop("maximizetocurrentdisplays")
    smart_sizing = _bool_prop("smart sizing")
    dynamic_resolution = _bool_prop("dynamic resolution")
    display_connection_bar = _bool_prop("displayconnectionbar", True)
    pin_connection_bar = _bool_prop("pinconnectionbar", True)
    desktopscalefactor = _int_prop("desktopscalefactor", 100)

    @property
    def fullscreen(self) -> bool:
        return self.screen_mode_id == SCREEN_MODE_FULLSCREEN

    @fullscreen.setter
    def fullscreen(self, value: bool) -> None:
        self.screen_mode_id = SCREEN_MODE_FULLSCREEN if value else SCREEN_MODE_WINDOWED

    # ------------------------------------------------------ Local Resources

    audiomode = _int_prop("audiomode", AUDIO_PLAY_LOCAL)
    audiocapturemode = _int_prop("audiocapturemode", AUDIO_RECORD_NONE)
    audioqualitymode = _int_prop("audioqualitymode", 0)
    keyboardhook = _int_prop("keyboardhook", KBD_FULLSCREEN_ONLY)
    redirectprinters = _bool_prop("redirectprinters", True)
    redirectclipboard = _bool_prop("redirectclipboard", True)
    redirectsmartcards = _bool_prop("redirectsmartcards", True)
    redirectcomports = _bool_prop("redirectcomports")
    redirectposdevices = _bool_prop("redirectposdevices")
    redirectwebauthn = _bool_prop("redirectwebauthn", True)
    redirectlocation = _bool_prop("redirectlocation")
    camerastoredirect = _str_prop("camerastoredirect")
    drivestoredirect = _str_prop("drivestoredirect")

    @property
    def drives(self) -> list[str]:
        """The selected drives. '*' means all drives, including ones plugged in later."""
        raw = self.drivestoredirect.strip()
        return [d for d in (p.strip() for p in raw.split(";")) if d]

    @drives.setter
    def drives(self, value: list[str]) -> None:
        self.drivestoredirect = ";".join(value)

    # ---------------------------------------------------------- Experience

    connection_type = _int_prop("connection type", CONN_AUTODETECT)
    networkautodetect = _bool_prop("networkautodetect", True)
    bandwidthautodetect = _bool_prop("bandwidthautodetect", True)
    compression = _bool_prop("compression", True)
    videoplaybackmode = _bool_prop("videoplaybackmode", True)
    autoreconnection_enabled = _bool_prop("autoreconnection enabled", True)

    def get_effect(self, index: int) -> bool:
        _label, key, inverted = EXPERIENCE_EFFECTS[index]
        value = self.rdp.get_bool(key)
        return (not value) if inverted else value

    def set_effect(self, index: int, enabled: bool) -> None:
        _label, key, inverted = EXPERIENCE_EFFECTS[index]
        self.rdp.set_bool(key, (not enabled) if inverted else enabled)

    def apply_experience_preset(self, conn_type: int) -> None:
        """Set the 7 effects by connection speed, like mstsc when the combo changes."""
        preset = EXPERIENCE_PRESETS.get(conn_type)
        if preset is None:
            return
        for i, enabled in enumerate(preset):
            self.set_effect(i, enabled)

    # ------------------------------------------------------------ Advanced

    authentication_level = _int_prop("authentication level", AUTH_WARN)
    enablecredsspsupport = _bool_prop("enablecredsspsupport", True)
    negotiate_security_layer = _bool_prop("negotiate security layer", True)
    prompt_for_credentials = _bool_prop("prompt for credentials")
    enablerdsaadauth = _bool_prop("enablerdsaadauth")

    gatewayhostname = _str_prop("gatewayhostname")
    gatewayusagemethod = _int_prop("gatewayusagemethod", GW_BYPASS_LOCAL)
    gatewaycredentialssource = _int_prop("gatewaycredentialssource", GW_CRED_ANY)
    gatewayprofileusagemethod = _int_prop("gatewayprofileusagemethod", 0)
    gatewayusername = _str_prop("gatewayusername")
    gatewaydomain = _str_prop("gatewaydomain")
    promptcredentialonce = _bool_prop("promptcredentialonce")

    @property
    def gateway_enabled(self) -> bool:
        # GW_BYPASS_LOCAL also counts as "uses a gateway", it just sends local
        # addresses directly. A new connection defaults to 4, but with an empty
        # hostname the gateway still isn't activated.
        return self.gatewayusagemethod in (
            GW_ALWAYS,
            GW_IF_NEEDED,
            GW_BYPASS_LOCAL,
        ) and bool(self.gatewayhostname)

    # ------------------------------ Programs (no dedicated tab in the Win11 UI,
    # but still read/written in full so the .rdp file round-trips without loss)

    alternate_shell = _str_prop("alternate shell")
    shell_working_directory = _str_prop("shell working directory")
    remoteapplicationmode = _bool_prop("remoteapplicationmode")
    remoteapplicationname = _str_prop("remoteapplicationname")
    remoteapplicationprogram = _str_prop("remoteapplicationprogram")
    remoteapplicationcmdline = _str_prop("remoteapplicationcmdline")

    # ------------------------------------------------------------- utilities

    def credential_key(self) -> str:
        """The credential identifier key, the equivalent of Windows' TERMSRV/<host>."""
        return f"{self.host.lower()}|{self.domain.lower()}|{self.username.lower()}"

    def suggested_filename(self) -> str:
        host = self.host or "Default"
        return f"{host}.rdp"


def default_rdp_dir() -> str:
    """The default directory for .rdp files (Windows uses Documents)."""
    for var in ("XDG_DOCUMENTS_DIR",):
        p = os.environ.get(var)
        if p and os.path.isdir(p):
            return p
    docs = os.path.expanduser("~/Documents")
    return docs if os.path.isdir(docs) else os.path.expanduser("~")
