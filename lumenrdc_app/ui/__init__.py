"""Giao diện GTK3 — hộp thoại kết nối và các tab tuỳ chọn.

Mỗi tab là một widget có hai phương thức ``load(settings)`` và
``store(settings)``: nạp giá trị lên widget và ghi ngược về model. Cửa sổ
chính gọi ``store`` trước khi Connect hoặc Save, nên model luôn là bản sao
đúng của những gì người dùng thấy.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
