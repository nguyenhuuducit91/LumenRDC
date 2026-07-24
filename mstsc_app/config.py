"""Trạng thái của ứng dụng nằm ngoài file .rdp: thư mục cấu hình và MRU.

Windows giữ danh sách máy đã kết nối trong registry
(``HKCU\\Software\\Microsoft\\Terminal Server Client\\Default``) và ghi cấu
hình lần cuối vào ``Documents\\Default.rdp``. Ta làm y hệt, chỉ đổi chỗ chứa
danh sách sang một file text trong thư mục cấu hình XDG.
"""

from __future__ import annotations

import os

from .settings import default_rdp_dir

MAX_RECENT = 10


def config_dir() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "mstsc")


def recent_path() -> str:
    return os.path.join(config_dir(), "recent")


def default_rdp_path() -> str:
    """File Default.rdp — cấu hình của lần kết nối gần nhất."""
    return os.path.join(default_rdp_dir(), "Default.rdp")


def load_recent() -> list[str]:
    """Danh sách máy đã kết nối, mới nhất đứng đầu."""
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
    """Đưa ``host`` lên đầu danh sách và ghi xuống đĩa."""
    host = (host or "").strip()
    if not host:
        return load_recent()
    items = [h for h in load_recent() if h.lower() != host.lower()]
    items.insert(0, host)
    items = items[:MAX_RECENT]
    _write_recent(items)
    return items


def remove_recent(host: str) -> list[str]:
    """Bỏ một máy khỏi danh sách đã kết nối — tương đương xoá khoá MRU trong
    registry của Windows. Trả về danh sách còn lại."""
    host = (host or "").strip()
    if not host:
        return load_recent()
    items = [h for h in load_recent() if h.lower() != host.lower()]
    _write_recent(items)
    return items


def _write_recent(items: list[str]) -> None:
    """Ghi cả danh sách xuống đĩa. Danh sách rỗng thì xoá hẳn file cho sạch."""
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
