# Plan: `mstsc` cho Ubuntu — clone GUI đầy đủ

## Context

Bạn muốn một ứng dụng trên Ubuntu **giống hoàn toàn `mstsc.exe`** (Remote Desktop Connection) của Windows.

Viết lại lõi giao thức RDP từ đầu là bất khả thi (NLA/CredSSP, RDPGFX/H.264, RDPDR, RDPSND, RD Gateway... = hàng trăm nghìn dòng, nhiều năm). Nhưng lõi đó **đã có sẵn** trên máy bạn: FreeRDP 3.30.0 (`libfreerdp3-3`, đang được Remmina dùng). Cùng giao thức, cùng server đích.

→ Vì vậy ta xây **phần mà mstsc thực sự khác biệt**: giao diện, file `.rdp`, quản lý credential, trải nghiệm phiên — và dùng FreeRDP làm engine. Kết quả: người dùng Windows mở lên không phân biệt được; file `.rdp` copy qua lại chạy y nguyên hai chiều.

### Kết quả khảo sát môi trường (đã chạy)

| Hạng mục | Trạng thái |
|---|---|
| Ubuntu | 26.04 LTS |
| Session | **Wayland** (ảnh hưởng tới chế độ nhúng — xem Phase 4) |
| Python 3 + GTK3 (`gi`) | ✅ có sẵn |
| `Secret` 1 (GNOME Keyring) | ✅ có sẵn → lưu credential như Credential Manager |
| `GdkX11` 3.0 | ✅ có sẵn → cần cho chế độ nhúng |
| `libfreerdp-client3` | ✅ 3.30.0 |
| Binary `xfreerdp3` | ❌ **chưa cài** → cần `sudo apt install freerdp-x11` |
| `wmctrl` / `xdotool` | ❌ chưa cài (không bắt buộc) |
| Font Segoe UI | ❌ chưa có (fallback Noto Sans; có cách thay) |

### Các cờ FreeRDP đã xác minh trực tiếp trong thư viện

Đã `strings` lib và xác nhận tồn tại: `parent-window` ("Parent window id"), `floatbar` (`sticky:[on|off],default:[visible|hidden],show:[always|fullscreen|window]`), `multimon`, `span`, `monitors`, `gfx`, `rfx`, `dynamic-resolution`, `smart-sizing`, `scale`, `from-stdin`, `network`, `compression-level`, `cert`, `sec`, `drive`/`drives`/`home-drive`, `sound`/`rdpsnd`, `microphone`, `clipboard`, `smartcard`, `printer`, `serial`, `auto-reconnect`, `restricted-admin`, `app-*`, `shell`/`shell-dir`, `gateway`, `wallpaper`, `themes`, `window-drag`, `menu-anims`, `fonts`, `aero`, `toggle-fullscreen`, `grab-keyboard`, `title`, `wm-class`.

**Phát hiện quan trọng:** FreeRDP có sẵn `/floatbar` — chính là bản clone connection bar của mstsc (pin/sticky, hiện khi rê chuột lên cạnh trên, chỉ ở fullscreen). Không cần tự viết lại từ đầu ở v1.

---

### Quyết định đã chốt

- **UI theo Windows 11 — 5 tab**: General / Display / Local Resources / Experience / Advanced. Không có tab Programs (Win7). Các setting `alternate shell`, `shell working directory`, `remoteapplication*` **vẫn được đọc/ghi đầy đủ** trong `.rdp` để round-trip không mất dữ liệu, chỉ là không có tab riêng để sửa.
- **Chuỗi hiển thị: tiếng Anh nguyên văn của mstsc**. Không làm i18n → bỏ `i18n.py`, thay bằng `strings.py` chứa đúng chuỗi gốc Microsoft.
- **Test host: máy Windows sẵn có của bạn**. Không cài `xrdp` lên máy này.

---

## Kiến trúc

