"""Lưu mật khẩu vào keyring của desktop.

Windows để mật khẩu trong Credential Manager dưới tên ``TERMSRV/<host>``;
tương đương trên Linux là libsecret (gnome-keyring, kwallet qua Secret
Service). Ta dùng đúng cơ chế đó thay vì tự mã hoá, để mật khẩu được khoá
theo phiên đăng nhập của người dùng.

Khoá ``password 51`` trong file .rdp là blob DPAPI của Windows: chỉ máy
Windows sinh ra nó mới giải được. Ta không đọc, không ghi, chỉ giữ nguyên
khi round-trip (:mod:`~mstsc_app.rdpfile` lo việc đó).
"""

from __future__ import annotations

import shutil
import subprocess

from .settings import Settings

SCHEMA_NAME = "com.vietis.mstsc.Credential"

_secret = None          # module gi.repository.Secret, nạp trễ
_schema = None
_probed = False


def _load_secret():
    """Nạp libsecret một lần; trả về None nếu máy không có."""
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
    _schema = Secret.Schema.new(
        SCHEMA_NAME,
        Secret.SchemaFlags.NONE,
        {
            "server": Secret.SchemaAttributeType.STRING,
            "user": Secret.SchemaAttributeType.STRING,
            "domain": Secret.SchemaAttributeType.STRING,
        },
    )
    _secret = Secret
    return _secret


def _attrs(st: Settings) -> dict[str, str]:
    # Chuẩn hoá chữ thường để "SERVER" và "server" không thành hai mục riêng.
    return {
        "server": st.host.lower(),
        "user": st.username.lower(),
        "domain": st.domain.lower(),
    }


def _label(st: Settings) -> str:
    who = st.display_username or "?"
    return f"Remote Desktop: {who}@{st.host}"


def is_available() -> bool:
    """Có chỗ nào lưu được mật khẩu lâu dài không."""
    return _load_secret() is not None or shutil.which("secret-tool") is not None


# --------------------------------------------------------------------------
# API chính — mọi hàm đều nuốt lỗi keyring và coi như "không lưu được",
# vì hỏng keyring không đáng để chặn người dùng kết nối.
# --------------------------------------------------------------------------


def load(st: Settings) -> str | None:
    """Mật khẩu đã lưu cho kết nối này, hoặc None."""
    if not st.host or not st.username:
        return None
    Secret = _load_secret()
    if Secret is not None:
        try:
            return Secret.password_lookup_sync(_schema, _attrs(st), None)
        except Exception:
            return None
    return _secret_tool_lookup(_attrs(st))


def save(st: Settings, password: str) -> bool:
    """Lưu mật khẩu; True nếu thành công."""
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
    """Xoá mật khẩu đã lưu (nút "delete credentials" của mstsc)."""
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


# --------------------------------------------------------------------------
# Đường lui: gọi secret-tool khi không có binding Python cho libsecret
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
    # secret-tool in ra đúng mật khẩu, không thêm xuống dòng.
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
