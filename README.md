# mstsc cho Linux

Bản dựng lại **Remote Desktop Connection** (`mstsc.exe`) của Windows để chạy trên
Linux. Giao diện bám sát mstsc trên Windows 11 — hộp thoại nhỏ với ô *Máy tính*
và *Tên đăng nhập*, bấm **Hiện tuỳ chọn** mở ra năm tab General / Display /
Local Resources / Experience / Advanced. Việc kết nối do FreeRDP đảm nhiệm.

File `.rdp` đọc và ghi đúng định dạng của Microsoft, nên dùng chung được với
mstsc trên Windows theo cả hai chiều.

## Yêu cầu

| Thành phần | Ghi chú |
|---|---|
| Python 3.10 trở lên | dùng cú pháp `str \| None` |
| PyGObject + GTK 3 | `sudo apt install python3-gi gir1.2-gtk-3.0` |
| FreeRDP | `sudo apt install freerdp3-x11` (Ubuntu 24.04 trở lên) hoặc `freerdp2-x11` |
| libsecret *(tuỳ chọn)* | `sudo apt install gir1.2-secret-1` — để lưu mật khẩu vào keyring |
| python3-cryptography *(tuỳ chọn)* | hiển thị chi tiết chứng chỉ; thiếu thì lùi về lệnh `openssl` |

Ứng dụng tự dò binary FreeRDP theo thứ tự `xfreerdp3`, `xfreerdp`,
`sdl-freerdp3`, `sdl-freerdp`, `wlfreerdp3`, `wlfreerdp`. Client X11 được ưu
tiên vì chỉ nó hỗ trợ `/parent-window`, và nó chạy tốt trên Wayland qua
XWayland. Muốn chỉ định binary khác thì đặt biến môi trường `MSTSC_FREERDP`.

## Chạy

```sh
python3 -m mstsc_app                      # mở hộp thoại như mstsc không tham số
python3 -m mstsc_app connection.rdp       # mở file rồi kết nối luôn
python3 -m mstsc_app /v:pc.fabrikam.com   # kết nối thẳng tới một máy
python3 -m mstsc_app /edit connection.rdp # chỉ mở ra sửa, không kết nối
```

### Tham số dòng lệnh

Dùng cú pháp `/` của mstsc, không phải `-` của GNU:

| Tham số | Ý nghĩa |
|---|---|
| `<file kết nối>` | file `.rdp` cần mở |
| `/v:<máy chủ[:cổng]>` | máy tính cần kết nối |
| `/f` | mở phiên ở chế độ toàn màn hình |
| `/w:<rộng>` `/h:<cao>` | kích thước cửa sổ phiên, phải đi cùng nhau |
| `/span` | trải phiên qua nhiều màn hình xếp ngang |
| `/multimon` | dùng toàn bộ màn hình cho phiên |
| `/admin` | kết nối tới phiên quản trị của máy chủ |
| `/prompt` | luôn hỏi lại thông tin đăng nhập |
| `/public` | chế độ công cộng: không đụng tới keyring lẫn lịch sử |
| `/edit <file>` | mở file để sửa, không kết nối |
| `/?` `--help` `--version` | trợ giúp và phiên bản |

Chỉ định file hoặc `/v:` thì ứng dụng kết nối ngay khi khởi động, đúng như mstsc.

## Tương thích file .rdp

- Đọc được cả UTF-16LE, UTF-16BE và UTF-8, có BOM hay không đều được.
- Ghi ra UTF-16LE kèm BOM, xuống dòng CRLF, thứ tự khoá y hệt lúc mstsc bấm
  *Save As* — diff giữa file ta ghi và file Windows ghi sạch sẽ.
- **Mọi khoá không nhận diện được đều giữ nguyên.** Mở một file do Windows sinh
  ra, sửa vài thứ rồi lưu lại thì không mất dữ liệu nào.
- Khoá `password 51` là blob DPAPI của Windows: chỉ máy Windows sinh ra nó mới
  giải được. Ứng dụng không đọc, không ghi, chỉ giữ nguyên khi round-trip.

