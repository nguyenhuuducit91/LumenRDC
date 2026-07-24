"""Hồ sơ kết nối theo từng máy — nhớ lại toàn bộ thiết lập của lần trước.

mstsc trên Windows chỉ nhớ danh sách máy đã kết nối (MRU) và ghi cấu hình gần
nhất vào ``Default.rdp``; chọn lại một máy cũ thì mọi tuỳ chọn vẫn là của lần
kết nối trước đó, không phải của riêng máy ấy. Ở đây ta làm nhỉnh hơn: mỗi máy
một file .rdp trong ``~/.config/mstsc/profiles``, nên chọn máy trong ô thả
xuống là điền lại đúng tên đăng nhập, độ phân giải, thiết bị chuyển tiếp… của
lần trước với chính máy đó.

Mật khẩu **không** nằm trong file này. Nó vẫn đi vào keyring qua
:mod:`~lumenrdc_app.creds`, khoá theo (máy, tài khoản, miền).
"""

from __future__ import annotations

import os
import re

from .config import config_dir
from .settings import Settings

# Ký tự an toàn cho tên file; phần còn lại thay bằng "_".
_UNSAFE = re.compile(r"[^a-z0-9._-]+")


def profiles_dir() -> str:
    return os.path.join(config_dir(), "profiles")


def slug(host: str) -> str:
    """Tên file cho một máy: thường hoá, bỏ ký tự lạ, chặn tên rỗng/hiểm."""
    name = _UNSAFE.sub("_", (host or "").strip().lower()).strip("._-")
    return name[:80] or "unnamed"


def path_for(host: str) -> str:
    return os.path.join(profiles_dir(), f"{slug(host)}.rdp")


def exists(host: str) -> bool:
    return bool(host) and os.path.isfile(path_for(host))


def save(st: Settings) -> bool:
    """Ghi hồ sơ cho máy trong ``st``. True nếu ghi được.

    Gọi sau mỗi lần kết nối thành công. Lỗi ghi đĩa bị nuốt: không nhớ được
    thiết lập là bất tiện, không phải lý do để chặn người dùng.
    """
    host = st.host
    if not host:
        return False
    try:
        os.makedirs(profiles_dir(), exist_ok=True)
        # dump() đổi rdp.path; giữ lại để cửa sổ chính không tưởng người dùng
        # đang mở file hồ sơ.
        keep = st.rdp.path
        st.rdp.dump(path_for(host))
        st.rdp.path = keep
        return True
    except OSError:
        return False


def load(host: str) -> Settings | None:
    """Đọc hồ sơ đã lưu của một máy, hoặc None nếu chưa có / hỏng."""
    if not host:
        return None
    try:
        st = Settings.load(path_for(host))
    except OSError:
        return None
    # Hồ sơ là giá trị khởi đầu, không phải file người dùng đang soạn: Save vẫn
    # phải hỏi tên như với một kết nối mới.
    st.rdp.path = None
    st.full_address = host
    return st


def delete(host: str) -> bool:
    try:
        os.remove(path_for(host))
        return True
    except OSError:
        return False


def hosts() -> list[str]:
    """Các máy đã có hồ sơ, mới lưu nhất đứng đầu."""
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
