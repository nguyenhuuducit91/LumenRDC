#!/bin/sh
# Đóng gói mstsc thành file .deb để cài bằng apt/dpkg trên Ubuntu.
#
#   ./packaging/build-deb.sh                dựng ra dist/mstsc_<ver>-1_all.deb
#   ./packaging/build-deb.sh --output DIR   để file .deb ở chỗ khác
#   ./packaging/build-deb.sh --revision N   đổi số revision (mặc định 1)
#   ./packaging/build-deb.sh --install      dựng xong cài luôn (cần sudo)
#
# Gói làm đúng những việc install.sh làm, chỉ khác chỗ đặt file và cách lo
# phụ thuộc:
#
#                    install.sh                  gói .deb
#   phạm vi          một người dùng (~/.local)   cả máy (/usr)
#   FreeRDP          tự gọi apt-get install      khai trong Depends, apt lo
#   GTK, Python      chỉ cảnh báo nếu thiếu      khai trong Depends
#   menu, MIME, icon chép rồi gọi update-*       dpkg trigger tự chạy
#   alias mstsc      ghi vào ~/.bashrc, ~/.zshrc không cần — /usr/bin sẵn PATH
#   gỡ ra            install.sh --uninstall      sudo apt remove mstsc
#
# Không cần debhelper: gói thuần dữ liệu, Architecture: all, nên dpkg-deb là
# đủ. Chỉ cần dpkg-deb (gói dpkg, máy Ubuntu nào cũng có sẵn).

set -eu

usage() { awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; }

src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

APP_ID="com.vietis.mstsc"
PKG="mstsc"

outdir="$src/dist"
revision=1
do_install=0
while [ $# -gt 0 ]; do
    case $1 in
        --install)      do_install=1 ;;
        --output=*)     outdir=${1#--output=} ;;
        --output|-o)
            shift
            [ $# -gt 0 ] || { echo "build-deb.sh: --output cần một thư mục" >&2; exit 2; }
            outdir=$1 ;;
        --revision=*)   revision=${1#--revision=} ;;
        --revision)
            shift
            [ $# -gt 0 ] || { echo "build-deb.sh: --revision cần một số" >&2; exit 2; }
            revision=$1 ;;
        --help|-h)      usage; exit 0 ;;
        *)              echo "build-deb.sh: tham số lạ: $1" >&2; exit 2 ;;
    esac
    shift
done

command -v dpkg-deb >/dev/null 2>&1 || {
    echo "build-deb.sh: thiếu dpkg-deb. Cài: sudo apt install dpkg-dev" >&2
    exit 1
}

# Phiên bản lấy thẳng từ mã nguồn để khỏi phải nhớ sửa hai chỗ.
version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$src/mstsc_app/__init__.py")
[ -n "$version" ] || { echo "build-deb.sh: không đọc được __version__" >&2; exit 1; }

# Người bảo trì: lấy từ git config, cho phép ghi đè bằng biến môi trường.
if [ -n "${DEB_MAINTAINER:-}" ]; then
    maintainer=$DEB_MAINTAINER
else
    name=$(git -C "$src" config user.name 2>/dev/null || echo "")
    mail=$(git -C "$src" config user.email 2>/dev/null || echo "")
    [ -n "$name" ] || name="mstsc packager"
    [ -n "$mail" ] || mail="root@localhost"
    maintainer="$name <$mail>"
fi

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT INT TERM

# --------------------------------------------------------------------------
# Cây file y như lúc đã cài: /usr/bin, /usr/share/…
#
# Launcher mstsc tự dò gói theo đường "<thư mục chứa nó>/../share/mstsc", nên
# đặt ở /usr/bin là nó tìm thấy /usr/share/mstsc/mstsc_app, không phải sửa gì.
# --------------------------------------------------------------------------
mkdir -p "$stage/DEBIAN" \
         "$stage/usr/bin" \
         "$stage/usr/share/mstsc" \
         "$stage/usr/share/applications" \
         "$stage/usr/share/icons/hicolor/scalable/apps" \
         "$stage/usr/share/icons/hicolor/scalable/mimetypes" \
         "$stage/usr/share/mime/packages" \
         "$stage/usr/share/doc/$PKG"