Cấu hình lần kết nối gần nhất được ghi vào `Documents/Default.rdp` giống mstsc.

## Bảo mật

**Mật khẩu không bao giờ xuất hiện trên dòng lệnh.** Mọi tham số đều đọc được
qua `/proc/<pid>/cmdline`, nên với FreeRDP 3 toàn bộ tham số đi qua
`/args-from:stdin`, còn FreeRDP 2 thì riêng mật khẩu đi qua `/from-stdin`.

**Chứng chỉ máy chủ được kiểm tra trước khi gửi thông tin đăng nhập.** Ứng dụng
tự mở TCP tới cổng RDP, gửi X.224 Connection Request xin lớp bảo mật TLS rồi bắt
tay TLS ngay trên socket đó (MS-RDPBCGR mục 1.3.1.1) để xem chứng chỉ. Nếu có gì
đáng ngờ — tự ký, hết hạn, tên không khớp — hộp thoại cảnh báo hiện lên *trước*
khi hỏi mật khẩu, có ô "không hỏi lại khi kết nối tới máy tính này". Vân tay
SHA-256 đã được người dùng nhìn thấy sau đó truyền xuống FreeRDP qua
`/cert:fingerprint`, nên phiên thật vẫn kiểm tra đúng chứng chỉ đó.

Mật khẩu lưu vào keyring của desktop qua libsecret (gnome-keyring, kwallet…),
tương đương chỗ Windows dùng Credential Manager. Không có keyring thì ứng dụng
vẫn chạy, chỉ là không nhớ mật khẩu giữa các lần.

## File ứng dụng ghi ra

| Đường dẫn | Nội dung |
|---|---|
| `~/.config/mstsc/known_hosts` | vân tay SHA-256 của các máy chủ đã tin cậy |
| `~/.config/mstsc/recent` | danh sách máy đã kết nối, tối đa 10 |
| `~/Documents/Default.rdp` | cấu hình của lần kết nối gần nhất |
| keyring của desktop | mật khẩu, khoá theo `server`/`user`/`domain` |

## Cấu trúc mã nguồn

```
mstsc_app/
  rdpfile.py    đọc/ghi .rdp, giữ nguyên định dạng và khoá lạ
  settings.py   model cấu hình, ánh xạ 1-1 với khoá trong .rdp
  freerdp.py    dò binary FreeRDP, dịch Settings sang tham số dòng lệnh
  creds.py      mật khẩu trong keyring
  certs.py      lấy chứng chỉ máy chủ RDP, kho máy đã tin cậy
  session.py    chạy và theo dõi tiến trình FreeRDP
  config.py     thư mục cấu hình, danh sách MRU
  cli.py        tham số dòng lệnh kiểu mstsc
  ui/
    app.py         Gtk.Application, dựng Settings ban đầu
    main_window.py cửa sổ chính và luồng kết nối
    dialogs.py     âm thanh, thiết bị, gateway, đăng nhập, chứng chỉ
    common.py      tiện ích layout kiểu hộp thoại Windows
    tabs/          năm tab
```

`Settings` là nguồn sự thật duy nhất. Mỗi tab có `load(settings)` và
`store(settings)`; cửa sổ chính gọi `store` trước khi Kết nối hoặc Lưu, nên
model luôn khớp những gì người dùng thấy. `settings.py` giữ nguyên chuỗi tiếng
Anh gốc của mstsc để mô tả format `.rdp`; bản dịch hiển thị nằm ở lớp UI.

## Những chỗ chưa làm

- `/restrictedAdmin` nhận cho khỏi báo lỗi nhưng không có tác dụng — FreeRDP
  không có tuỳ chọn tương ứng.
- Chuyển tiếp vị trí và thiết bị POS đọc/ghi được trong `.rdp` nhưng chưa dịch
  sang tham số FreeRDP.
- Chưa nhúng phiên vào cửa sổ ứng dụng: FreeRDP mở cửa sổ riêng, có thanh kết
  nối của chính nó. `freerdp.build_args` đã sẵn tham số `parent_window` cho việc
  này.
- Chưa có file `.desktop` và script cài đặt.
