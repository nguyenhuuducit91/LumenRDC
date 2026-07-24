# mstsc cho Linux

Bản dựng lại **Remote Desktop Connection** (`mstsc.exe`) của Windows để chạy trên
Linux. Giao diện bám sát mstsc trên Windows 11 — hộp thoại nhỏ với ô *Computer*
và *User name*, bấm **Show Options** mở ra năm tab General / Display / Local
Resources / Experience / Advanced. Chuỗi hiển thị dùng tiếng Anh nguyên văn của
mstsc. Việc kết nối do FreeRDP đảm nhiệm.

File `.rdp` đọc và ghi đúng định dạng của Microsoft, nên dùng chung được với
mstsc trên Windows theo cả hai chiều.

Mỗi máy còn được nhớ thành một hồ sơ riêng: chọn lại máy trong ô *Computer* là
tự điền lại tên đăng nhập, mật khẩu (từ keyring) và toàn bộ thiết lập của lần
kết nối trước với chính máy đó.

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

### Biến môi trường

| Biến | Tác dụng |
|---|---|
| `MSTSC_FREERDP` | Đường dẫn binary FreeRDP muốn dùng, bỏ qua bước tự dò |
| `MSTSC_NATIVE_THEME=1` | Giữ giao diện GTK gốc, không nạp `style.css` ép metric Windows |
| `MSTSC_DARK=1` | Dùng biến thể tối. Mặc định là **giao diện sáng giống Windows** — kể cả khi theme GTK của hệ thống đang tối, ứng dụng tự ép bản sáng cho riêng tiến trình của mình |
| `MSTSC_EMBED=0` | Tắt chế độ nhúng. Mặc định **bật**: phiên nằm trong cửa sổ của app kèm thanh kết nối do app tự vẽ (font và màu khớp phần còn lại). Tắt đi thì FreeRDP mở cửa sổ riêng và dùng floatbar của nó. Cần X11/XWayland; tự lùi về cửa sổ rời nếu không lấy được XID |

## Chạy

```sh
./mstsc                       # chạy thẳng từ thư mục mã nguồn
./mstsc connection.rdp        # mở file rồi kết nối luôn
./mstsc /v:pc.fabrikam.com    # kết nối thẳng tới một máy
./mstsc /edit connection.rdp  # chỉ mở ra sửa, không kết nối
```

`python3 -m mstsc_app …` cũng cho kết quả y hệt; script `mstsc` chỉ lo tìm gói
rồi đặt `PYTHONPATH`.

Gọi từ terminal thì lệnh tự tách ra chạy nền — trả dấu nhắc lại ngay và đóng
terminal cũng không kéo theo ứng dụng, giống Windows + R. Gọi từ menu hay
Alt+F2 (stdout không phải tty) thì vẫn chạy tiền cảnh như cũ để GNOME theo dõi
được lúc khởi động. `--help`, `--version` không bao giờ tách, kẻo mất phần cần
đọc. Muốn giữ ở tiền cảnh — xem log, hay chạy trong script cần đợi kết quả —
thì đặt `MSTSC_NO_DETACH=1`.

## Cài đặt

Hai cách: script cho một người dùng, hoặc gói `.deb` cho cả máy.

### Cách 1 — script vào `~/.local` (không cần sudo)

```sh
./packaging/install.sh              # cài vào ~/.local
./packaging/install.sh --no-deps    # không tự cài FreeRDP, chỉ cảnh báo
./packaging/install.sh --no-alias   # không đụng vào ~/.bashrc, ~/.zshrc
./packaging/install.sh --uninstall  # gỡ ra
```

Bản thân ứng dụng cài vào `~/.local` nên không cần sudo. Riêng khi máy chưa có
FreeRDP, script gọi `sudo apt install freerdp3-x11` (thử tiếp `freerdp2-x11`,
`freerdp-x11` nếu bản phát hành đặt tên khác) và có thể hỏi mật khẩu; máy đã có
sẵn binary FreeRDP thì bước này bỏ qua. Muốn tự cài lấy thì thêm `--no-deps`.

Cài xong thì gõ `mstsc` ở đâu cũng chạy, ứng dụng hiện trong Activities với
tên *Remote Desktop Connection*, và **nhấn đúp một file `.rdp` sẽ mở bằng ứng
dụng này**.