cp -R "$src/mstsc_app" "$stage/usr/share/mstsc/mstsc_app"
find "$stage/usr/share/mstsc/mstsc_app" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$stage/usr/share/mstsc/mstsc_app" -type f -exec chmod 644 {} +
find "$stage/usr/share/mstsc/mstsc_app" -type d -exec chmod 755 {} +

install -m 755 "$src/mstsc" "$stage/usr/bin/mstsc"

sed "s|@EXEC@|/usr/bin/mstsc|g" "$src/packaging/$APP_ID.desktop" \
    > "$stage/usr/share/applications/$APP_ID.desktop"
chmod 644 "$stage/usr/share/applications/$APP_ID.desktop"

install -m 644 "$src/packaging/icons/$APP_ID.svg" \
    "$stage/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg"
install -m 644 "$src/packaging/icons/application-x-rdp.svg" \
    "$stage/usr/share/icons/hicolor/scalable/mimetypes/application-x-rdp.svg"
install -m 644 "$src/packaging/$APP_ID.xml" \
    "$stage/usr/share/mime/packages/$APP_ID.xml"

install -m 644 "$src/packaging/deb/copyright" "$stage/usr/share/doc/$PKG/copyright"
[ -f "$src/README.md" ] && install -m 644 "$src/README.md" "$stage/usr/share/doc/$PKG/README.md"

# Changelog: dpkg đòi có, và phải nén. Ngày tháng lấy theo giờ chạy lệnh.
cat > "$stage/usr/share/doc/$PKG/changelog.Debian" <<EOF
$PKG ($version-$revision) unstable; urgency=medium

  * Bản dựng từ mã nguồn tại $(git -C "$src" rev-parse --short HEAD 2>/dev/null || echo "cây làm việc").

 -- $maintainer  $(date -R)
EOF
gzip -9n "$stage/usr/share/doc/$PKG/changelog.Debian"
chmod 644 "$stage/usr/share/doc/$PKG/changelog.Debian.gz"

# --------------------------------------------------------------------------
# Phần điều khiển của gói
# --------------------------------------------------------------------------
for s in postinst prerm postrm; do
    install -m 755 "$src/packaging/deb/$s" "$stage/DEBIAN/$s"
done

# mktemp tạo thư mục 0700 và umask của người dựng có thể là 002; đồng bộ hết
# về 755 để gói cài ra không mang quyền lạ.
chmod 755 "$stage"
find "$stage/usr" -type d -exec chmod 755 {} +

size=$(du -ks "$stage/usr" | cut -f1)
sed -e "s|@VERSION@|$version-$revision|" \
    -e "s|@MAINTAINER@|$maintainer|" \
    -e "s|@SIZE@|$size|" \
    "$src/packaging/deb/control.in" > "$stage/DEBIAN/control"
chmod 644 "$stage/DEBIAN/control"

# md5sums: đường dẫn tính từ gốc gói, không có "./" ở đầu.
(cd "$stage" && find usr -type f -exec md5sum {} + | sort -k2) > "$stage/DEBIAN/md5sums"
chmod 644 "$stage/DEBIAN/md5sums"

# --------------------------------------------------------------------------
mkdir -p "$outdir"
deb="$outdir/${PKG}_${version}-${revision}_all.deb"
# --root-owner-group: file trong gói thuộc root:root dù dựng bằng người thường.
dpkg-deb --build --root-owner-group "$stage" "$deb" >/dev/null

echo "Đã dựng: $deb"
dpkg-deb --info "$deb" | sed -n '2,6p'
echo
echo "Cài:  sudo apt install $deb"
echo "Gỡ:   sudo apt remove $PKG"

if [ "$do_install" = 1 ]; then
    echo
    if [ "$(id -u)" = 0 ]; then
        apt-get install -y "$deb"
    elif command -v sudo >/dev/null 2>&1; then
        sudo apt-get install -y "$deb"
    else
        echo "build-deb.sh: không có sudo, tự cài giúp: apt install $deb" >&2
        exit 1
    fi
fi