```
~/mstsc-linux/
├── mstsc                      # launcher script (chmod +x)
├── mstsc_app/
│   ├── __main__.py            # entry, parse CLI kiểu mstsc: /v: /admin /f /w /h /public <file.rdp>
│   ├── rdpfile.py             # đọc/ghi .rdp format Microsoft (UTF-16LE + BOM, key:type:value)
│   ├── settings.py            # model 60+ setting + default y hệt mstsc
│   ├── creds.py               # libsecret (fallback: file 0600)
│   ├── freerdp.py             # phát hiện binary + build argv + spawn + đọc lỗi
│   ├── session.py             # vòng đời 1 phiên: spawn, reconnect, disconnect reason
│   ├── ui/
│   │   ├── mainwindow.py      # cửa sổ chính: thu gọn ⇄ mở rộng (nút "Show Options")
│   │   ├── tab_general.py     # Computer, User name, Save creds, Save/Save As/Open .rdp
│   │   ├── tab_display.py     # slider độ phân giải, Use all monitors, color depth, connection bar
│   │   ├── tab_localres.py    # audio, keyboard hook, printers/clipboard, dialog "More..."
│   │   ├── tab_experience.py  # combo tốc độ mạng + 7 checkbox hiệu ứng + auto-reconnect
│   │   ├── tab_advanced.py    # Server authentication, RD Gateway (dialog riêng)
│   │   ├── dlg_creds.py       # "Enter your credentials" + Remember me
│   │   ├── dlg_certwarn.py    # cảnh báo certificate y hệt mstsc
│   │   └── style.css          # ép metric/màu/spacing giống Windows
│   └── strings.py             # chuỗi EN nguyên văn của mstsc
├── packaging/
│   ├── mstsc.desktop          # icon + MIME handler cho application/x-rdp
│   └── install.sh
└── README.md
```

---

## Phase 1 — Nền tảng (không GUI)

**`rdpfile.py`** — tương thích 2 chiều với Windows:
- Đọc: UTF-16LE-BOM, UTF-8-BOM, UTF-8 thuần (mstsc ghi UTF-16LE-BOM).
- Ghi: **UTF-16LE + BOM, CRLF**, đúng thứ tự key mstsc xuất ra.
- Format `key:type:value`, type ∈ `s|i|b`. Giữ nguyên key lạ không nhận diện (round-trip an toàn, không mất dữ liệu khi mở lại trên Windows).

**`settings.py`** — model đầy đủ với default đúng bằng mstsc, gồm:
`full address`, `username`, `domain`, `screen mode id`, `use multimon`, `desktopwidth/height`, `session bpp`, `winposstr`, `smart sizing`, `dynamic resolution`, `connection type`, `networkautodetect`, `bandwidthautodetect`, `compression`, `displayconnectionbar`, `pinconnectionbar`, `keyboardhook`, `audiomode`, `audiocapturemode`, `audioqualitymode`, `videoplaybackmode`, `redirectprinters/clipboard/smartcards/comports/drives/posdevices/webauthn/location`, `drivestoredirect`, `disable wallpaper/themes/menu anims/full window drag/cursor setting`, `allow font smoothing`, `allow desktop composition`, `bitmapcachepersistenable`, `autoreconnection enabled`, `authentication level`, `prompt for credentials`, `negotiate security layer`, `enablecredsspsupport`, `alternate shell`, `shell working directory`, `remoteapplicationmode/name/program/cmdline`, `gatewayhostname/usagemethod/credentialssource/profileusagemethod/brokeringtype`, `promptcredentialonce`, `administrative session`, `kdcproxyname`.

**`freerdp.py`** — bảng ánh xạ setting → cờ FreeRDP. Vài ví dụ:

