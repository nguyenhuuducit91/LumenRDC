# Plan Phase 5 — thu hẹp nốt khoảng cách với mstsc.exe

Nối tiếp [plan.md](plan.md). Phase 1–3 đã xong, Phase 4 (nhúng phiên) mới ở mức
thử nghiệm. Tài liệu này liệt kê **đúng những gì còn khác mstsc**, xếp theo giá
trị mang lại, kèm tiêu chí nghiệm thu để biết khi nào coi là xong.

Nguyên tắc giữ nguyên từ plan gốc: FreeRDP là engine, ta chỉ làm phần vỏ —
giao diện, file `.rdp`, credential, trải nghiệm phiên.

---

## Đã xong trong đợt này (mốc để so sánh)

| Việc | Ghi chú |
|---|---|
| Chuỗi hiển thị tiếng Anh | Toàn bộ GUI + CLI + thông báo lỗi, dùng nguyên văn mstsc chỗ nào có |
| "Use all my monitors" bật sẵn | `DEFAULTS` trong `settings.py`; file `.rdp` đã lưu vẫn thắng |
| Nút thả xuống ô Computer | `combobox button.combo` không còn lĩnh `min-width: 75px` của nút thường |
| Thanh kết nối kiểu mstsc | `ui/embed.py::ConnectionBar` — ghim / tên máy / thu nhỏ / phóng to / đóng, font khớp phần còn lại |
| Hồ sơ theo máy | `profiles.py` — mỗi máy một `.rdp` trong `~/.config/mstsc/profiles`, chọn máy trong danh sách là tự điền lại |
| `certs.fetch` không rò lỗi socket | Reset/timeout khi thoả thuận bảo mật giờ ra `CertError` có câu chữ tử tế |
| `__pycache__` khỏi git | `git rm -r --cached` — `.gitignore` không tự gỡ file đã bị theo dõi |

---

## Mốc 1 — Phiên nhúng thành mặc định (giá trị cao nhất)

Đây là thứ tạo cảm giác "đúng mstsc" rõ nhất: phiên nằm trong cửa sổ của app,
thanh kết nối của ta. **Đã bật mặc định** (tắt bằng `MSTSC_EMBED=0`) vì floatbar
do FreeRDP vẽ không style được từ phía ta — sai font, sai màu, và với
`show:fullscreen` thì bấm restore là mất luôn đường quay lại toàn màn hình.

- **1.1** ✅ Thanh là **một cửa sổ riêng nổi bên trên** (`ConnectionBarWindow`),
  không nằm chung toplevel với `Gtk.Socket`. Bắt buộc phải vậy: cửa sổ X11 của
  FreeRDP luôn vẽ đè widget GTK cùng cửa sổ, nên thanh nằm chung sẽ bị phủ và
  nút chỉ bấm được lần đầu. Bỏ ghim thì thanh trượt lên còn một vạch, rê chuột
  vào là trượt xuống.
- **1.2** ✅ Toàn màn hình: nút giữa + F11 + Ctrl+Alt+Break, trạng thái đọc từ
  `window-state-event` nên không lệch khi WM tự đổi.
- **1.3** ⛔ Còn phải đo hiệu năng và HiDPI dưới XWayland so với cửa sổ rời —
  nhúng đã là mặc định nên đây là việc kiểm chứng ngược lại. Chặn: phải có
  phiên thật mới đo được.
- **1.4** ⏸ Nhiều phiên trong tab: `Gtk.Notebook` các `SessionView`, mỗi tab một
  `Session`. Đây là chỗ ta **hơn** mstsc, nhưng chỉ làm sau khi 1.1–1.3 ổn —
  mà 1.3 đang chặn, nên chưa động vào.

**Nghiệm thu:** kết nối tới máy Windows thật, phiên hiện trong cửa sổ app, ghim
/ bỏ ghim / phóng to / thu nhỏ / đóng đều đúng; đóng tab không giết phiên khác.

---

## Mốc 2 — Hồ sơ kết nối: phần giao diện còn thiếu ✅

`profiles.py` đã lưu và tự điền, nhưng chưa có chỗ nào để **quản lý**.

- **2.1** ✅ "Delete saved credentials" xoá keyring xong hỏi tiếp có xoá hồ sơ
  của máy đó không (`MainWindow.forget_profile`). Hỏi riêng chứ không xoá kèm:
  hồ sơ còn giữ độ phân giải / thiết bị chuyển tiếp, mất mật khẩu không có
  nghĩa là muốn mất luôn mấy thứ đó.
- **2.2** ✅ Chuột phải vào ô Computer có thêm "Remove from the list"
  (`config.remove_recent` + xoá hồ sơ + xoá mật khẩu, có hỏi). Nối vào menu sẵn
  có bằng tín hiệu `populate-popup` nên Cut/Copy/Paste vẫn còn nguyên.