| Đường dẫn | Nội dung |
|---|---|
| `~/.local/bin/mstsc` | launcher |
| `~/.local/share/mstsc/mstsc_app/` | mã nguồn |
| `~/.local/share/applications/com.vietis.mstsc.desktop` | mục trong menu |
| `~/.local/share/icons/hicolor/scalable/…` | biểu tượng ứng dụng và biểu tượng file `.rdp` |
| `~/.local/share/mime/packages/com.vietis.mstsc.xml` | kiểu MIME `application/x-rdp` |

Script còn thêm `alias mstsc` vào `~/.bashrc` và `~/.zshrc` (kẹp giữa hai dòng
đánh dấu `# >>> mstsc alias >>>`), để `~/.local/bin` không nằm trong `PATH` thì
gõ `mstsc` vẫn chạy. `--uninstall` cắt lại đúng khối đó.

### Cách 2 — gói `.deb` cho cả máy

```sh
./packaging/build-deb.sh            # ra dist/mstsc_<ver>-1_all.deb
./packaging/build-deb.sh --install  # dựng xong cài luôn
sudo apt install ./dist/mstsc_0.1.0-1_all.deb
sudo apt remove mstsc               # gỡ
```

Gói làm đúng những việc `install.sh` làm, chỉ khác chỗ đặt file (`/usr` thay vì
`~/.local`) và cách lo phụ thuộc — FreeRDP, GTK, Python khai trong `Depends` để
apt tự kéo về, menu/MIME/biểu tượng do dpkg trigger cập nhật. Không cần alias vì
`/usr/bin` vốn đã nằm trong `PATH`. Dựng gói chỉ cần `dpkg-deb` (gói `dpkg`),
không cần debhelper.

| Đường dẫn | Nội dung |
|---|---|
| `/usr/bin/mstsc` | launcher |
| `/usr/share/mstsc/mstsc_app/` | mã nguồn |
| `/usr/share/applications/com.vietis.mstsc.desktop` | mục trong menu |
| `/usr/share/icons/hicolor/scalable/…` | biểu tượng ứng dụng và biểu tượng file `.rdp` |
| `/usr/share/mime/packages/com.vietis.mstsc.xml` | kiểu MIME `application/x-rdp` |

Một khác biệt: `install.sh` gọi `xdg-mime default` để nhấn đúp `.rdp` là mở
bằng ứng dụng này, còn gói `.deb` cài chung cho mọi người dùng nên không đặt hộ
lựa chọn riêng của từng người — lần đầu có thể phải *Open With* một lần, hoặc
tự chạy `xdg-mime default com.vietis.mstsc.desktop application/x-rdp`.

Ubuntu chưa có sẵn `application/x-rdp`: gói của Remmina nhận `*.rdp` là
`application/x-remmina`. Bản khai báo của ta dùng weight 80 (Remmina là 50) nên
`.rdp` đổi sang `application/x-rdp` cho cả máy — Remmina vẫn mở được file `.rdp`
bằng menu *Open With*, chỉ không còn là ứng dụng mặc định. Chạy `--uninstall` là
mọi thứ trở lại như cũ.

File `.rdp` do mstsc ghi là UTF-16LE nên bộ đoán kiểu chỉ cần phần mở rộng, còn
file `.rdp` dạng UTF-8 là text thuần nên phải có thêm quy tắc *magic* (bắt
`screen mode id:i:` / `full address:s:`) mới không bị nhận nhầm — cả hai đã có
trong `packaging/com.vietis.mstsc.xml`.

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
| `~/.config/mstsc/profiles/<máy>.rdp` | hồ sơ theo từng máy: tên đăng nhập và toàn bộ thiết lập |
| `~/Documents/Default.rdp` | cấu hình của lần kết nối gần nhất |
| keyring của desktop | mật khẩu, khoá theo `server`/`user`/`domain` |

## Cấu trúc mã nguồn

