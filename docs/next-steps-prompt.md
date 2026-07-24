# Prompt phát triển tiếp — đưa `mstsc` cho Linux lên mức "giống hệt bản Windows"

> **Cách dùng file này:** đây là bản đặc tả/prompt để giao cho một AI coding agent
> (hoặc chính bạn) tiếp tục phát triển. Dán nguyên phần "Prompt cho agent" bên dưới,
> hoặc làm lần lượt theo các Task đã đánh số. Mỗi Task có tiêu chí *Done* rõ ràng và
> cách kiểm chứng.

---

## Bối cảnh (đọc trước khi làm)

Ứng dụng đã dựng lại **Remote Desktop Connection (`mstsc.exe`)** của Windows chạy trên
Linux, dùng **FreeRDP 3** làm engine RDP. Kiến trúc, quy ước và trạng thái hiện tại
nằm ở [README.md](../README.md) và [docs/plan.md](plan.md) — **phải đọc cả hai trước
khi sửa code**.

Trạng thái hiện tại (tính đến 2026-07-24):

| Phase | Trạng thái |
|---|---|
| 1 — Nền tảng (`rdpfile`/`settings`/`freerdp`/`creds`/`certs`/`session`/`cli`) | ✅ xong |
| 2 — GUI clone (cửa sổ thu gọn ⇄ 5 tab, dialog credential/certificate/gateway/thiết bị) | ✅ xong — **thiếu `style.css` ép metric Windows** |
| 3 — Tích hợp hệ thống (launcher, `.desktop`, icon, MIME, `install.sh`) | ✅ xong |
| 4 — Nhúng phiên vào cửa sổ app | ⏸ **chưa làm** — `freerdp.build_args` đã sẵn tham số `parent_window` |

- **77 test đang PASS** (`python3 -m unittest discover -s tests -t .`). Mọi thay đổi
  phải giữ test xanh và bổ sung test mới cho code mới.
- **Nguyên tắc bất biến:** `Settings` là nguồn sự thật duy nhất; mỗi tab có
  `load(settings)`/`store(settings)`. `.rdp` round-trip không được mất khoá nào
  (kể cả khoá lạ và blob `password 51`). Mật khẩu **không bao giờ** vào `argv`.
- Chuỗi hiển thị trong GUI là **tiếng Việt**; chuỗi mô tả format `.rdp` giữ nguyên
  tiếng Anh gốc của Microsoft.

---

## Mục tiêu tổng

Đưa ứng dụng từ "chạy tốt, rất giống" lên **"người dùng Windows mở ra không phân biệt
được"** và **hoàn thiện các mảng chức năng còn dở**. Ưu tiên theo thứ tự A → E.

---

## Task A — `style.css` ép metric/giao diện giống Windows 11  *(ưu tiên cao nhất, rẻ, tác động thị giác lớn)*

**Vì sao:** đây là khoảng cách "giống" lớn nhất còn lại và không cần server thật để kiểm.

**Việc cần làm:**
1. Tạo `mstsc_app/ui/style.css` và nạp trong `ui/app.py` qua
   `Gtk.CssProvider` + `Gtk.StyleContext.add_provider_for_screen(...)`
   với `STYLE_PROVIDER_PRIORITY_APPLICATION`.
2. Ép các metric theo mstsc trên Windows 11:
   - Font: Segoe UI 9pt-equivalent, fallback `Selawik`/`Noto Sans` (metric-compatible).
   - Màu nền hộp thoại `#F0F0F0` (hoặc theo Windows 11 `#F3F3F3`), viền group-box,
     nhãn "Logon settings"/"Connection settings" in đúng kiểu tiêu đề nhóm.
   - Nút cao ~23px, spacing 6/12px, ô nhập và combo đúng chiều cao.
   - Link "Hiện tuỳ chọn ⌄ / Ẩn tuỳ chọn ⌃" đúng kiểu link xanh của Windows.
3. Cho phép **bật/tắt** theme Windows bằng biến môi trường (vd `MSTSC_NATIVE_THEME=1`
   để giữ giao diện GTK gốc), mặc định bật theme Windows.

**Done khi:** chụp màn hình cửa sổ thu gọn + 5 tab đặt cạnh ảnh mstsc gốc, sai khác
về khoảng cách/kích thước ở mức không đáng kể. Không làm hỏng layout ở cả GTK theme
sáng lẫn tối.

---

## Task B — Hoàn tất verification thủ công còn treo

Trong [docs/plan.md](plan.md) mục "Verification", còn treo:

