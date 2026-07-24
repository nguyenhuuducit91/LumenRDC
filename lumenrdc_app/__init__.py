"""LumenRDC — trình kết nối máy tính từ xa (RDP) cho Linux.

Giao diện GTK: hộp thoại nhỏ với ô Computer/User, bấm "Show Options" mở ra năm
tab General / Display / Local Resources / Experience / Advanced. Giao thức do
FreeRDP đảm nhiệm; phần này lo giao diện, file cấu hình và thông tin đăng nhập.

Cấu trúc:

  rdpfile   đọc/ghi file .rdp, giữ đúng định dạng để dùng chung được
  settings  model cấu hình, ánh xạ 1-1 với khoá trong .rdp
  freerdp   dò binary FreeRDP và dịch Settings sang tham số dòng lệnh
  creds     lưu mật khẩu vào keyring của desktop (libsecret)
  certs     lấy vân tay chứng chỉ máy chủ và ghi nhớ máy đã tin cậy
  session   chạy và theo dõi tiến trình FreeRDP
  ui        giao diện GTK3
"""

__version__ = "1.0.0"
APP_ID = "io.github.nguyenhuuducit91.LumenRDC"
APP_BRAND = "LumenRDC"
APP_NAME = "LumenRDC"
GITHUB_URL = "https://github.com/nguyenhuuducit91/LumenRDC"

# WM_CLASS phải giống nhau ở cửa sổ GTK của ta và cờ /wm-class truyền cho
# FreeRDP, nếu không dock tách chúng thành hai biểu tượng riêng. Cũng phải khớp
# StartupWMClass trong file .desktop.
WM_CLASS = "lumenrdc"

# Tên cũ, còn dùng để đọc dữ liệu của bản trước khi đổi tên (xem config.py và
# creds.py). Bỏ được khi không còn ai chạy bản 0.x nữa.
LEGACY_ID = "com.vietis.mstsc"
LEGACY_NAME = "mstsc"


def env(name: str, default: str = "") -> str:
    """Đọc biến môi trường của app: ``LUMENRDC_<name>``, lùi về ``MSTSC_<name>``.

    Bản 0.x đặt tên biến theo tiền tố MSTSC_; script và tài liệu của người dùng
    có thể vẫn dùng, nên vẫn nhận — chỉ là không quảng cáo nữa.
    """
    import os

    value = os.environ.get(f"LUMENRDC_{name}")
    if value is None:
        value = os.environ.get(f"MSTSC_{name}")
    return default if value is None else value
