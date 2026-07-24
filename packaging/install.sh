#!/bin/sh
# Cài mstsc vào thư mục của người dùng — không đụng /usr. Chỉ cần sudo khi
# phải cài FreeRDP hộ.
#
#   ./packaging/install.sh              cài vào ~/.local
#   ./packaging/install.sh --prefix DIR cài vào chỗ khác
#   ./packaging/install.sh --no-deps    đừng tự cài FreeRDP, chỉ cảnh báo
#   ./packaging/install.sh --uninstall  gỡ ra, trả lại như cũ
#
# Thiếu FreeRDP thì script tự gọi "apt install freerdp-x11" (cần sudo).
# Có sẵn rồi thì bỏ qua, không cài lại.
#
# Cài những gì:
#   <prefix>/bin/mstsc                                  launcher
#   <data>/mstsc/mstsc_app/                             mã nguồn
#   <data>/applications/com.vietis.mstsc.desktop        mục trong menu
#   <data>/icons/hicolor/scalable/apps/…                biểu tượng ứng dụng
#   <data>/icons/hicolor/scalable/mimetypes/…           biểu tượng file .rdp
#   <data>/mime/packages/com.vietis.mstsc.xml           kiểu MIME application/x-rdp

set -eu

APP_ID="com.vietis.mstsc"
MIME_TYPE="application/x-rdp"

src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

# Phần trợ giúp chính là khối chú thích ở đầu file, khỏi phải viết hai lần.
usage() { awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; }

prefix=""
action="install"
deps=1
while [ $# -gt 0 ]; do
    case $1 in
        --uninstall|-u) action="uninstall" ;;
        --no-deps)      deps=0 ;;
        --prefix=*)     prefix=${1#--prefix=} ;;
        --prefix)
            shift
            [ $# -gt 0 ] || { echo "install.sh: --prefix cần một thư mục" >&2; exit 2; }
            prefix=$1 ;;
        --help|-h)      usage; exit 0 ;;
        *)              echo "install.sh: tham số lạ: $1" >&2; exit 2 ;;
    esac
    shift
done

if [ -n "$prefix" ]; then
    bindir=$prefix/bin
    datadir=$prefix/share
else
    bindir=$HOME/.local/bin
    datadir=${XDG_DATA_HOME:-$HOME/.local/share}
fi

pkgdir=$datadir/mstsc
launcher=$bindir/mstsc
desktop=$datadir/applications/$APP_ID.desktop
appicon=$datadir/icons/hicolor/scalable/apps/$APP_ID.svg
mimeicon=$datadir/icons/hicolor/scalable/mimetypes/application-x-rdp.svg
mimexml=$datadir/mime/packages/$APP_ID.xml

# --------------------------------------------------------------------------
# Nạp lại các cơ sở dữ liệu của desktop. Thiếu công cụ nào thì bỏ qua công cụ
# đó — chỉ là menu/biểu tượng cập nhật chậm hơn, không phải lỗi cài đặt.
# --------------------------------------------------------------------------
refresh_databases() {
    if command -v update-mime-database >/dev/null 2>&1 && [ -d "$datadir/mime" ]; then
        update-mime-database "$datadir/mime" || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1 && [ -d "$datadir/applications" ]; then
        update-desktop-database "$datadir/applications" || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1 && [ -d "$datadir/icons/hicolor" ]; then
        gtk-update-icon-cache -q -t -f "$datadir/icons/hicolor" || true
    fi
}

# --------------------------------------------------------------------------
# Gỡ cài đặt
# --------------------------------------------------------------------------
if [ "$action" = "uninstall" ]; then
    rm -rf "$pkgdir"
    rm -f "$launcher" "$desktop" "$appicon" "$mimeicon" "$mimexml"

    # Bỏ dòng "mở .rdp bằng ứng dụng này" nếu chính ta đã ghi vào.
    mimeapps=${XDG_CONFIG_HOME:-$HOME/.config}/mimeapps.list
    if [ -f "$mimeapps" ] && grep -q "$APP_ID.desktop" "$mimeapps"; then
        tmp=$(mktemp)
        grep -v "^${MIME_TYPE}=${APP_ID}\.desktop;\{0,1\}$" "$mimeapps" > "$tmp" || true
        cat "$tmp" > "$mimeapps"
        rm -f "$tmp"
    fi

    refresh_databases
    echo "Đã gỡ mstsc. File .rdp trở lại kiểu MIME cũ của hệ thống."
    echo "Cấu hình vẫn còn ở ~/.config/mstsc và mật khẩu vẫn nằm trong keyring;"
    echo "muốn sạch hẳn thì xoá thủ công."
    exit 0
fi

# --------------------------------------------------------------------------
# Kiểm tra phụ thuộc — thiếu thì báo, nhưng vẫn cài (cài xong bổ sung được).
# --------------------------------------------------------------------------
warnings=0
warn() { echo "  ! $*" >&2; warnings=$((warnings + 1)); }

