"""Fetch the RDP server's certificate and remember trusted hosts.

mstsc shows the warning "The identity of the remote computer cannot be verified"
*before* sending credentials, with a "Don't ask me again" button. To do the
same we have to inspect the certificate ourselves first, rather than letting
FreeRDP ask midway through the terminal.

How: open TCP to the RDP port, send an X.224 Connection Request asking for the
TLS security layer, then do the TLS handshake right on that socket (MS-RDPBCGR
§1.3.1.1). The resulting SHA-256 fingerprint is passed back to FreeRDP via
``/cert:fingerprint`` so the real session still verifies the exact certificate
the user was shown.
"""

from __future__ import annotations

import hashlib
import os
import socket
import ssl
import subprocess
from dataclasses import dataclass, field

from .config import config_dir

# The requestedProtocols flags of the RDP Negotiation Request.
PROTOCOL_RDP = 0x00000000
PROTOCOL_SSL = 0x00000001
PROTOCOL_HYBRID = 0x00000002
PROTOCOL_HYBRID_EX = 0x00000008

TYPE_RDP_NEG_RSP = 0x02
TYPE_RDP_NEG_FAILURE = 0x03

DEFAULT_TIMEOUT = 10.0


class CertError(RuntimeError):
    """Could not fetch the certificate."""


@dataclass
class ServerCert:
    """Enough certificate information to build the warning dialog."""

    host: str
    port: int
    fingerprint: str                    # SHA-256, lowercase, contiguous hex
    der: bytes = b""
    subject: str = ""
    issuer: str = ""
    not_before: str = ""
    not_after: str = ""
    hostname_matches: bool = True
    expired: bool = False
    self_signed: bool = False
    names: list[str] = field(default_factory=list)

    @property
    def fingerprint_display(self) -> str:
        """The fingerprint grouped in pairs, the way Windows displays it."""
        fp = self.fingerprint
        return " ".join(fp[i:i + 2] for i in range(0, len(fp), 2)).upper()

    @property
    def problems(self) -> list[str]:
        """The reasons worth warning about, in mstsc's dialog wording."""
        out = []
        if self.self_signed:
            out.append(
                "The certificate is not from a trusted certifying authority."
            )
        if self.expired:
            out.append("The certificate has expired or is not yet valid.")
        if not self.hostname_matches:
            out.append(
                "The name on the certificate does not match the name of the "
                "computer you are connecting to."
            )
        return out


# --------------------------------------------------------------------------
# X.224 / TPKT
# --------------------------------------------------------------------------


def _connection_request(requested: int) -> bytes:
    neg = bytes([0x01, 0x00]) + (8).to_bytes(2, "little") + requested.to_bytes(
        4, "little"
    )
    x224 = bytes([6 + len(neg), 0xE0, 0x00, 0x00, 0x00, 0x00, 0x00])
    tpkt_len = 4 + len(x224) + len(neg)
    return bytes([0x03, 0x00]) + tpkt_len.to_bytes(2, "big") + x224 + neg


def _recv_exactly(sock: socket.socket, count: int) -> bytes:
    buf = b""
    while len(buf) < count:
        chunk = sock.recv(count - len(buf))
        if not chunk:
            raise CertError("The server closed the connection while negotiating security.")
        buf += chunk
    return buf


def _read_negotiation_response(sock: socket.socket) -> int:
    """Return selectedProtocol; raise CertError if the server refuses TLS."""
    header = _recv_exactly(sock, 4)
    if header[0] != 0x03:
        raise CertError("The server did not answer with the RDP protocol.")
    total = int.from_bytes(header[2:4], "big")
    body = _recv_exactly(sock, max(total - 4, 0))
    # body = X.224 CC (7 bytes) + optional RDP_NEG_RSP (8 bytes)
    if len(body) < 7 or body[1] != 0xD0:
        raise CertError("The server refused the connection request.")
    neg = body[7:]
    if len(neg) < 8:
        # The server only supports Standard RDP Security — no TLS certificate.
        return PROTOCOL_RDP
    if neg[0] == TYPE_RDP_NEG_FAILURE:
        raise CertError(
            "The server rejected the TLS security layer (code "
            f"{int.from_bytes(neg[4:8], 'little')})."
        )
    if neg[0] != TYPE_RDP_NEG_RSP:
        raise CertError("The server sent an invalid security negotiation response.")
    return int.from_bytes(neg[4:8], "little")