- **B1 — Kết nối thật tới máy Windows** (NLA, clipboard 2 chiều, redirect ổ `/home`,
  âm thanh, fullscreen + connection bar/floatbar, multi-monitor, auto-reconnect khi
  rớt mạng). *Cần người dùng cung cấp host/user.* Ghi lại kết quả từng mục vào
  `docs/plan.md` bảng tiến độ.
- **B2 — Credential trong keyring:** tick "Ghi nhớ", rồi kiểm bằng
  `secret-tool search` / `seahorse` thấy đúng entry khoá theo `server|domain|username`;
  lần sau kết nối không hỏi lại. Xử lý cả trường hợp không có keyring.
- **B3 — So ảnh chụp từng tab với mstsc gốc** (gắn với Task A).

**Done khi:** cả ba dòng trên chuyển ✅ trong bảng tiến độ, kèm ghi chú lỗi (nếu có)
và cách khắc phục.

---

## Task C — Phase 4: nhúng phiên vào cửa sổ app + connection bar tự vẽ  *(nâng cao)*

**Mục tiêu:** thay vì FreeRDP mở cửa sổ rời, nhúng phiên vào app để tự vẽ connection
bar đúng mstsc và mở **nhiều phiên trong tab**.

**Ràng buộc kỹ thuật (đã khảo sát):**
- Cần XID → app phải chạy dưới X11. Session mặc định có thể là Wayland → đặt
  `GDK_BACKEND=x11` (qua XWayland) **chỉ cho chế độ nhúng**.
- `freerdp.build_args` đã có sẵn tham số `parent_window` — dùng `/parent-window:<XID>`.
- **Phải tự động fallback** về chế độ cửa sổ rời (+ `/floatbar`) nếu không lấy được XID.

**Việc cần làm:**
1. Tạo `Gtk.Socket`/`Gtk.EventBox` (hoặc `GdkX11` window) lấy XID, truyền vào
   `session.py` → `freerdp.build_args(parent_window=xid)`.
2. Tự vẽ **connection bar** kiểu mstsc (pin/sticky, hiện khi rê chuột lên cạnh trên
   ở fullscreen, nút minimize/restore/close, tên máy đang kết nối).
3. Hỗ trợ **nhiều phiên trong tab** (mỗi tab một tiến trình FreeRDP + XID riêng).
4. Đo hiệu năng/HiDPI thực tế trước khi bật mặc định; nếu chưa đạt, để sau flag
   (vd `MSTSC_EMBED=1`) và giữ mặc định là cửa sổ rời.

**Done khi:** phiên hiển thị bên trong cửa sổ app trên X11/XWayland; connection bar
hoạt động; đóng tab kết thúc đúng tiến trình con; Wayland-không-XID tự fallback êm.

---

## Task D — Chức năng redirect còn dở

Theo mục "Những chỗ chưa làm" trong README:

- **D1 — Chuyển tiếp camera** (`camerastoredirect`): FreeRDP 3.30 chưa có cờ dòng
  lệnh bật kênh camera [MS-RDPECAM]. *Việc:* kiểm tra lại phiên bản FreeRDP hiện có
  trên máy đích; nếu bản mới đã hỗ trợ (`/camera` hoặc kênh động), bổ sung ánh xạ +
  test. Nếu vẫn chưa, ghi rõ "đọc/ghi được trong `.rdp` nhưng chưa áp dụng" trong UI
  (tooltip/disabled) để người dùng không hiểu nhầm.
- **D2 — `/restrictedAdmin`:** hiện nhận cho khỏi báo lỗi nhưng vô tác dụng vì FreeRDP
  không có tuỳ chọn tương ứng. Rà lại FreeRDP 3.x xem đã có `/restricted-admin`
  chưa; nếu có thì nối dây, nếu không thì để tooltip giải thích.
- **D3 — Chuyển tiếp vị trí** (`location`) và **thiết bị POS**: tương tự — nối cờ
  FreeRDP nếu có, ngược lại đánh dấu rõ trong UI.

**Done khi:** mỗi mục hoặc được nối dây + có test ánh xạ argv, hoặc bị vô hiệu hoá
trong UI kèm giải thích — không còn checkbox "bấm được nhưng không có tác dụng".

---

## Task E — Đánh bóng để "không phân biệt được"

- **E1 — Tab-order & phím tắt** giống mstsc (Enter = Connect, Esc = Cancel/Close,
  Alt+O = Show Options, mnemonics trên nhãn).
- **E2 — Wording & icon:** rà lại toàn bộ chuỗi tiếng Việt cho nhất quán; icon cửa sổ
  và icon file `.rdp` hiển thị đúng ở mọi cỡ.
