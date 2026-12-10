"""LumenRDC — a remote desktop (RDP) client for Linux.

GTK interface: a small dialog with Computer/User fields; pressing "Show Options"
opens five tabs — General / Display / Local Resources / Experience / Advanced.
FreeRDP handles the protocol; this part handles the interface, the config file
and the credentials.

Layout:

  rdpfile   read/write .rdp files, keeping the format so they interoperate
  settings  the config model, one property per .rdp key
  freerdp   detect the FreeRDP binary and translate Settings into arguments
  creds     store passwords in the desktop keyring (libsecret)
  certs     fetch the server certificate fingerprint and remember trusted hosts
  session   run and watch the FreeRDP process
  updates   check GitHub Releases for a newer version
  ui        the GTK3 interface
"""

__version__ = "1.0.4"
APP_ID = "io.github.nguyenhuuducit91.LumenRDC"
APP_BRAND = "LumenRDC"
APP_NAME = "LumenRDC"
GITHUB_URL = "https://github.com/nguyenhuuducit91/LumenRDC"

# WM_CLASS must match between our GTK window and the /wm-class flag passed to
# FreeRDP, otherwise the dock splits them into two separate icons. It must also
# match StartupWMClass in the .desktop file.
WM_CLASS = "lumenrdc"

# Old names, still used to read data from the version before the rename (see
# config.py and creds.py). Can be dropped once no one runs the 0.x builds.
LEGACY_ID = "com.vietis.mstsc"
LEGACY_NAME = "mstsc"


def env(name: str, default: str = "") -> str:
    """Read an app environment variable: ``LUMENRDC_<name>``, falling back to
    ``MSTSC_<name>``.

    The 0.x builds prefixed their variables with MSTSC_; user scripts and docs
    may still use them, so they are still accepted — just no longer advertised.
    """
    import os

    value = os.environ.get(f"LUMENRDC_{name}")
    if value is None:
        value = os.environ.get(f"MSTSC_{name}")
    return default if value is None else value