python=${MSTSC_PYTHON:-python3}
if ! command -v "$python" >/dev/null 2>&1; then
    warn "Không có $python. Cài: sudo apt install python3"
elif ! "$python" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    warn "$python quá cũ, cần Python 3.10 trở lên."
fi

if command -v "$python" >/dev/null 2>&1 &&
   ! "$python" -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' \
     >/dev/null 2>&1; then
    warn "Thiếu GTK 3 cho Python. Cài: sudo apt install python3-gi gir1.2-gtk-3.0"
fi

# FreeRDP: có sẵn thì thôi, thiếu thì cài — apt gọi tên gói khác nhau tuỳ bản
# phát hành, thử lần lượt cho tới khi có một cái tồn tại trong kho.
FREERDP_BINS="xfreerdp3 xfreerdp sdl-freerdp3 sdl-freerdp wlfreerdp3 wlfreerdp"
FREERDP_PKGS="freerdp3-x11 freerdp2-x11 freerdp-x11"

have_freerdp() {
    for b in $FREERDP_BINS; do
        command -v "$b" >/dev/null 2>&1 && return 0
    done
    return 1
}

# Chạy lệnh cần quyền quản trị: là root rồi thì chạy thẳng, không thì mượn sudo.
as_root() {
    if [ "$(id -u)" = 0 ]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1; then
        sudo "$@"
    else
        return 127
    fi
}

install_freerdp() {
    command -v apt-get >/dev/null 2>&1 || return 1
    for p in $FREERDP_PKGS; do
        apt-cache show "$p" >/dev/null 2>&1 || continue
        echo "  → Thiếu FreeRDP, đang cài $p (có thể hỏi mật khẩu sudo)…"
        as_root apt-get install -y "$p" || return 1
        hash -r 2>/dev/null || true
        return 0
    done
    return 1
}

if have_freerdp; then
    :
elif [ "$deps" = 0 ]; then
    warn "Không có FreeRDP — giao diện chạy được nhưng chưa kết nối được."
    warn "Cài: sudo apt install freerdp3-x11   (hoặc freerdp2-x11, freerdp-x11)"
elif install_freerdp && have_freerdp; then
    echo "  ✓ Đã cài FreeRDP."
else
    warn "Không cài được FreeRDP tự động — giao diện chạy được nhưng chưa kết nối được."
    warn "Cài tay: sudo apt install freerdp3-x11   (hoặc freerdp2-x11, freerdp-x11)"
fi

# --------------------------------------------------------------------------
# Chép file
# --------------------------------------------------------------------------
mkdir -p "$bindir" "$pkgdir" \
         "$datadir/applications" \
         "$datadir/icons/hicolor/scalable/apps" \
         "$datadir/icons/hicolor/scalable/mimetypes" \
         "$datadir/mime/packages"

rm -rf "$pkgdir/mstsc_app"
cp -R "$src/mstsc_app" "$pkgdir/mstsc_app"
find "$pkgdir/mstsc_app" -name __pycache__ -type d -prune -exec rm -rf {} +

install -m 755 "$src/mstsc" "$launcher"

# Ghi đường dẫn tuyệt đối vào Exec: phiên desktop không phải lúc nào cũng có
# ~/.local/bin trong PATH, mà .desktop hỏng thì chỉ hiện "không mở được".
sed "s|@EXEC@|$launcher|g" "$src/packaging/$APP_ID.desktop" > "$desktop"
chmod 644 "$desktop"

install -m 644 "$src/packaging/icons/$APP_ID.svg" "$appicon"
install -m 644 "$src/packaging/icons/application-x-rdp.svg" "$mimeicon"
install -m 644 "$src/packaging/$APP_ID.xml" "$mimexml"

refresh_databases

# Nhấn đúp file .rdp thì mở bằng ứng dụng này.
if command -v xdg-mime >/dev/null 2>&1; then
    xdg-mime default "$APP_ID.desktop" "$MIME_TYPE" || true
fi

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$desktop" || warn "desktop-file-validate có phàn nàn ở trên."
fi

# --------------------------------------------------------------------------
echo
echo "Đã cài mstsc:"
echo "  lệnh          $launcher"
echo "  mã nguồn      $pkgdir/mstsc_app"
echo "  menu          $desktop"
echo "  kiểu MIME     $MIME_TYPE  (*.rdp)"
echo

case ":$PATH:" in
    *":$bindir:"*) ;;
    *) warn "$bindir không có trong PATH — gõ 'mstsc' sẽ không chạy."
       warn "Thêm vào ~/.profile:  export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac

if [ "$warnings" -gt 0 ]; then
    echo
    echo "Cài xong nhưng có $warnings cảnh báo ở trên." >&2
fi

echo "Chạy thử:  $launcher"
echo "Nhấn đúp một file .rdp trong trình quản lý file cũng mở bằng ứng dụng này."
echo "Trước đây *.rdp thuộc kiểu application/x-remmina; nay là $MIME_TYPE."
echo "Muốn trả lại: $0 --uninstall"