```
mstsc           launcher, chạy được cả trong repo lẫn sau khi cài
mstsc_app/
  rdpfile.py    đọc/ghi .rdp, giữ nguyên định dạng và khoá lạ
  settings.py   model cấu hình, ánh xạ 1-1 với khoá trong .rdp
  freerdp.py    dò binary FreeRDP, dịch Settings sang tham số dòng lệnh
  creds.py      mật khẩu trong keyring
  certs.py      lấy chứng chỉ máy chủ RDP, kho máy đã tin cậy
  session.py    chạy và theo dõi tiến trình FreeRDP
  config.py     thư mục cấu hình, danh sách MRU
  profiles.py   hồ sơ theo từng máy, chọn máy là tự điền lại
  cli.py        tham số dòng lệnh kiểu mstsc
  ui/
    app.py         Gtk.Application, dựng Settings ban đầu, nạp style.css
    main_window.py cửa sổ chính và luồng kết nối
    dialogs.py     âm thanh, thiết bị, gateway, đăng nhập, chứng chỉ
    embed.py       nhúng phiên: Gtk.Socket + thanh kết nối kiểu mstsc
    common.py      tiện ích layout kiểu hộp thoại Windows
    style.css      ép metric/màu giống Windows 11 (tắt bằng MSTSC_NATIVE_THEME)
    tabs/          năm tab của mstsc, cộng tab About
    assets/        mã QR ủng hộ hiện trong tab About
packaging/      .desktop, kiểu MIME, biểu tượng, install.sh, build-deb.sh
  deb/          control, script maintainer của gói .deb
tests/          test tự động
```

`Settings` là nguồn sự thật duy nhất. Mỗi tab có `load(settings)` và
`store(settings)`; cửa sổ chính gọi `store` trước khi Kết nối hoặc Lưu, nên
model luôn khớp những gì người dùng thấy. `settings.py` giữ nguyên chuỗi tiếng
Anh gốc của mstsc để mô tả format `.rdp`; bản dịch hiển thị nằm ở lớp UI.

Tab **About** không thuộc mstsc gốc: nó dựng lại hộp thoại About của RichNote
(cùng tác giả) nhưng là một tab chứ không phải popup — dải đầu gradient, chip
tính năng, khối liên hệ bấm được, khối ủng hộ hai mã QR. Tab này chỉ để đọc nên
`load`/`store` là hàm rỗng, giữ cho vòng lặp duyệt tab của cửa sổ chính không
phải biết ngoại lệ nào.

## Test

```sh
python3 -m unittest discover -s tests -t .
```

Bốn nhóm:

- **round-trip `.rdp`** — đọc file kiểu Windows ở mọi encoding, ghi lại ra
  UTF-16LE+BOM/CRLF đúng thứ tự khoá của mstsc, không mất khoá nào kể cả blob
  `password 51`.
- **ánh xạ tham số** — mỗi setting sinh đúng cờ FreeRDP nào; kèm một lớp test
  đưa argv sinh ra cho chính `xfreerdp3` trên máy phân tích để bắt cờ sai cú
  pháp (tự bỏ qua nếu chưa cài FreeRDP).
- **mật khẩu** — chạy một binary FreeRDP giả rồi đọc `/proc/<pid>/cmdline` để
  chắc chắn mật khẩu không lọt ra dòng lệnh, ở cả nhánh FreeRDP 3 lẫn FreeRDP 2.
- **dòng lệnh** — cú pháp `/v: /f /w: /h: /admin …` và thứ tự ưu tiên so với
  giá trị đọc từ file.

Phần còn lại phải thử với máy Windows thật: đăng nhập NLA, clipboard hai chiều,
redirect ổ đĩa, âm thanh, nhiều màn hình, tự kết nối lại khi rớt mạng.

## Những chỗ chưa làm

- Chuyển tiếp **camera** (`camerastoredirect`) và **`/restrictedAdmin`** giờ
  được dò khả năng lúc chạy: nếu bản FreeRDP đang cài có cờ `/camera` /
  `/restricted-admin` thì ứng dụng phát cờ tương ứng, còn không thì giữ nguyên
  giá trị trong `.rdp` (round-trip) và **vô hiệu hoá ô tương ứng trong UI kèm
  giải thích** thay vì cho bấm rồi lặng lẽ không tác dụng. Xem
  `freerdp.supports()`.
- Chuyển tiếp **vị trí** (`redirectlocation`) và **thiết bị POS**
  (`redirectposdevices`) vẫn chỉ đọc/ghi trong `.rdp`, chưa có ô riêng trong UI
  nên không có nút "bấm được nhưng vô tác dụng"; FreeRDP chưa có cờ ổn định để
  nối.
- Chưa nhúng phiên vào cửa sổ ứng dụng: FreeRDP mở cửa sổ riêng, có thanh kết
  nối của chính nó. `freerdp.build_args` đã sẵn tham số `parent_window` cho việc
  này.