| .rdp | FreeRDP 3 |
|---|---|
| `screen mode id:i:2` | `/f` |
| `use multimon:i:1` | `/multimon` (+ `/span` nếu `MaximizeToCurrentDisplays`) |
| `desktopwidth/height` | `/size:WxH` |
| `session bpp:i:32` | `/bpp:32` |
| `connection type:i:1..7` | `/network:modem\|broadband-low\|satellite\|broadband-high\|wan\|lan\|auto` |
| `audiomode:i:0/1/2` | `/sound:sys:pulse` / *(mặc định server)* / `/sound:off` |
| `audiocapturemode:i:1` | `/microphone:sys:pulse` |
| `redirectclipboard:i:1` | `+clipboard` |
| `drivestoredirect:s:*` | `/drives` hoặc `/drive:name,path` từng mục |
| `redirectprinters/smartcards/comports` | `/printer` `/smartcard` `/serial` |
| `disable wallpaper:i:0` | `+wallpaper` (và tương tự `themes`, `window-drag`, `menu-anims`, `fonts`, `aero`) |
| `authentication level:i:0/1/2` | `/cert:ignore` / mặc định / `+cert-deny-untrusted`-tương đương |
| `enablecredsspsupport:i:0` | `/sec:tls` (mặc định `nla`) |
| `autoreconnection enabled:i:1` | `+auto-reconnect` |
| `displayconnectionbar` + `pinconnectionbar` | `/floatbar:sticky:on\|off,default:visible,show:always` (chỉ ở chế độ cửa sổ rời; khi nhúng thì thanh do app tự vẽ) |
| `alternate shell` / `shell working directory` | `/shell:` `/shell-dir:` |
| `remoteapplicationmode:i:1` | `/app:program:...,name:...,cmd:...` |
| `gatewayhostname` + `gatewayusagemethod` | `/g:` `/gu:` `/gd:` `/gt:auto` |
| `administrative session:i:1` | `/admin` |
| `keyboardhook:i:2` | `+grab-keyboard` |

**Mật khẩu không bao giờ vào `argv`** (lộ qua `ps`). Dùng `/from-stdin` rồi ghi mật khẩu vào stdin của tiến trình con → không xuất hiện trong process list.

**`creds.py`** — libsecret, schema riêng, key = `server|domain|username`. Đây là bản tương đương Windows Credential Manager (`TERMSRV/<host>`), có thể xem/xoá bằng `seahorse`.

---

## Phase 2 — GUI clone (phần chính)

Dựng lại pixel-by-pixel:

