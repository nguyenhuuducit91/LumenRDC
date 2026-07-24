"""Lấy chứng chỉ của máy chủ RDP và ghi nhớ máy đã được tin cậy.

mstsc hiện cảnh báo "The identity of the remote computer cannot be verified"
*trước khi* gửi thông tin đăng nhập, kèm nút "Don't ask me again". Muốn làm
được như vậy ta phải tự xem chứng chỉ trước, chứ không thể để FreeRDP hỏi
giữa chừng qua terminal.

Cách lấy: mở TCP tới cổng RDP, gửi X.224 Connection Request xin lớp bảo mật
TLS, rồi bắt tay TLS ngay trên socket đó (MS-RDPBCGR mục 1.3.1.1). Vân tay
SHA-256 thu được truyền lại cho FreeRDP qua ``/cert:fingerprint`` nên phiên
thật vẫn được kiểm tra đúng chứng chỉ mà người dùng đã nhìn thấy.
"""

from __future__ import annotations

import hashlib
import os
import socket
import ssl
import subprocess
from dataclasses import dataclass, field

from .config import config_dir

# Cờ requestedProtocols của RDP Negotiation Request.
PROTOCOL_RDP = 0x00000000
PROTOCOL_SSL = 0x00000001
PROTOCOL_HYBRID = 0x00000002
PROTOCOL_HYBRID_EX = 0x00000008

TYPE_RDP_NEG_RSP = 0x02
TYPE_RDP_NEG_FAILURE = 0x03

DEFAULT_TIMEOUT = 10.0


class CertError(RuntimeError):
    """Không lấy được chứng chỉ."""


@dataclass
class ServerCert:
    """Thông tin chứng chỉ đủ để dựng hộp thoại cảnh báo."""

    host: str
    port: int
    fingerprint: str                    # SHA-256, chữ thường, dạng hex liền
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
        """Vân tay chia nhóm 2 ký tự, giống cách Windows hiển thị."""
        fp = self.fingerprint
        return " ".join(fp[i:i + 2] for i in range(0, len(fp), 2)).upper()

    @property
    def problems(self) -> list[str]:
        """Các lý do đáng cảnh báo, theo đúng giọng văn hộp thoại mstsc."""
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
    """Trả về selectedProtocol; ném CertError nếu máy chủ từ chối TLS."""
    header = _recv_exactly(sock, 4)
    if header[0] != 0x03:
        raise CertError("The server did not answer with the RDP protocol.")
    total = int.from_bytes(header[2:4], "big")
    body = _recv_exactly(sock, max(total - 4, 0))
    # body = X.224 CC (7 byte) + tuỳ chọn RDP_NEG_RSP (8 byte)
    if len(body) < 7 or body[1] != 0xD0:
        raise CertError("The server refused the connection request.")
    neg = body[7:]
    if len(neg) < 8:
        # Máy chủ chỉ hỗ trợ Standard RDP Security — không có chứng chỉ TLS.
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
# Lấy chứng chỉ
# --------------------------------------------------------------------------


def fetch(host: str, port: int = 3389, timeout: float = DEFAULT_TIMEOUT) -> ServerCert:
    """Bắt tay TLS với máy chủ RDP và trả về chứng chỉ nó xuất trình."""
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
        # Cổng 3389 mở không có nghĩa là đầu bên kia nói RDP: một port-forward
        # trỏ vào máy đã tắt sẽ nhận TCP rồi reset ngay. Gói lỗi socket thành
        # CertError để phía gọi nhận đúng một loại lỗi, kèm câu tiếng Anh của
        # ứng dụng thay vì "[Errno 104] Connection reset by peer".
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
        # Máy chủ RDP cũ thường chỉ có TLS 1.0 và bộ mã yếu; ta chỉ đọc chứng
        # chỉ chứ không truyền dữ liệu nên nới ràng buộc là chấp nhận được.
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
    """Điền các trường mô tả; im lặng bỏ qua nếu không phân tích được."""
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
    """Đường lui khi thiếu gói cryptography: gọi lệnh openssl."""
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
    """So khớp tên máy với CN/SAN, có xử lý wildcard một cấp."""
    if not names:
        return True                     # không biết thì đừng doạ người dùng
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
# Kho máy chủ đã tin cậy — tương đương "Don't ask me again" của mstsc
# --------------------------------------------------------------------------


def known_hosts_path() -> str:
    return os.path.join(config_dir(), "known_hosts")


def _entry_key(host: str, port: int) -> str:
    return f"{host.lower()}:{port}"


def load_known_hosts() -> dict[str, str]:
    """Ánh xạ 'host:port' -> vân tay đã chấp nhận."""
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
        fh.write("# mstsc - SHA-256 thumbprints of trusted servers\n")
        for key in sorted(entries):
            fh.write(f"{key} {entries[key]}\n")
    os.replace(tmp, path)


def is_trusted(host: str, port: int, fingerprint: str) -> bool:
    return load_known_hosts().get(_entry_key(host, port)) == fingerprint.lower()


def trust(host: str, port: int, fingerprint: str) -> None:
    """Ghi nhớ vân tay này cho máy chủ; thay thế mục cũ nếu chứng chỉ đổi."""
    entries = load_known_hosts()
    entries[_entry_key(host, port)] = fingerprint.lower()
    _write_known_hosts(entries)


def forget(host: str, port: int) -> None:
    entries = load_known_hosts()
    if entries.pop(_entry_key(host, port), None) is not None:
        _write_known_hosts(entries)
