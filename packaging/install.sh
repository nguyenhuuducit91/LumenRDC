#!/bin/sh
# Cài LumenRDC vào thư mục của người dùng — không đụng /usr. Chỉ cần sudo khi
# phải cài FreeRDP hộ.
#
#   ./packaging/install.sh              cài vào ~/.local
#   ./packaging/install.sh --prefix DIR cài vào chỗ khác
#   ./packaging/install.sh --no-deps    đừng tự cài FreeRDP, chỉ cảnh báo
#   ./packaging/install.sh --no-alias   đừng đụng vào ~/.bashrc, ~/.zshrc
#   ./packaging/install.sh --fonts      cài luôn fonts-selawik, khỏi hỏi
#   ./packaging/install.sh --no-fonts   đừng hỏi chuyện font
#   ./packaging/install.sh --uninstall  gỡ ra, trả lại như cũ
#
# Thiếu FreeRDP thì script tự gọi "apt install freerdp-x11" (cần sudo).
# Có sẵn rồi thì bỏ qua, không cài lại.
#
# Cài những gì:
#   <prefix>/bin/lumenrdc                               launcher
#   <prefix>/bin/mstsc                                  symlink, cho quen tay
#   <data>/lumenrdc/lumenrdc_app/                       mã nguồn
#   <data>/applications/io.github.nguyenhuuducit91.LumenRDC.desktop     mục trong menu
#   <data>/icons/hicolor/scalable/apps/…                biểu tượng ứng dụng
#   <data>/icons/hicolor/scalable/mimetypes/…           biểu tượng file .rdp
#   <data>/mime/packages/io.github.nguyenhuuducit91.LumenRDC.xml        kiểu MIME application/x-rdp
#   ~/.bashrc, ~/.zshrc                                 alias lumenrdc → launcher

set -eu

APP_ID="io.github.nguyenhuuducit91.LumenRDC"
MIME_TYPE="application/x-rdp"
ALIAS_NAME="lumenrdc"
# Lệnh phụ: mstsc là tên chương trình tương ứng trên Windows, giữ lại cho
# người quen tay. Chỉ là symlink trỏ về launcher chính.
COMPAT_NAME="mstsc"
ALIAS_BEGIN="# >>> LumenRDC alias >>>"
ALIAS_END="# <<< LumenRDC alias <<<"
# Dấu của bản 0.x, để lúc gỡ còn dọn được khối alias cũ.
OLD_ALIAS_BEGIN="# >>> mstsc alias >>>"
OLD_ALIAS_END="# <<< mstsc alias <<<"

src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

# Phần trợ giúp chính là khối chú thích ở đầu file, khỏi phải viết hai lần.
usage() { awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; }

prefix=""
action="install"
deps=1
alias_rc=1
fonts="ask"
while [ $# -gt 0 ]; do
    case $1 in
        --uninstall|-u) action="uninstall" ;;
        --no-deps)      deps=0 ;;
        --no-alias)     alias_rc=0 ;;
        --fonts)        fonts="yes" ;;
        --no-fonts)     fonts="no" ;;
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

pkgdir=$datadir/lumenrdc
launcher=$bindir/lumenrdc
compat=$bindir/$COMPAT_NAME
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
# Alias trong shell. Launcher nằm ở ~/.local/bin, mà thư mục đó không phải máy
# nào cũng có sẵn trong PATH; alias cho chắc là gõ "mstsc" là chạy.
#
# Khối alias được kẹp giữa hai dòng đánh dấu để lúc gỡ biết chính xác phải xoá
# từ đâu tới đâu, và cài lại nhiều lần cũng không sinh ra bản trùng.
# --------------------------------------------------------------------------
rc_files() {
    for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
        [ -f "$rc" ] && echo "$rc"
    done
}

# Xoá khối alias (nếu có) khỏi $1, ghi phần còn lại ra stdout. Nhận cả dấu của
# bản 0.x để nâng cấp không để lại alias mồ côi trỏ vào launcher đã xoá.
strip_alias_block() {
    awk -v b="$ALIAS_BEGIN" -v e="$ALIAS_END" \
        -v ob="$OLD_ALIAS_BEGIN" -v oe="$OLD_ALIAS_END" '
        $0 == b || $0 == ob { skip = 1; next }
        $0 == e || $0 == oe { skip = 0; next }
        !skip
    ' "$1"
}

has_alias_block() {
    grep -Fqx "$ALIAS_BEGIN" "$1" || grep -Fqx "$OLD_ALIAS_BEGIN" "$1"
}

remove_alias() {
    for rc in $(rc_files); do
        has_alias_block "$rc" || continue
        tmp=$(mktemp)
        strip_alias_block "$rc" > "$tmp"
        cat "$tmp" > "$rc"
        rm -f "$tmp"
        echo "  ✓ Đã bỏ alias $ALIAS_NAME khỏi $rc"
    done
}

