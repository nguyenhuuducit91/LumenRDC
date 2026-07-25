# Hướng dẫn nâng phiên bản và phát hành

Tài liệu này đi từ lúc đổi số phiên bản trong mã đến lúc khách tải được file
`.deb` về cài — không phải clone repo, không phải build.

Đích cuối cùng khách chỉ gõ hai dòng:

```bash
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
sudo apt install ./lumenrdc_<VERSION>.deb
```

File `.deb` được đăng làm **asset của một GitHub Release**, gắn với tag
`v<VERSION>`. Đường dẫn tải có dạng cố định nên viết thẳng vào README được; ngoài
ra `…/releases/latest` luôn trỏ bản mới nhất — dùng cho nút "Download" để khỏi
sửa link mỗi lần lên bản.

Ở dưới, thay `<VERSION>` bằng số thật, ví dụ `1.0.1`. Ký hiệu:
🟢 tự chạy được · 🔴 hành động công khai / không đảo được, tự tay bấm.

---

## Bước 0 — Điều kiện chặn: repo phải public 🔴

Asset của Release trên repo **private không tải công khai được** — link `wget`
sẽ trả về trang 404 (dạng HTML), rồi `apt install` báo file hỏng. Nên trước
mọi thứ:

- **Settings** của repo → cuối trang *Danger Zone* → **Change visibility** →
  **Make public**.
- Trước khi bấm, soát lịch sử git xem có gì nhạy cảm lỡ commit (token, mật
  khẩu, file `.rdp` thật, ảnh có tên máy nội bộ). Public rồi là coi như đã lộ,
  xoá sau không cứu được.

Chỉ cần làm **một lần**. Nếu quyết định giữ private thì phải host file `.deb` ở
nơi khác (Cloudflare R2 / S3 / máy chủ web / Google Drive link trực tiếp) — xem
mục cuối; các bước git bên dưới vẫn đúng.

---

## Bước 1 — Đổi số phiên bản trong mã

**Nguồn phiên bản** là một chỗ: `__version__` trong
[`lumenrdc_app/__init__.py`](../lumenrdc_app/__init__.py). Tên file `.deb`,
trường `Version:` của gói, và changelog đều tự lấy từ đó.

Nhưng có **hai file hard-code số phiên bản** để làm link/nhãn, phải sửa tay:

| File | Chỗ sửa |
|---|---|
| `lumenrdc_app/__init__.py` | `__version__ = "<VERSION>"` |
| `tests/test_rename.py` | khẳng định `__version__ == "<VERSION>"` |
| `README.md` | badge `version-<VERSION>` và các link `wget`/`apt` pin `v<VERSION>` |

Nút "Download" trong README dùng `/releases/latest` nên **không** phải sửa.

Rà nhanh còn sót số cũ ở đâu:

```bash
grep -rn "<PHIÊN_BẢN_CŨ>" --include="*.py" --include="*.md" . | grep -v "^./dist"
```

## Bước 2 — Kiểm thử 🟢

```bash
cd /home/duc-nguyenuu/DATA/PROJECT_ME/LumenRDC
python3 -m unittest discover -s tests -t .
```

Đỏ thì dừng, sửa xong mới đi tiếp.

## Bước 3 — Dựng gói 🟢

```bash
./packaging/build-deb.sh
```

Ra hai file trong `dist/` (thư mục này bị `.gitignore`, không vào git — file
`.deb` lên GitHub qua Release chứ không qua commit):

| File | Để làm gì |
|---|---|
| `lumenrdc_<VERSION>.deb` | gói cài |
| `lumenrdc_<VERSION>.deb.sha256` | checksum, khách đối chiếu bằng `sha256sum -c` |

Cài thử ngay trên máy mình trước khi đăng:

```bash
sudo apt install ./dist/lumenrdc_<VERSION>.deb
lumenrdc --version        # phải in: LumenRDC <VERSION>
```

## Bước 4 — Commit 🟢

```bash
git add -A                # gom cả file mới; dist/ đã bị ignore nên .deb không lọt
git commit -m "Release v<VERSION>"
```

## Bước 5 — Tạo tag 🟢

```bash
git tag -a v<VERSION> -m "LumenRDC <VERSION>"
```

Tag cũ vẫn giữ nguyên, không sao — mỗi bản một tag riêng.

## Bước 6 — Đẩy lên GitHub 🔴

```bash
git push origin main
git push origin v<VERSION>
```

Tag phải lên remote **trước** khi tạo Release, vì Release móc vào tag.

## Bước 7 — Tạo Release và đính file 🔴 (trên web)

1. Mở `https://github.com/nguyenhuuducit91/LumenRDC/releases/new?tag=v<VERSION>`
2. Ô *Choose a tag* hiện sẵn `v<VERSION>`, **không** kèm chữ "Create new tag".
   Thấy chữ đó nghĩa là tag chưa push — quay lại bước 6.