- **2.3** ✅ Máy đã có hồ sơ hiện **chữ đậm** trong danh sách thả xuống. Phải
  đổi `Gtk.ComboBoxText` (một cột text) sang `Gtk.ComboBox` model hai cột: cột
  0 là địa chỉ thật đổ vào ô nhập, cột 1 là markup để vẽ — markup mà lọt vào ô
  nhập thì người dùng nhìn thấy cả thẻ `<b>`.
- **2.4** ✅ Cùng menu đó có "Export settings to an .rdp file...": nạp hồ sơ
  lên giao diện rồi mở Save As, nên thấy đúng thứ sắp ghi ra.

**Nghiệm thu:** ✅ `tests/test_phase5.py::RecentListTest` và `ProfileListTest`
canh đúng hai điều kiện — xoá khỏi danh sách thì không quay lại, và xoá hồ sơ
không đụng lịch sử của máy khác.

---

## Mốc 3 — Những hộp thoại mstsc có mà ta chưa có

- **3.1** ✅ "Use a different account" nằm dưới ô Remember me: xoá trắng hai ô
  rồi đưa con trỏ về ô tên đăng nhập, đồng thời bỏ tick Remember me — mật khẩu
  đã lưu là của tài khoản cũ. Chỉ hiện khi đang có sẵn một tài khoản.
- **3.2** ✅ Mã thoát 134 (`freerdp.EXIT_AUTH_FAILED`) không đi ra màn hình lỗi
  chung nữa mà quay lại hộp thoại credential kèm dòng đỏ "The credentials did
  not work", tối đa `MAX_AUTH_ATTEMPTS = 3` lượt tính cả lần đầu. Mật khẩu sai
  bị xoá khỏi keyring, kẻo lần sau lại tự điền đúng cái sai ấy. Vân tay chứng
  chỉ đã duyệt được giữ lại nên không phải hỏi tin chứng chỉ lần nữa.
- **3.3** ✅ `gatewaycredentialssource` thành combo "Logon method" trong
  GatewayDialog (NTLM / smart card / chọn sau). FreeRDP chỉ đi được nhánh mật
  khẩu, nhưng khoá vẫn round-trip đúng để file mang sang Windows không mất
  thiết lập.
- **3.4** ⛔ RemoteApp: cần một máy chủ có RemoteApp thật để thử `/app:`. Xem
  phần **Chặn** ở Mốc 5.

**Nghiệm thu:** ⏳ luồng ba lần đã dựng và có test cho phần logic
(`AuthRetryTest`), nhưng "nhập sai mật khẩu ba lần" thì phải có máy đích thật
mới diễn được.

---

## Mốc 4 — Giống về mặt thị giác

- **4.1** ✅ `install.sh` có `--fonts` / `--no-fonts`, mặc định hỏi khi đang
  ngồi ở terminal (không có tty thì coi như không, cài đặt không được treo chờ
  gõ phím). ⚠️ Ubuntu 26.04 **không đóng gói** `fonts-selawik` nữa — script dò
  bằng `apt-cache show`, không có thì chỉ mách đường tải bản MIT ở
  `github.com/microsoft/Selawik` chứ không tự tải file về máy người dùng.
- **4.2** ⏳ Đã có sẵn cách chụp (`Gtk.OffscreenWindow` → pixbuf → PNG, không
  cần Xvfb hay công cụ ngoài) và đang dùng để soi từng thay đổi. Còn thiếu vế
  kia: **ảnh mstsc gốc trên Windows** để đặt cạnh so.
- **4.3** ✅ Rà bằng cách duyệt cây widget thật rồi đối chiếu với nhãn tab và
  ba nút luôn hiện (Show Options / Connect / Help). Tìm ra **6 chỗ đụng**, đã
  đổi hết; nay không tab nào còn phím tắt trùng nhau hay trùng nhãn tab:

  | Trước | Sau | Vì |
  |---|---|---|
  | `A_llow me to save credentials` | `Allo_w …` | `l` = tab Local Resources |
  | `_Delete saved credentials` | `Delete _saved …` | `d` = tab Display |
  | `Save _As...` | `Sav_e As...` | `a` = tab Advanced |
  | `_Open...` | `O_pen...` | `o` = Show Options |
  | `Use _all my monitors…` | `Use all my _monitors…` | `a` = tab Advanced |
  | `_Display the connection bar…` | `Display the _connection bar…` | `d` = tab Display |

- **4.4** ✅ **Chốt ngược lại: bỏ hẳn biến thể tối, luôn dùng bảng màu sáng.**
  Bản bám theo desktop có làm rồi nhưng đã gỡ — mstsc trên Windows không có
  dark mode, giữ thêm một nhánh màu nghĩa là mọi thay đổi giao diện về sau đều
  phải kiểm hai lần. Cụ thể:
  - `common.prefers_dark()` và `MSTSC_DARK` không còn; `apply_theme_class()`
    chỉ gắn lớp `mstsc`.
  - `app._force_light_theme()` ép `gtk-application-prefer-dark-theme = False`
    và cắt hậu tố `-dark` khỏi tên theme, cho **riêng tiến trình này** — nếu
    không thì popup combo, tree, thanh cuộn lấy màu tối của theme trong khi
    phần ta tự tô vẫn sáng.
  - ~120 dòng rule `window.mstsc.dark` đã xoá khỏi `style.css`.
  - Ai muốn giao diện tối thì `MSTSC_NATIVE_THEME=1`: bỏ luôn CSS kiểu Windows
    và để theme GTK của desktop tự lo.