add_alias() {
    found=0
    for rc in $(rc_files); do
        found=1
        tmp=$(mktemp)
        if has_alias_block "$rc"; then
            strip_alias_block "$rc" > "$tmp"
        else
            cat "$rc" > "$tmp"
        fi
        {
            echo "$ALIAS_BEGIN"
            echo "alias $ALIAS_NAME='$launcher'"
            echo "$ALIAS_END"
        } >> "$tmp"
        cat "$tmp" > "$rc"
        rm -f "$tmp"
        echo "  ✓ alias $ALIAS_NAME → $launcher  ($rc)"
    done
    [ "$found" = 1 ] || warn "Không thấy ~/.bashrc hay ~/.zshrc — chưa thêm alias được."
}

# --------------------------------------------------------------------------
# Gỡ cài đặt
# --------------------------------------------------------------------------
if [ "$action" = "uninstall" ]; then
    rm -rf "$pkgdir" "$datadir/mstsc"
    rm -f "$launcher" "$compat" "$desktop" "$appicon" "$mimeicon" "$mimexml"
    # Dọn nốt dấu vết bản 0.x (tên cũ là mstsc) nếu còn.
    rm -f "$datadir/applications/com.vietis.mstsc.desktop" \
          "$datadir/icons/hicolor/scalable/apps/com.vietis.mstsc.svg" \
          "$datadir/mime/packages/com.vietis.mstsc.xml"
    remove_alias

    # Bỏ dòng "mở .rdp bằng ứng dụng này" nếu chính ta đã ghi vào.
    mimeapps=${XDG_CONFIG_HOME:-$HOME/.config}/mimeapps.list
    if [ -f "$mimeapps" ] && grep -q "$APP_ID.desktop" "$mimeapps"; then
        tmp=$(mktemp)
        grep -v "^${MIME_TYPE}=${APP_ID}\.desktop;\{0,1\}$" "$mimeapps" > "$tmp" || true
        cat "$tmp" > "$mimeapps"
        rm -f "$tmp"
    fi

    refresh_databases
    echo "Đã gỡ LumenRDC. File .rdp trở lại kiểu MIME cũ của hệ thống."
    echo "Alias $ALIAS_NAME chỉ mất hẳn ở shell mới, hoặc gõ: unalias $ALIAS_NAME"
    echo "Cấu hình vẫn còn ở ~/.config/lumenrdc và mật khẩu vẫn nằm trong keyring;"
    echo "muốn sạch hẳn thì xoá thủ công."
    exit 0
fi

# --------------------------------------------------------------------------
# Kiểm tra phụ thuộc — thiếu thì báo, nhưng vẫn cài (cài xong bổ sung được).
# --------------------------------------------------------------------------
warnings=0
warn() { echo "  ! $*" >&2; warnings=$((warnings + 1)); }

python=${LUMENRDC_PYTHON:-${MSTSC_PYTHON:-python3}}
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

# Phiên bản FreeRDP quyết định đường truyền mật khẩu: bản 3 nhận cả dòng lệnh
# qua /args-from:stdin, bản 2 chỉ nhận mỗi mật khẩu qua /from-stdin. Cả hai đều
# chạy được (freerdp.py tự chọn nhánh), nhưng nói ra để ai gặp lỗi còn biết
# mình đang ở nhánh nào.
freerdp_binary() {
    for b in $FREERDP_BINS; do
        if command -v "$b" >/dev/null 2>&1; then
            echo "$b"
            return 0
        fi
    done
    return 1
}

freerdp_major() {
    "$1" --version 2>/dev/null |
        sed -n 's/.*[Vv]ersion \([0-9][0-9]*\).*/\1/p' | head -1
}

if have_freerdp; then
    rdp_bin=$(freerdp_binary)
    rdp_major=$(freerdp_major "$rdp_bin")
    if [ -z "$rdp_major" ]; then
        warn "$rdp_bin không báo phiên bản; ứng dụng sẽ tự dò lúc chạy."
    elif [ "$rdp_major" -ge 3 ] 2>/dev/null; then
        echo "  ✓ $rdp_bin — FreeRDP $rdp_major, mật khẩu đi qua /args-from:stdin."
    elif [ "$rdp_major" = 2 ]; then
        echo "  ✓ $rdp_bin — FreeRDP 2, không có /args-from:stdin nên mật khẩu"
        echo "    đi qua /from-stdin. Vẫn kín, chỉ là nhánh cũ hơn."
    else
        warn "$rdp_bin là FreeRDP $rdp_major — quá cũ, cần bản 2 trở lên."
        warn "Nâng cấp: sudo apt install freerdp3-x11"
    fi
fi