# --------------------------------------------------------------------------
# Fetch the certificate
# --------------------------------------------------------------------------


def fetch(host: str, port: int = 3389, timeout: float = DEFAULT_TIMEOUT) -> ServerCert:
    """Do a TLS handshake with the RDP server and return the certificate it presents."""
    if not host:
        raise CertError("No computer name was entered.")
    try:
        raw = socket.create_connection((host, port), timeout=timeout)
    except socket.gaierror:
        raise CertError(f"The computer name could not be resolved: {host}") from None
    except OSError as exc:
        raise CertError(f"Cannot connect to {host}:{port} ({exc.strerror}).") from None

    with raw:
        raw.settimeout(timeout)
        # An open port 3389 doesn't mean the other end speaks RDP: a port-forward
        # pointing at a powered-off machine accepts TCP and then resets at once.
        # Wrap the socket error as a CertError so the caller gets a single error
        # type with the app's own English wording instead of
        # "[Errno 104] Connection reset by peer".
        try:
            raw.sendall(_connection_request(PROTOCOL_SSL | PROTOCOL_HYBRID))
            selected = _read_negotiation_response(raw)
        except socket.timeout:
            raise CertError(
                f"{host}:{port} did not answer in time. The port may be open "
                "without an RDP service behind it."
            ) from None
        except OSError as exc:
            raise CertError(
                f"{host}:{port} accepted the connection but dropped it while "
                f"negotiating security ({exc.strerror or exc}). Check that "
                "Remote Desktop is enabled on that computer."
            ) from None
        if selected == PROTOCOL_RDP:
            raise CertError(
                "The server uses the legacy RDP security layer, so there is no TLS "
                "certificate to check."
            )

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        # Old RDP servers often only have TLS 1.0 and weak ciphers; we only read
        # the certificate and transfer no data, so relaxing the constraints is fine.
        try:
            ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        except ssl.SSLError:
            pass
        try:
            tls = ctx.wrap_socket(raw, server_hostname=host)
        except ssl.SSLError as exc:
            raise CertError(f"The TLS handshake failed: {exc.reason or exc}.") from None
        except OSError as exc:
            raise CertError(f"The TLS handshake failed: {exc}.") from None
        with tls:
            der = tls.getpeercert(binary_form=True)

    if not der:
        raise CertError("The server did not send a certificate.")

    cert = ServerCert(
        host=host,
        port=port,
        fingerprint=hashlib.sha256(der).hexdigest(),
        der=der,
    )
    _describe(cert)
    return cert


def _describe(cert: ServerCert) -> None:
    """Fill in the descriptive fields; silently skip if it can't be parsed."""
    if _describe_with_cryptography(cert):
        return
    _describe_with_openssl(cert)


def _describe_with_cryptography(cert: ServerCert) -> bool:
    try:
        from cryptography import x509
        from cryptography.x509.oid import ExtensionOID, NameOID
    except ImportError:
        return False
    try:
        from datetime import datetime, timezone

        x = x509.load_der_x509_certificate(cert.der)
    except Exception:
        return False

    def common_name(name) -> str:
        vals = name.get_attributes_for_oid(NameOID.COMMON_NAME)
        return vals[0].value if vals else name.rfc4514_string()

    cert.subject = common_name(x.subject)
    cert.issuer = common_name(x.issuer)
    cert.not_before = x.not_valid_before_utc.strftime("%b %d, %Y")
    cert.not_after = x.not_valid_after_utc.strftime("%b %d, %Y")
    now = datetime.now(timezone.utc)
    cert.expired = not (x.not_valid_before_utc <= now <= x.not_valid_after_utc)
    cert.self_signed = x.issuer == x.subject

    names = [cert.subject] if cert.subject else []
    try:
        san = x.extensions.get_extension_for_oid(ExtensionOID.SUBJECT_ALTERNATIVE_NAME)
        names += san.value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        pass
    cert.names = names
    cert.hostname_matches = _matches_host(cert.host, names)
    return True