---

## Mốc 5 — Phần chưa kiểm chứng thật

Còn nợ từ plan gốc, nay đã có FreeRDP trên máy nên chạy được:

| # | Việc | Cách kiểm |
|---|---|---|
| 5.1 | Clipboard hai chiều | Copy văn bản và ảnh cả hai chiều |
| 5.2 | Redirect ổ đĩa | Chọn `~`, kiểm tra thấy trong Explorer của phiên |
| 5.3 | Âm thanh | Phát nhạc trong phiên, nghe ở máy này; và ngược lại với micro |
| 5.4 | Multi-monitor | Hai màn hình, `use multimon` bật |
| 5.5 | Auto-reconnect | Rút mạng vài giây rồi cắm lại |
| 5.6 | Credential trong keyring | `secret-tool search` sau khi tick Remember me |

**Chặn:** cần một máy Windows bật Remote Desktop mà máy này vào được. Lần thử
gần nhất (192.168.4.105) chỉ mở cổng 3389 nhưng cắt kết nối ngay khi thoả thuận
bảo mật — nhiều khả năng là port-forward tới máy đang tắt, không phải máy đích.

---

## Mốc 6 — Đóng gói và phân phối

- **6.1** ✅ `packaging/build-deb.sh` + `packaging/deb/` dựng
  `mstsc_<ver>-1_all.deb` bằng `dpkg-deb`, không cần debhelper. FreeRDP / GTK /
  Python khai trong `Depends` để apt lo; menu, MIME, biểu tượng do dpkg trigger
  cập nhật. Không cần alias vì `/usr/bin` vốn nằm trong PATH.
- **6.2** ✅ Hai action: **New connection** (`Exec=@EXEC@`) và **Open a
  connection file...** (`Exec=@EXEC@ /open`, cờ `/open` mới trong `cli.py`).
  ⚠️ **Danh sách máy gần đây thì không làm**: `.desktop` là file tĩnh, muốn có
  action cho từng máy thì app phải ghi đè lại file `.desktop` mỗi lần kết nối —
  bản `.deb` cài vào `/usr/share` (không ghi được), còn ghi bản riêng vào
  `~/.local/share/applications` thì nó che bản hệ thống và giữ luôn đường dẫn
  `Exec` cũ sau khi nâng cấp. Đổi lại được ít mà hỏng thì khó lần, nên dừng ở
  hai action tĩnh.
- **6.3** ✅ `install.sh` dò binary FreeRDP rồi đọc `--version`: bản ≥ 3 báo
  đang dùng `/args-from:stdin`, bản 2 báo đi nhánh `/from-stdin` (vẫn kín, chỉ
  cũ hơn), bản < 2 thì cảnh báo là quá cũ. Không chặn cài — `freerdp.py` tự
  chọn nhánh lúc chạy.

---

## Thứ tự đề xuất

Mốc 5 trước (chỉ cần một máy đích, không viết code) → Mốc 1 → Mốc 3 → Mốc 2 →
Mốc 4 → Mốc 6.

Lý do: cho tới khi kiểm chứng được clipboard/ổ đĩa/âm thanh trên máy thật, mọi
việc thêm giao diện đều là xây trên phần chưa được xác nhận là chạy đúng.

---

## Tình trạng sau đợt chạy plan này

| Mốc | Trạng thái |
|---|---|
| 1 — Phiên nhúng mặc định | 1.1, 1.2 xong từ trước. **1.3 chặn** (phải đo trên phiên thật), **1.4 hoãn** — chính plan này ghi "chỉ làm sau khi 1.1–1.3 ổn" |
| 2 — Quản lý hồ sơ | ✅ xong cả 4 việc |
| 3 — Hộp thoại còn thiếu | ✅ 3.1–3.3; **3.4 chặn** (cần RemoteApp thật) |
| 4 — Giống về thị giác | ✅ 4.1, 4.3, 4.4; **4.2 nửa vời** — có cách chụp, thiếu ảnh mstsc gốc để so |
| 5 — Kiểm chứng thật | ⛔ **chặn hết** — chưa có máy Windows nào vào được |
| 6 — Đóng gói | ✅ 6.1, 6.3, và 6.2 ở mức hai action tĩnh |

**Việc còn lại đều nằm sau đúng một thứ:** một máy Windows bật Remote Desktop
mà máy này vào được. Có nó thì làm được liền Mốc 5 (6 mục), 1.3, 3.4, và diễn
được nghiệm thu của Mốc 3.

Việc không bị chặn còn lại: **1.4** (nhiều phiên trong tab) và **4.2** (bộ ảnh
mstsc gốc trên Windows để đặt cạnh).