3. **Release title**: `LumenRDC <VERSION>`
4. Khung mô tả — mẫu:

   ```markdown
   ## Cài đặt

       wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
       sudo apt install ./lumenrdc_<VERSION>.deb

   Cần Ubuntu 22.04+ / Debian 12+. apt tự cài FreeRDP, GTK và phụ thuộc còn lại.

   ## Kiểm tra file tải về

       sha256sum -c lumenrdc_<VERSION>.deb.sha256
   ```

5. **Attach binaries** — kéo thả **cả hai** file trong `dist/`:
   `lumenrdc_<VERSION>.deb` và `lumenrdc_<VERSION>.deb.sha256`. Chờ cả hai lên
   **100%** rồi mới bấm tiếp.
6. Tick **Set as the latest release**.
7. **Publish release**.

Quên đính file thì vẫn sửa được: vào release → **Edit** → thêm file →
**Update release**, không phải xoá tag.

## Bước 8 — Kiểm đúng như khách 🟢

Chạy ở một thư mục trống (tốt nhất kèm cửa sổ trình duyệt chưa đăng nhập để
chắc link công khai thật):

```bash
cd "$(mktemp -d)"
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb.sha256
sha256sum -c lumenrdc_<VERSION>.deb.sha256     # phải in: OK
file lumenrdc_<VERSION>.deb                     # phải là "Debian binary package"
sudo apt install ./lumenrdc_<VERSION>.deb
```

Dòng `file` bắt lỗi nhanh nhất: ra `HTML document` nghĩa là tải trúng trang 404
— repo còn private, hoặc quên đính asset.

---

## Làm gọn hơn cho lần sau bằng `gh`

Cài GitHub CLI một lần thì các bước 7 gộp thành một lệnh, khỏi mở web:

```bash
sudo apt install gh
gh auth login        # chọn GitHub.com → HTTPS → đăng nhập qua browser (tự bấm)
```

Sau đó, mỗi lần phát hành:

```bash
gh release create v<VERSION> \
    dist/lumenrdc_<VERSION>.deb \
    dist/lumenrdc_<VERSION>.deb.sha256 \
    --title "LumenRDC <VERSION>" \
    --latest \
    --notes "Xem phần Cài đặt trong README."
```

`gh auth login` mở trình duyệt và hỏi mật khẩu GitHub nên phải chính chủ bấm;
`gh release create` thì tự động cả tạo release lẫn đính file.

---

## Nhắc khách vài điều (đã có trong README)

- **Phải có `./`** trong `apt install ./lumenrdc_<VERSION>.deb`. Thiếu dấu đó,
  apt đi tìm *gói tên là* `lumenrdc_<VERSION>.deb` trong kho và báo không thấy.
- `dpkg -i` cũng cài được nhưng **không** kéo phụ thuộc; ai đã lỡ dùng thì chữa
  bằng `sudo apt install -f`.
- Gói là `Architecture: all` (Python thuần, không biên dịch) nên chạy trên
  amd64, arm64, gì cũng được.
- Nâng cấp: tải bản mới rồi `apt install ./…` đè lên. Cấu hình ở
  `~/.config/lumenrdc` và mật khẩu trong keyring không bị đụng tới.

---

## Bảng tóm tắt (dán nhanh)

Thay `X.Y.Z` rồi chạy từng khối:

```bash
# 1. sửa __version__ trong lumenrdc_app/__init__.py, tests/test_rename.py, README.md
# 2-3. kiểm thử + dựng gói
python3 -m unittest discover -s tests -t .
./packaging/build-deb.sh
sudo apt install ./dist/lumenrdc_X.Y.Z.deb && lumenrdc --version
# 4-6. git
git add -A
git commit -m "Release vX.Y.Z"
git tag -a vX.Y.Z -m "LumenRDC X.Y.Z"
git push origin main && git push origin vX.Y.Z
# 7. tạo Release trên web (hoặc gh release create …), đính 2 file trong dist/
# 8. kiểm ở thư mục trống bằng wget + sha256sum -c + file
```

---

## Nếu sau này muốn khách "apt update" là có bản mới

Cách hiện tại (tải file rời) không tự cập nhật. Muốn có thì cần một **APT
repository**: ký gói bằng GPG, sinh `Packages`/`Release`, host qua GitHub Pages
hoặc một máy chủ web, rồi khách thêm dòng `deb [signed-by=…]` vào
`/etc/apt/sources.list.d/`. Nặng hơn hẳn — chỉ nên làm khi số người dùng đủ
nhiều để đáng công giữ khoá ký và pipeline phát hành.
