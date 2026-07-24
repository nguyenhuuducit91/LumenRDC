"""mstsc cho Linux — bản dựng lại Remote Desktop Connection của Windows.

Giao diện bám sát mstsc.exe (Windows 11): hộp thoại nhỏ với ô Computer/User
và nút "Show Options" mở ra năm tab General / Display / Local Resources /
Experience / Advanced. Việc kết nối do FreeRDP đảm nhiệm.

Cấu trúc:

  rdpfile   đọc/ghi file .rdp giữ nguyên định dạng của Microsoft
  settings  model cấu hình, ánh xạ 1-1 với khoá trong .rdp
  freerdp   dò binary FreeRDP và dịch Settings sang tham số dòng lệnh
  creds     lưu mật khẩu vào keyring của desktop (libsecret)
  certs     lấy vân tay chứng chỉ máy chủ và ghi nhớ máy đã tin cậy
  session   chạy và theo dõi tiến trình FreeRDP
  ui        giao diện GTK3
"""

__version__ = "0.1.0"
APP_ID = "com.vietis.mstsc"
APP_NAME = "Remote Desktop Connection"
