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
- **1.3** ⏳ Còn phải đo hiệu năng và HiDPI dưới XWayland so với cửa sổ rời —
  nhúng đã là mặc định nên đây là việc kiểm chứng ngược lại.
- **1.4** Nhiều phiên trong tab: `Gtk.Notebook` các `SessionView`, mỗi tab một
  `Session`. Đây là chỗ ta **hơn** mstsc, nhưng chỉ làm sau khi 1.1–1.3 ổn.

**Nghiệm thu:** kết nối tới máy Windows thật, phiên hiện trong cửa sổ app, ghim
/ bỏ ghim / phóng to / thu nhỏ / đóng đều đúng; đóng tab không giết phiên khác.

---

## Mốc 2 — Hồ sơ kết nối: phần giao diện còn thiếu

`profiles.py` đã lưu và tự điền, nhưng chưa có chỗ nào để **quản lý**.

- **2.1** Nút "Delete saved credentials" hiện đã xoá keyring; bổ sung xoá luôn
  hồ sơ của máy đó (hỏi xác nhận).
- **2.2** Danh sách máy trong ô thả xuống: thêm mục ngữ cảnh (chuột phải) để
  xoá một máy khỏi lịch sử — tương đương xoá MRU trong registry của Windows.
- **2.3** Ô Computer hiện gộp MRU và hồ sơ; cân nhắc đánh dấu máy đã có hồ sơ
  (ví dụ chữ đậm) để phân biệt "đã từng kết nối" với "đã lưu thiết lập".
- **2.4** Nhập/xuất: nút để xuất một hồ sơ ra `.rdp` bình thường (hiện đã có
  Save As, chỉ cần nối vào danh sách hồ sơ).

**Nghiệm thu:** xoá một máy khỏi danh sách thì lần mở app sau nó không quay lại;
xoá credential không xoá nhầm hồ sơ của máy khác.

---

## Mốc 3 — Những hộp thoại mstsc có mà ta chưa có

- **3.1** "Use a different account" trong hộp thoại credential — mstsc cho đổi
  tài khoản ngay tại chỗ thay vì quay lại tab General.
- **3.2** Hộp thoại credential hiện chỉ hỏi khi thiếu thông tin. mstsc còn hiện
  lại khi đăng nhập sai (mã thoát 134) kèm dòng đỏ "The credentials did not
  work". Hiện ta chỉ báo lỗi rồi thôi → nối `describe_exit(134)` vào vòng hỏi
  lại, tối đa 3 lần như mstsc.
- **3.3** RD Gateway: còn thiếu `gatewaycredentialssource` (password / smart
  card) trong giao diện; hiện chỉ đọc/ghi trong file.
- **3.4** RemoteApp (`remoteapplicationmode`): mstsc không có tab riêng nhưng
  nhận từ file `.rdp`. Ta đã round-trip đúng; cần thử chạy thật một RemoteApp
  và bảo đảm `/app:` sinh ra đúng.

**Nghiệm thu:** nhập sai mật khẩu ba lần cho ra đúng luồng của mstsc, không rơi
vào màn hình lỗi chung.

---

## Mốc 4 — Giống về mặt thị giác

- **4.1** Cài `fonts-selawik` trong `install.sh` (tuỳ chọn, hỏi trước) — Selawik
  là bản MIT khớp metric Segoe UI, sau đó giao diện gần như trùng khít.
- **4.2** Chụp từng tab đặt cạnh ảnh mstsc gốc trên Windows để soi lệch
  (verification #6 trong plan gốc, vẫn chưa làm). Có thể chụp offscreen bằng
  `Gtk.OffscreenWindow` như đã dùng trong đợt này, không cần công cụ ngoài.
- **4.3** Rà lại thứ tự tab-order và phím tắt `Alt+<chữ>` cho khớp mstsc — nhất
  là sau đợt đổi sang tiếng Anh, chữ gạch chân đã đổi chỗ.
- **4.4** Biến thể tối hiện chỉ bật bằng `MSTSC_DARK=1`; cân nhắc bám theo
  `gtk-application-prefer-dark-theme` của hệ thống.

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

- **6.1** Gói `.deb` để cài bằng `apt` thay vì chạy `install.sh`.
- **6.2** Desktop actions trong `.desktop`: "New connection", và danh sách máy
  gần đây hiện ngay khi chuột phải vào biểu tượng trên dock.
- **6.3** `install.sh` hiện tự cài FreeRDP; bổ sung kiểm tra phiên bản tối
  thiểu (FreeRDP 2 thiếu `/args-from:stdin`, phải đi nhánh `/from-stdin`).

---

## Thứ tự đề xuất

Mốc 5 trước (chỉ cần một máy đích, không viết code) → Mốc 1 → Mốc 3 → Mốc 2 →
Mốc 4 → Mốc 6.

Lý do: cho tới khi kiểm chứng được clipboard/ổ đĩa/âm thanh trên máy thật, mọi
việc thêm giao diện đều là xây trên phần chưa được xác nhận là chạy đúng.