1. **Cửa sổ thu gọn** — tiêu đề "Remote Desktop Connection", icon màn hình + cáp, dòng "Computer:" (combo có history), "User name:", link "Show Options ⌄", nút `Connect` / `Help`. Bố cục, khoảng cách, thứ tự tab-order y hệt.
2. **Mở rộng → 5 tab** (layout Windows 11):
   - **General** — Logon settings + Connection settings (Save / Save As… / Open…)
   - **Display** — slider `640×480 → Full Screen`, "Use all my monitors", combo màu 15/16/24/32-bit, "Display the connection bar when I use the full screen"
   - **Local Resources** — combo audio playback/recording, combo "Apply Windows key combinations", checkbox Printers/Clipboard, nút **More…** → dialog Smart cards / Ports / Drives (tree chọn từng ổ) / Other supported PnP
   - **Experience** — combo tốc độ kết nối (7 mức + Detect automatically) tự động bật/tắt 7 checkbox hiệu ứng đúng logic mstsc, + "Reconnect if the connection is dropped"
   - **Advanced** — "Server authentication" (3 lựa chọn: Connect and don't warn / Warn me / Do not connect), "Connect from anywhere" → nút Settings… mở dialog **RD Gateway Server Settings** đầy đủ
3. **Dialog credential** — "Enter your credentials", ô user/password, "Remember me", "Use a different account".
4. **Dialog cảnh báo certificate** — layout + wording giống mstsc, có "Don't ask me again for connections to this computer" (ghi thumbprint vào known_hosts của FreeRDP).
5. **`style.css`** — ép font Segoe UI (fallback Noto Sans / Selawik nếu muốn giống tuyệt đối), font-size 9pt-equivalent, màu nền `#F0F0F0`, viền group-box, chiều cao nút 23px, spacing 6/12px theo chuẩn Windows.

---

## Phase 3 — Tích hợp hệ thống

- `.desktop` + icon → hiện trong Activities với tên "Remote Desktop Connection".
- Đăng ký MIME `application/x-rdp` → **double-click file `.rdp` mở bằng app này**.
- Tham số dòng lệnh kiểu mstsc: `mstsc /v:host:3389 /admin /f /w:1920 /h:1080 file.rdp`.
- History server trong `~/.config/mstsc-linux/` (tương đương `HKCU\...\Terminal Server Client\Default`).
- `install.sh` (cài vào `~/.local/`, **không cần sudo**).

---

## Phase 4 — Nhúng phiên vào cửa sổ app (nâng cao, làm sau cùng)

Mặc định (v1): FreeRDP mở cửa sổ riêng + `/floatbar` → đã rất giống mstsc.

Nâng cấp: `/parent-window:<XID>` (đã xác minh có trong FreeRDP 3.30) → nhúng phiên vào `Gtk.EventBox` của app, để **tự vẽ connection bar** đúng mstsc và mở **nhiều phiên trong tab**.

**Ràng buộc:** cần XID → app phải chạy dưới X11. Session của bạn là Wayland → sẽ set `GDK_BACKEND=x11` (chạy qua XWayland) chỉ cho chế độ này, và **tự động fallback về chế độ cửa sổ rời** nếu không lấy được XID. Sẽ đo lại hiệu năng/HiDPI thực tế trước khi bật mặc định.

---

## Phần KHÔNG thể giống 100% (nói trước, không giấu)

| Hạng mục | Thực tế |
|---|---|
| Khung cửa sổ (title bar) | Do theme Ubuntu vẽ. Có thể dùng CSD tự vẽ để giống Windows nhưng sẽ lạc lõng trên desktop Linux — mặc định giữ native, có flag bật. |
| Font Segoe UI | Chưa có trên máy. Cài Segoe UI (bản quyền MS) hoặc **Selawik** (font metric-compatible, MIT) → khi đó giống ~100%. |
| Smart card redirect | Hoạt động qua PC/SC (`pcscd`), khác cơ chế CSP của Windows — vẫn dùng được nhưng không phải mọi middleware. |
| RemoteFX/H.264 | FreeRDP hỗ trợ tốt; một vài codec/tối ưu độc quyền của MS có thể chênh nhẹ về chất lượng/độ trễ. |
| Windows Hello / WebAuthn redirect | FreeRDP hỗ trợ hạn chế hơn. |

---

## Tiền đề cần bạn duyệt

**Cần cài 1 gói (yêu cầu sudo):**
```
sudo apt install freerdp-x11
```
→ cung cấp binary `xfreerdp3`. Đây là engine RDP. Không có nó thì app chỉ có GUI mà không kết nối được.

Tuỳ chọn (không bắt buộc): `fonts-selawik` để giống Segoe UI, `wmctrl` cho Phase 4.

---

## Verification — cách kiểm chứng end-to-end

1. **Round-trip `.rdp`**: lấy 1 file `.rdp` do mstsc trên Windows tạo → mở bằng app → Save As → so sánh binary/diff key-value: không được mất key nào, encoding vẫn UTF-16LE+BOM. Ngược lại: file app tạo phải mở được trên Windows mstsc không báo lỗi.
2. **Argv mapping**: unit test bảng ánh xạ — mỗi setting `.rdp` → assert đúng chuỗi cờ FreeRDP sinh ra (chạy `xfreerdp3 <argv> --version` để chắc không có cờ sai cú pháp).
3. **Kết nối thật** (dùng máy Windows của bạn — bạn cung cấp host/user khi tới bước này): đăng nhập NLA, clipboard 2 chiều, redirect ổ `/home`, âm thanh, fullscreen + connection bar, multi-monitor, auto-reconnect khi ngắt mạng. Không cài `xrdp` lên máy này.
4. **Không lộ mật khẩu**: trong lúc phiên đang chạy, `ps aux | grep freerdp` **không được** chứa mật khẩu.
5. **Credential**: sau khi tick "Remember me", kiểm tra bằng `secret-tool search` / `seahorse` thấy đúng entry; lần sau kết nối không hỏi lại.
6. **So sánh giao diện**: chụp màn hình từng tab đặt cạnh ảnh mstsc gốc để đối chiếu.

---

## Thứ tự thực hiện đề xuất

Phase 1 → Phase 2 → chạy thử thật (verification 1–5) → Phase 3 → đánh giá có nên làm Phase 4 không.

Ước lượng: Phase 1+2 là phần lớn khối lượng (~2500–3500 dòng Python).

---

## Tiến độ

| Phase | Trạng thái |
|---|---|
| 1 — Nền tảng | ✅ `rdpfile` / `settings` / `freerdp` / `creds` / `certs` / `session` / `cli` |
| 2 — GUI clone | ✅ cửa sổ thu gọn ⇄ 5 tab, dialog credential/certificate/gateway/thiết bị. ✅ `style.css` ép metric/màu Windows 11 (`mstsc_app/ui/style.css`, nạp trong `ui/app.py`, tắt bằng `MSTSC_NATIVE_THEME=1`, có biến thể tối) |
| 3 — Tích hợp hệ thống | ✅ launcher `mstsc`, `.desktop`, biểu tượng, MIME `application/x-rdp`, `install.sh` cài vào `~/.local` không cần sudo |
| 4 — Nhúng phiên | ✅ **bật mặc định** (tắt bằng `MSTSC_EMBED=0`): `ui/embed.py` — ép `GDK_BACKEND=x11`, `Gtk.Socket` lấy XID → `/parent-window`, cửa sổ phiên có thanh kết nối tự vẽ (tên máy + thu nhỏ + ngắt), tự fallback về cửa sổ rời khi không phải X11/không lấy được XID. Đã verify plumbing (XID + ngắt) dưới XWayland; phiên trực tiếp cần FreeRDP + máy chủ thật (mục B). Chưa có: nhiều phiên trong tab, tinh chỉnh HiDPI/hiệu năng |

Chuỗi hiển thị trong GUI là **tiếng Anh**, dùng nguyên văn của mstsc ở những
chỗ có bản gốc. Không có `strings.py` — chuỗi nằm ngay tại chỗ dựng widget.

Ngoài kế hoạch gốc: `profiles.py` lưu hồ sơ theo từng máy (mỗi máy một `.rdp`
trong `~/.config/mstsc/profiles`), chọn máy trong ô Computer là tự điền lại tên
đăng nhập, mật khẩu (keyring) và toàn bộ thiết lập của lần trước.

Việc còn lại được tách sang [plan-phase5.md](plan-phase5.md).

### Verification — đã chạy được gì

| # | Nội dung | Trạng thái |
|---|---|---|
| 1 | Round-trip `.rdp` | ✅ tự động (`tests/test_rdpfile.py`) — mọi encoding, giữ khoá lạ và blob `password 51`, ghi ra UTF-16LE+BOM/CRLF đúng thứ tự khoá |
| 2 | Ánh xạ argv | ✅ tự động (`tests/test_freerdp.py`) — bảng ánh xạ + đưa argv cho `xfreerdp3` phân tích. Đã bắt được một lỗi thật: FreeRDP 3.30 không có cờ `/camera` |
| 3 | Kết nối thật tới máy chủ RDP | ✅ **đã chạy** (10.1.54.105, NLA + domain): xác thực qua, phiên desktop lên và giữ ổn định >20s, ghim cert bằng `/cert:fingerprint`, clipboard bật, mật khẩu **không** lọt `/proc/cmdline`. Chưa kiểm sâu: clipboard 2 chiều theo nội dung, redirect ổ đĩa/âm thanh, multimon, auto-reconnect khi rớt mạng, và phiên nhúng `MSTSC_EMBED=1` |
| 4 | Mật khẩu không lọt ra `ps` | ✅ tự động (`tests/test_session.py`) — đọc `/proc/<pid>/cmdline` của tiến trình con, cả nhánh FreeRDP 3 lẫn 2 |
| 5 | Credential trong keyring | ⏳ cần chạy tay với keyring đang mở |
| 6 | So ảnh chụp từng tab với mstsc | ⏳ chưa làm (style.css đã xong, còn bước chụp đối chiếu) |
| 7 | Plumbing nhúng phiên (XID + ngắt) dưới XWayland | ✅ thủ công — `MSTSC_EMBED=1 GDK_BACKEND=x11`, `Gtk.Socket` cho XID hợp lệ, nút ngắt gọi đúng callback |
| 8 | Ánh xạ capability camera/restricted-admin | ✅ tự động (`tests/test_freerdp.py::SupportsTest` + `_capabilities`) |

Việc cài đặt lên máy (`packaging/install.sh`) **chưa chạy** — nó đổi kiểu MIME
của `*.rdp` trên toàn máy nên để bạn tự quyết. Đã thử đầy đủ với `--prefix` vào
thư mục tạm: cài, gỡ, đăng ký MIME, nhận dạng file `.rdp` ở cả bốn kiểu encoding.