# --------------------------------------------------------------------------
# Font Selawik — bản MIT của Microsoft khớp metric Segoe UI, có nó thì giao
# diện gần như trùng khít mstsc. Không bắt buộc: style.css đã khai chuỗi lùi
# Noto Sans / Cantarell.
# --------------------------------------------------------------------------
FONT_PKG="fonts-selawik"

have_selawik() {
    command -v fc-list >/dev/null 2>&1 || return 1
    fc-list 2>/dev/null | grep -qi selawik
}

# Hỏi có/không. Không có bàn phím (chạy trong script, CI) thì coi như "không" —
# cài đặt không được treo chờ ai đó gõ phím.
ask_yes_no() {
    [ -t 0 ] || return 1
    printf "  ? %s [y/N] " "$1"
    read -r reply || return 1
    case $reply in
        [yY]|[yY][eE][sS]) return 0 ;;
        *) return 1 ;;
    esac
}

if [ "$fonts" = "no" ] || have_selawik || ! command -v apt-get >/dev/null 2>&1; then
    :
elif ! apt-cache show "$FONT_PKG" >/dev/null 2>&1; then
    # Nhiều bản Ubuntu không đóng gói Selawik (26.04 chẳng hạn) — chỉ mách
    # đường, không tự tải file từ Internet về máy người dùng.
    echo "  · Kho apt không có $FONT_PKG. Muốn giao diện khớp Segoe UI hơn nữa"
    echo "    thì tải Selawik (giấy phép MIT) ở github.com/microsoft/Selawik"
    echo "    rồi chép .ttf vào ~/.local/share/fonts."
else
    want=$fonts
    if [ "$want" = "ask" ]; then
        if ask_yes_no "Cài $FONT_PKG để giao diện khớp Segoe UI của Windows?"; then
            want="yes"
        else
            want="no"
        fi
    fi
    if [ "$want" = "yes" ]; then
        if as_root apt-get install -y "$FONT_PKG"; then
            echo "  ✓ Đã cài $FONT_PKG."
        else
            warn "Không cài được $FONT_PKG; giao diện vẫn chạy với font lùi."
        fi
    fi
fi

# --------------------------------------------------------------------------
# Chép file
# --------------------------------------------------------------------------
mkdir -p "$bindir" "$pkgdir" \
         "$datadir/applications" \
         "$datadir/icons/hicolor/scalable/apps" \
         "$datadir/icons/hicolor/scalable/mimetypes" \
         "$datadir/mime/packages"

rm -rf "$pkgdir/lumenrdc_app"
cp -R "$src/lumenrdc_app" "$pkgdir/lumenrdc_app"
find "$pkgdir/lumenrdc_app" -name __pycache__ -type d -prune -exec rm -rf {} +

install -m 755 "$src/lumenrdc" "$launcher"
# Lệnh phụ mstsc: symlink chứ không chép, để hai cái không bao giờ lệch bản.
ln -sf "$launcher" "$compat"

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

if [ "$alias_rc" = 1 ]; then
    add_alias
fi

# --------------------------------------------------------------------------
echo
echo "Đã cài LumenRDC:"
echo "  lệnh          $launcher"
echo "  lệnh phụ      $compat  (tên quen của Windows)"
if [ "$alias_rc" = 1 ]; then
    echo "  alias         $ALIAS_NAME  (~/.bashrc, ~/.zshrc)"
fi
echo "  mã nguồn      $pkgdir/lumenrdc_app"
echo "  menu          $desktop"
echo "  kiểu MIME     $MIME_TYPE  (*.rdp)"
echo

case ":$PATH:" in
    *":$bindir:"*) ;;
    *) if [ "$alias_rc" = 1 ]; then
           echo "$bindir không có trong PATH; alias $ALIAS_NAME đang gánh phần đó."
           echo "Muốn dùng cả trong script thì thêm vào ~/.profile:"
           echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
       else
           warn "$bindir không có trong PATH — gõ '$ALIAS_NAME' sẽ không chạy."
           warn "Thêm vào ~/.profile:  export PATH=\"\$HOME/.local/bin:\$PATH\""
       fi ;;
esac

if [ "$warnings" -gt 0 ]; then
    echo
    echo "Cài xong nhưng có $warnings cảnh báo ở trên." >&2
fi

echo "Chạy thử:  $launcher"
if [ "$alias_rc" = 1 ]; then
    echo "Mở terminal mới (hoặc: . ~/.bashrc) rồi gõ '$ALIAS_NAME' là chạy."
fi
echo "Nhấn đúp một file .rdp trong trình quản lý file cũng mở bằng ứng dụng này."
echo "Trước đây *.rdp thuộc kiểu application/x-remmina; nay là $MIME_TYPE."
echo "Muốn trả lại: $0 --uninstall"