def _describe_with_openssl(cert: ServerCert) -> None:
    """Fallback when the cryptography package is missing: call the openssl command."""
    import shutil

    if not shutil.which("openssl"):
        return
    pem = ssl.DER_cert_to_PEM_cert(cert.der).encode()
    try:
        proc = subprocess.run(
            ["openssl", "x509", "-noout", "-subject", "-issuer", "-dates", "-checkend", "0"],
            input=pem,
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return
    text = proc.stdout.decode("utf-8", "replace")
    for line in text.splitlines():
        if line.startswith("subject="):
            cert.subject = _openssl_cn(line[8:]) or line[8:].strip()
        elif line.startswith("issuer="):
            cert.issuer = _openssl_cn(line[7:]) or line[7:].strip()
        elif line.startswith("notBefore="):
            cert.not_before = line[10:].strip()
        elif line.startswith("notAfter="):
            cert.not_after = line[9:].strip()
    cert.expired = "Certificate will expire" in text or proc.returncode == 1
    cert.self_signed = bool(cert.subject) and cert.subject == cert.issuer
    cert.names = [cert.subject] if cert.subject else []
    cert.hostname_matches = _matches_host(cert.host, cert.names)


def _openssl_cn(dn: str) -> str:
    for part in dn.replace("/", ",").split(","):
        part = part.strip()
        if part.upper().startswith("CN"):
            return part.split("=", 1)[1].strip()
    return ""


def _matches_host(host: str, names: list[str]) -> bool:
    """Match the host name against CN/SAN, handling a single-level wildcard."""
    if not names:
        return True                     # if we don't know, don't scare the user
    host = host.lower().rstrip(".")
    for name in names:
        name = (name or "").lower().rstrip(".")
        if not name:
            continue
        if name == host:
            return True
        if name.startswith("*.") and host.count(".") >= 1:
            if host.split(".", 1)[1] == name[2:]:
                return True
    return False


# --------------------------------------------------------------------------
# The trusted-host store — the equivalent of mstsc's "Don't ask me again"
# --------------------------------------------------------------------------


def known_hosts_path() -> str:
    return os.path.join(config_dir(), "known_hosts")


def _entry_key(host: str, port: int) -> str:
    return f"{host.lower()}:{port}"


def load_known_hosts() -> dict[str, str]:
    """Map 'host:port' -> the accepted fingerprint."""
    out: dict[str, str] = {}
    try:
        with open(known_hosts_path(), encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    out[parts[0].lower()] = parts[1].lower()
    except OSError:
        pass
    return out


def _write_known_hosts(entries: dict[str, str]) -> None:
    os.makedirs(config_dir(), exist_ok=True)
    path = known_hosts_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("# LumenRDC - SHA-256 thumbprints of trusted servers\n")
        for key in sorted(entries):
            fh.write(f"{key} {entries[key]}\n")
    os.replace(tmp, path)


def is_trusted(host: str, port: int, fingerprint: str) -> bool:
    return load_known_hosts().get(_entry_key(host, port)) == fingerprint.lower()


def trust(host: str, port: int, fingerprint: str) -> None:
    """Remember this fingerprint for the server; replace the old entry if the cert changed."""
    entries = load_known_hosts()
    entries[_entry_key(host, port)] = fingerprint.lower()
    _write_known_hosts(entries)


def forget(host: str, port: int) -> None:
    entries = load_known_hosts()
    if entries.pop(_entry_key(host, port), None) is not None:
        _write_known_hosts(entries)
