# Phát hành một bản mới

Mục tiêu: khách chỉ cần **hai dòng lệnh** là cài được, không phải clone repo,
không phải build.

```bash
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v1.0.0/lumenrdc_1.0.0.deb
sudo apt install ./lumenrdc_1.0.0.deb
```

File `.deb` được đăng làm **asset của một GitHub Release**, gắn với tag `vX.Y.Z`.
Đường dẫn tải có dạng cố định nên viết được thẳng vào tài liệu:

```
https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
```

Ngoài ra `…/releases/latest` luôn trỏ tới bản mới nhất — dùng cho nút "Download"
trong README để khỏi phải sửa link mỗi lần lên bản.

---

## Các bước

### 1. Đổi số phiên bản

Chỉ một chỗ: `__version__` trong [`lumenrdc_app/__init__.py`](../lumenrdc_app/__init__.py).
Tên file `.deb`, trường `Version:` của gói và changelog đều lấy từ đó.

### 2. Kiểm lại trước khi đóng gói

```bash
python3 -m unittest discover -s tests -t .
```

### 3. Dựng gói

```bash
./packaging/build-deb.sh
```

Ra hai file trong `dist/`:

| File | Để làm gì |
|---|---|
| `lumenrdc_<VERSION>.deb` | gói cài |
| `lumenrdc_<VERSION>.deb.sha256` | checksum, khách đối chiếu bằng `sha256sum -c` |

Thử cài trên máy sạch (hoặc ít nhất máy mình) trước khi đăng:

```bash
sudo apt install ./dist/lumenrdc_<VERSION>.deb
lumenrdc --version
```

### 4. Commit và tag

```bash
git add -A
git commit -m "Release v<VERSION>"
git tag -a v<VERSION> -m "LumenRDC <VERSION>"
git push origin main --tags
```

Tag phải đẩy lên **trước**, vì Release gắn vào tag.

### 5. Tạo Release và đính file

Không có `gh` CLI thì làm qua web:

1. Mở https://github.com/nguyenhuuducit91/LumenRDC/releases/new
2. **Choose a tag** → chọn `v<VERSION>` (tag vừa đẩy lên)
3. **Release title**: `LumenRDC <VERSION>`
4. Kéo thả **cả hai** file trong `dist/` vào khung *Attach binaries*
5. **Publish release**

Có `gh` (`sudo apt install gh` rồi `gh auth login`) thì gọn hơn:

```bash
gh release create v<VERSION> \
    dist/lumenrdc_<VERSION>.deb \
    dist/lumenrdc_<VERSION>.deb.sha256 \
    --title "LumenRDC <VERSION>" \
    --notes-file docs/release-notes-<VERSION>.md
```

### 6. Kiểm lại đúng như khách sẽ làm

Sau khi publish, chạy ở một thư mục trống:

```bash
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb.sha256
sha256sum -c lumenrdc_<VERSION>.deb.sha256
sudo apt install ./lumenrdc_<VERSION>.deb
```

Bước này không bỏ được: sai tên file hay quên đính asset thì link trong README
dẫn tới trang 404, mà mình không tự thấy.

### 7. Cập nhật link trong README

Chỉ cần sửa số phiên bản ở khối `wget` trong mục *Install → Option A*. Nút
"Download" dùng `/releases/latest` nên không phải sửa.

---

## Vài điều đáng nói với khách

- **Phải có `./`** trong `apt install ./lumenrdc_1.0.0.deb`. Thiếu dấu đó, apt
  đi tìm *gói tên là* `lumenrdc_1.0.0.deb` trong kho và báo không thấy.
- `dpkg -i` cũng cài được nhưng **không** kéo phụ thuộc; ai đã dùng thì chữa
  bằng `sudo apt install -f`.
- Gói là `Architecture: all` (Python thuần, không biên dịch) nên chạy trên
  amd64, arm64, gì cũng được.
- Nâng cấp: tải bản mới rồi `apt install ./…` đè lên. Cấu hình ở
  `~/.config/lumenrdc` và mật khẩu trong keyring không bị đụng tới.

---

## Nếu sau này muốn khách "apt update" là có bản mới

Cách hiện tại (tải file rời) không tự cập nhật. Muốn có thì cần một **APT
repository**: ký gói bằng GPG, sinh `Packages`/`Release`, host qua GitHub Pages
hoặc một máy chủ web, rồi khách thêm dòng `deb [signed-by=…]` vào
`/etc/apt/sources.list.d/`. Việc đó nặng hơn hẳn — chỉ nên làm khi số người
dùng đủ nhiều để đáng công giữ khoá ký và pipeline phát hành.