- **E3 — Font Segoe UI:** thêm hướng dẫn cài `fonts-selawik` (MIT, metric-compatible)
  vào README để đạt độ giống ~100%.
- **E4 — Xử lý lỗi kết nối:** map các mã lỗi/disconnect reason của FreeRDP sang thông
  báo thân thiện đúng kiểu mstsc (sai mật khẩu, không tới được máy, chứng chỉ bị từ
  chối, hết thời gian…).

---

## Prompt cho agent (dán trực tiếp)

```
Bạn đang tiếp tục phát triển dự án "mstsc cho Linux" tại repo này — một bản dựng lại
Remote Desktop Connection của Windows, chạy trên Linux bằng FreeRDP 3.

TRƯỚC KHI SỬA: đọc README.md và docs/plan.md để nắm kiến trúc và các nguyên tắc bất
biến. Chạy `python3 -m unittest discover -s tests -t .` để xác nhận 77 test đang xanh.

NGUYÊN TẮC KHÔNG ĐƯỢC VI PHẠM:
- Settings là nguồn sự thật duy nhất; mỗi tab có load()/store().
- .rdp round-trip không được mất khoá nào (kể cả khoá lạ và blob `password 51`);
  ghi ra UTF-16LE+BOM, CRLF, đúng thứ tự khoá của mstsc.
- Mật khẩu KHÔNG BAO GIỜ vào argv (kiểm bằng test đọc /proc/<pid>/cmdline).
- Chuỗi GUI tiếng Việt; chuỗi mô tả format .rdp giữ tiếng Anh gốc của Microsoft.
- Mọi code mới phải kèm test và giữ toàn bộ test cũ xanh.

Làm lần lượt theo docs/next-steps-prompt.md, ưu tiên A → B → C → D → E. Với mỗi Task:
1) mô tả ngắn cách làm, 2) cài đặt, 3) thêm/chạy test, 4) cập nhật bảng tiến độ trong
docs/plan.md. Task nào cần server Windows thật hoặc keyring đang mở thì dừng lại hỏi
tôi cung cấp host/user hoặc chạy thủ công.
```

---

## Cách kiểm chứng nhanh (mọi Task)

```sh
# Test tự động — phải luôn xanh
python3 -m unittest discover -s tests -t .

# Chạy thử GUI
./mstsc

# Round-trip .rdp thủ công (nếu có file mstsc thật)
./mstsc /edit connection.rdp   # sửa rồi Lưu, diff với bản gốc

# Không lộ mật khẩu khi phiên chạy
ps aux | grep -i freerdp        # KHÔNG được thấy mật khẩu
```

## Định nghĩa "Hoàn thành toàn dự án"

- [x] Task A: `style.css` — ép metric/màu Windows 11, có biến thể tối, tắt được
      bằng `MSTSC_NATIVE_THEME=1`. *(Còn: so ảnh chụp cạnh mstsc gốc — thuộc B3.)*
- [ ] Task B: 3 verification thủ công (kết nối thật, keyring, so ảnh) — **cần host
      Windows + keyring của bạn**; chưa chạy.
- [x] Task C: khung nhúng opt-in (`MSTSC_EMBED=1`) + connection bar tự vẽ + fallback;
      plumbing (XID + ngắt) đã verify dưới XWayland. *(Còn: nhiều phiên trong tab,
      tinh chỉnh HiDPI/hiệu năng, và phiên trực tiếp — cần FreeRDP thật ở B1.)*
- [x] Task D: camera + `/restrictedAdmin` capability-aware (`freerdp.supports()`);
      không còn checkbox "bấm được nhưng vô tác dụng".
- [x] Task E: Esc đóng cửa sổ; `describe_exit` map mã lỗi FreeRDP sang thông báo
      tiếng Việt (đã có + test). *(E2/E3 wording & font Selawik: tinh chỉnh dần.)*
- [x] Toàn bộ test xanh (91, +14); README + docs/plan.md cập nhật đúng trạng thái.

### Còn lại (cần bạn hoặc phần cứng/dịch vụ)

1. **Task B — verification thật:** cung cấp host/user Windows để chạy B1 (NLA,
   clipboard, ổ đĩa, âm thanh, fullscreen, multimon, auto-reconnect, và phiên nhúng
   `MSTSC_EMBED=1`) và B2 (keyring). Cần cài `sudo apt install freerdp3-x11` trước.
2. **Task C nâng cao:** nhiều phiên trong tab, đo HiDPI/hiệu năng trước khi cân nhắc
   bật nhúng mặc định.
