#!/bin/sh
# Install LumenRDC into the user's home — without touching /usr. sudo is only
# needed when installing FreeRDP on your behalf.
#
#   ./packaging/install.sh              install into ~/.local
#   ./packaging/install.sh --prefix DIR install somewhere else
#   ./packaging/install.sh --no-deps    don't auto-install FreeRDP, just warn
#   ./packaging/install.sh --no-alias   don't touch ~/.bashrc, ~/.zshrc
#   ./packaging/install.sh --fonts      also install fonts-selawik, without asking
#   ./packaging/install.sh --no-fonts   don't ask about fonts
#   ./packaging/install.sh --no-hide-xfreerdp  keep the "xfreerdp" icon in the menu
#   ./packaging/install.sh --uninstall  remove it, putting things back
#   ./packaging/install.sh --uninstall --purge-deps   also remove the apt packages it installed
#   ./packaging/install.sh --uninstall --keep-deps    keep them, without asking
#
# If FreeRDP is missing the script runs "apt install freerdp-x11" itself (needs
# sudo). If it's already present it's skipped, not reinstalled. The apt packages
# the script installs (FreeRDP, fonts-selawik) are recorded; on uninstall it asks
# whether to remove them too — removing only the packages the script installed,
# not ones that were already present.
#
# What it installs:
#   <prefix>/bin/lumenrdc                               launcher
#   <prefix>/bin/mstsc                                  symlink, for habit
#   <data>/lumenrdc/lumenrdc_app/                       source code
#   <data>/applications/io.github.nguyenhuuducit91.LumenRDC.desktop     menu entry
#   <data>/icons/hicolor/scalable/apps/…                app icon
#   <data>/icons/hicolor/scalable/mimetypes/…           .rdp file icon
#   <data>/mime/packages/io.github.nguyenhuuducit91.LumenRDC.xml        application/x-rdp MIME type
#   ~/.bashrc, ~/.zshrc                                 lumenrdc alias → launcher

set -eu

APP_ID="io.github.nguyenhuuducit91.LumenRDC"
MIME_TYPE="application/x-rdp"
ALIAS_NAME="lumenrdc"
# Secondary command: mstsc is the corresponding Windows program name, kept for
# habit. Just a symlink pointing at the main launcher.
COMPAT_NAME="mstsc"
ALIAS_BEGIN="# >>> LumenRDC alias >>>"
ALIAS_END="# <<< LumenRDC alias <<<"
# The 0.x marker, so uninstall can still clean up the old alias block.
OLD_ALIAS_BEGIN="# >>> mstsc alias >>>"
OLD_ALIAS_END="# <<< mstsc alias <<<"

src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

# The help text is the comment block at the top of the file, so it isn't written twice.
usage() { awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; }

prefix=""
action="install"
deps=1
alias_rc=1
fonts="ask"
hide_xfreerdp=1
purge_deps="ask"          # on uninstall: ask | yes (--purge-deps) | no (--keep-deps)
while [ $# -gt 0 ]; do
    case $1 in
        --uninstall|-u) action="uninstall" ;;
        --no-deps)      deps=0 ;;
        --no-alias)     alias_rc=0 ;;
        --fonts)        fonts="yes" ;;
        --no-fonts)     fonts="no" ;;
        --no-hide-xfreerdp) hide_xfreerdp=0 ;;
        --purge-deps)   purge_deps="yes" ;;
        --keep-deps)    purge_deps="no" ;;
        --prefix=*)     prefix=${1#--prefix=} ;;
        --prefix)
            shift
            [ $# -gt 0 ] || { echo "install.sh: --prefix needs a directory" >&2; exit 2; }
            prefix=$1 ;;
        --help|-h)      usage; exit 0 ;;
        *)              echo "install.sh: unknown argument: $1" >&2; exit 2 ;;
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
# The list of apt packages this script installed (one package name per line).
# Kept in pkgdir so uninstall removes them for the matching prefix; read it
# before removing pkgdir.
apt_manifest=$pkgdir/apt-installed
desktop=$datadir/applications/$APP_ID.desktop
appicon=$datadir/icons/hicolor/scalable/apps/$APP_ID.svg
mimeicon=$datadir/icons/hicolor/scalable/mimetypes/application-x-rdp.svg
mimexml=$datadir/mime/packages/$APP_ID.xml
# The FreeRDP package installs /usr/share/applications/xfreerdp.desktop, showing
# an "xfreerdp" command-line icon in the menu. LumenRDC is already a wrapper for
# it, so hide it by default: write a .desktop with the same name (same ID) into
# the user's directory — per the XDG spec, a file in $XDG_DATA_HOME overrides the
# system one — a verbatim copy with NoDisplay added. It doesn't touch /usr, so a
# FreeRDP package upgrade can't overwrite it.
FREERDP_DESKTOP_IDS="xfreerdp.desktop"
system_app_dirs="/usr/share/applications /usr/local/share/applications"
freerdp_override=$datadir/applications/xfreerdp.desktop

# --------------------------------------------------------------------------
# Refresh the desktop databases. If a tool is missing, skip it — the menu/icons
# just update more slowly, it's not an install failure.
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
# Hide the FreeRDP package's "xfreerdp" icon from the app menu. Don't edit files
# in /usr: write a .desktop with the same ID into $datadir/applications (an XDG
# override), a verbatim copy that's guaranteed to have NoDisplay=true. If the
# original is already hidden, do nothing.
# --------------------------------------------------------------------------
hide_freerdp_launchers() {
    for id in $FREERDP_DESKTOP_IDS; do
        sys=""
        for d in $system_app_dirs; do
            [ -f "$d/$id" ] && { sys="$d/$id"; break; }
        done
        [ -n "$sys" ] || continue

        override=$datadir/applications/$id
        # If the original is already NoDisplay=true, no override needed.
        grep -qiE '^NoDisplay[[:space:]]*=[[:space:]]*true' "$sys" && continue

        tmp=$(mktemp)
        if grep -qiE '^NoDisplay[[:space:]]*=' "$sys"; then
            sed 's/^[Nn]o[Dd]isplay[[:space:]]*=.*/NoDisplay=true/' "$sys" > "$tmp"
        else
            # Insert NoDisplay=true right after the first [Desktop Entry] group.
            awk 'BEGIN{done=0} {print} /^\[Desktop Entry\]/ && !done {print "NoDisplay=true"; done=1}' \
                "$sys" > "$tmp"
        fi
        cat "$tmp" > "$override"
        rm -f "$tmp"
        chmod 644 "$override"
        echo "  ✓ Hid the $id icon from the menu ($override)"
    done
}

# --------------------------------------------------------------------------
# apt packages: run with admin rights, remember what was installed, remove
# exactly those.
# --------------------------------------------------------------------------

# Run a command that needs admin rights: as root run it directly, otherwise borrow sudo.
as_root() {
    if [ "$(id -u)" = 0 ]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1; then
        sudo "$@"
    else
        return 127
    fi
}

# Record a just-installed package name in the manifest, avoiding duplicates. This
# way uninstall touches only the packages the script installed, not ones the user
# already had.
record_apt_pkg() {
    mkdir -p "$pkgdir"
    if [ ! -f "$apt_manifest" ] || ! grep -Fqx "$1" "$apt_manifest"; then
        echo "$1" >> "$apt_manifest"
    fi
}

# Ask yes/no. With no keyboard (running in a script, CI) treat it as "no" — the
# install must not hang waiting for someone to press a key.
ask_yes_no() {
    [ -t 0 ] || return 1
    printf "  ? %s [y/N] " "$1"
    read -r reply || return 1
    case $reply in
        [yY]|[yY][eE][sS]) return 0 ;;
        *) return 1 ;;
    esac
}

# Remove the apt packages recorded in the manifest. $1 = ask|yes|no.
purge_recorded_deps() {
    mode=$1
    [ "$mode" = "no" ] && return 0
    [ -f "$apt_manifest" ] || return 0

    # Keep only packages still actually installed; skip ones that are gone.
    pending=""
    while IFS= read -r pkg; do
        [ -n "$pkg" ] || continue
        if command -v dpkg-query >/dev/null 2>&1; then
            dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null |
                grep -q "install ok installed" || continue
        fi
        pending="$pending $pkg"
    done < "$apt_manifest"

    pending=$(echo "$pending" | sed 's/^ *//')
    if [ -z "$pending" ]; then
        return 0
    fi

    echo
    echo "apt packages LumenRDC installed for you earlier:"
    for pkg in $pending; do echo "    - $pkg"; done

    if [ "$mode" = "ask" ]; then
        echo "  (shared packages like python3-gi, gir1.2-gtk-3.0 aren't listed here"
        echo "   and aren't touched.)"
        ask_yes_no "Remove the packages above too?" || {
            echo "  · Keeping them. To remove later: sudo apt remove$( for p in $pending; do printf ' %s' "$p"; done)"
            return 0
        }
    fi

    if ! command -v apt-get >/dev/null 2>&1; then
        warn "No apt-get to remove packages; remove manually: sudo apt remove$pending"
        return 0
    fi

    # -y when explicitly requested (--purge-deps) or when there's no keyboard;
    # when asking yes/no, let apt show the list again for a second confirmation —
    # removing a system package by mistake is no joke.
    # shellcheck disable=SC2086
    if [ "$mode" = "yes" ] || [ ! -t 0 ]; then
        as_root apt-get remove -y $pending && echo "  ✓ Removed:$pending"
    else
        as_root apt-get remove $pending && echo "  ✓ Removed:$pending"
    fi || warn "Package removal failed; remove manually: sudo apt remove$pending"

    # Clean up any orphaned libraries pulled in (libfreerdp… if nothing else uses them).
    if command -v apt-get >/dev/null 2>&1 && ask_yes_no "Also clean up dependencies no longer used (apt autoremove)?"; then
        as_root apt-get autoremove -y || true
    fi
}

# --------------------------------------------------------------------------
# Shell alias. The launcher lives in ~/.local/bin, and that directory isn't
# always on PATH; the alias makes sure typing "mstsc" works.
#
# The alias block is fenced between two marker lines so uninstall knows exactly
# what to remove, and reinstalling several times doesn't produce duplicates.
# --------------------------------------------------------------------------
rc_files() {
    for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
        [ -f "$rc" ] && echo "$rc"
    done
}

# Strip the alias block (if any) from $1, writing the rest to stdout. Also accepts
# the 0.x markers so an upgrade doesn't leave an orphaned alias pointing at a
# removed launcher.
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
        echo "  ✓ Removed the $ALIAS_NAME alias from $rc"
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
    [ "$found" = 1 ] || warn "No ~/.bashrc or ~/.zshrc found — couldn't add the alias."
}

# --------------------------------------------------------------------------
# Uninstall
# --------------------------------------------------------------------------
if [ "$action" = "uninstall" ]; then
    warnings=0
    warn() { echo "  ! $*" >&2; warnings=$((warnings + 1)); }

    # Remove the apt packages installed for you BEFORE deleting pkgdir — the manifest is in it.
    purge_recorded_deps "$purge_deps"

    rm -rf "$pkgdir" "$datadir/mstsc"
    rm -f "$launcher" "$compat" "$desktop" "$appicon" "$mimeicon" "$mimexml"
    # Remove the xfreerdp-hiding .desktop we wrote at install time (if any) —
    # restoring the FreeRDP package's icon to the menu.
    if [ -f "$freerdp_override" ] &&
       grep -qiE '^NoDisplay[[:space:]]*=[[:space:]]*true' "$freerdp_override"; then
        rm -f "$freerdp_override"
    fi
    # Clean up any 0.x remnants (the old name was mstsc) if present.
    rm -f "$datadir/applications/com.vietis.mstsc.desktop" \
          "$datadir/icons/hicolor/scalable/apps/com.vietis.mstsc.svg" \
          "$datadir/mime/packages/com.vietis.mstsc.xml"
    remove_alias

    # Remove the "open .rdp with this app" line if we're the one who wrote it.
    mimeapps=${XDG_CONFIG_HOME:-$HOME/.config}/mimeapps.list
    if [ -f "$mimeapps" ] && grep -q "$APP_ID.desktop" "$mimeapps"; then
        tmp=$(mktemp)
        grep -v "^${MIME_TYPE}=${APP_ID}\.desktop;\{0,1\}$" "$mimeapps" > "$tmp" || true
        cat "$tmp" > "$mimeapps"
        rm -f "$tmp"
    fi

    refresh_databases
    echo "Removed LumenRDC. .rdp files revert to the system's old MIME type."
    echo "The $ALIAS_NAME alias only goes away in a new shell, or type: unalias $ALIAS_NAME"
    if [ "$purge_deps" = "no" ]; then
        echo "The apt packages (FreeRDP…) are kept; to remove them: re-run with --purge-deps."
    fi
    echo "Your config is still in ~/.config/lumenrdc and passwords are still in the keyring;"
    echo "delete them manually for a clean sweep."
    exit 0
fi

# --------------------------------------------------------------------------
# Dependency check — warn if missing, but still install (you can add them later).
# --------------------------------------------------------------------------
warnings=0
warn() { echo "  ! $*" >&2; warnings=$((warnings + 1)); }

python=${LUMENRDC_PYTHON:-${MSTSC_PYTHON:-python3}}
if ! command -v "$python" >/dev/null 2>&1; then
    warn "No $python. Install: sudo apt install python3"
elif ! "$python" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    warn "$python is too old, Python 3.10 or newer is required."
fi

if command -v "$python" >/dev/null 2>&1 &&
   ! "$python" -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' \
     >/dev/null 2>&1; then
    warn "GTK 3 for Python is missing. Install: sudo apt install python3-gi gir1.2-gtk-3.0"
fi

# FreeRDP: if present, leave it; if missing, install it — apt names the package
# differently across releases, so try each until one exists in the repos.
FREERDP_BINS="xfreerdp3 xfreerdp sdl-freerdp3 sdl-freerdp wlfreerdp3 wlfreerdp"
FREERDP_PKGS="freerdp3-x11 freerdp2-x11 freerdp-x11"

have_freerdp() {
    for b in $FREERDP_BINS; do
        command -v "$b" >/dev/null 2>&1 && return 0
    done
    return 1
}

# as_root, record_apt_pkg, ask_yes_no are defined near the top (shared with the
# uninstall branch).

install_freerdp() {
    command -v apt-get >/dev/null 2>&1 || return 1
    for p in $FREERDP_PKGS; do
        apt-cache show "$p" >/dev/null 2>&1 || continue
        echo "  → FreeRDP missing, installing $p (may ask for your sudo password)…"
        as_root apt-get install -y "$p" || return 1
        record_apt_pkg "$p"
        hash -r 2>/dev/null || true
        return 0
    done
    return 1
}

if have_freerdp; then
    :
elif [ "$deps" = 0 ]; then
    warn "No FreeRDP — the interface runs but can't connect yet."
    warn "Install: sudo apt install freerdp3-x11   (or freerdp2-x11, freerdp-x11)"
elif install_freerdp && have_freerdp; then
    echo "  ✓ Installed FreeRDP."
else
    warn "Couldn't install FreeRDP automatically — the interface runs but can't connect yet."
    warn "Install manually: sudo apt install freerdp3-x11   (or freerdp2-x11, freerdp-x11)"
fi

# The FreeRDP version decides how the password is delivered: version 3 accepts the
# whole command line via /args-from:stdin, version 2 accepts only the password via
# /from-stdin. Both work (freerdp.py picks the branch), but state it so anyone
# hitting a problem knows which branch they're on.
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
        warn "$rdp_bin doesn't report a version; the app will probe at runtime."
    elif [ "$rdp_major" -ge 3 ] 2>/dev/null; then
        echo "  ✓ $rdp_bin — FreeRDP $rdp_major, the password goes through /args-from:stdin."
    elif [ "$rdp_major" = 2 ]; then
        echo "  ✓ $rdp_bin — FreeRDP 2, no /args-from:stdin so the password"
        echo "    goes through /from-stdin. Still private, just an older branch."
    else
        warn "$rdp_bin is FreeRDP $rdp_major — too old, version 2 or newer is required."
        warn "Upgrade: sudo apt install freerdp3-x11"
    fi
fi

# --------------------------------------------------------------------------
# The Selawik font — Microsoft's MIT release that matches Segoe UI's metrics;
# with it the interface is nearly identical to mstsc. Not required: style.css
# already declares a Noto Sans / Cantarell fallback chain.
# --------------------------------------------------------------------------
FONT_PKG="fonts-selawik"

have_selawik() {
    command -v fc-list >/dev/null 2>&1 || return 1
    fc-list 2>/dev/null | grep -qi selawik
}

if [ "$fonts" = "no" ] || have_selawik || ! command -v apt-get >/dev/null 2>&1; then
    :
elif ! apt-cache show "$FONT_PKG" >/dev/null 2>&1; then
    # Many Ubuntu releases don't package Selawik (26.04 for one) — just point the
    # way, don't download a file from the Internet onto the user's machine.
    echo "  · The apt repos don't have $FONT_PKG. For an even closer Segoe UI match,"
    echo "    download Selawik (MIT license) from github.com/microsoft/Selawik"
    echo "    and copy the .ttf into ~/.local/share/fonts."
else
    want=$fonts
    if [ "$want" = "ask" ]; then
        if ask_yes_no "Install $FONT_PKG so the interface matches Windows' Segoe UI?"; then
            want="yes"
        else
            want="no"
        fi
    fi
    if [ "$want" = "yes" ]; then
        if as_root apt-get install -y "$FONT_PKG"; then
            record_apt_pkg "$FONT_PKG"
            echo "  ✓ Installed $FONT_PKG."
        else
            warn "Couldn't install $FONT_PKG; the interface still runs with the fallback font."
        fi
    fi
fi

# --------------------------------------------------------------------------
# Copy files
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
# The mstsc secondary command: a symlink, not a copy, so the two never drift apart.
ln -sf "$launcher" "$compat"

# Write the absolute path into Exec: a desktop session doesn't always have
# ~/.local/bin on PATH, and a broken .desktop just shows "can't open".
sed "s|@EXEC@|$launcher|g" "$src/packaging/$APP_ID.desktop" > "$desktop"
chmod 644 "$desktop"

install -m 644 "$src/packaging/icons/$APP_ID.svg" "$appicon"
install -m 644 "$src/packaging/icons/application-x-rdp.svg" "$mimeicon"
install -m 644 "$src/packaging/$APP_ID.xml" "$mimexml"

if [ "$hide_xfreerdp" = 1 ]; then
    hide_freerdp_launchers
fi

refresh_databases

# Double-clicking a .rdp file opens it with this app.
if command -v xdg-mime >/dev/null 2>&1; then
    xdg-mime default "$APP_ID.desktop" "$MIME_TYPE" || true
fi

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$desktop" || warn "desktop-file-validate complained above."
fi

if [ "$alias_rc" = 1 ]; then
    add_alias
fi

# --------------------------------------------------------------------------
echo
echo "Installed LumenRDC:"
echo "  command       $launcher"
echo "  alt command   $compat  (the familiar Windows name)"
if [ "$alias_rc" = 1 ]; then
    echo "  alias         $ALIAS_NAME  (~/.bashrc, ~/.zshrc)"
fi
echo "  source        $pkgdir/lumenrdc_app"
echo "  menu          $desktop"
echo "  MIME type     $MIME_TYPE  (*.rdp)"
if [ "$hide_xfreerdp" = 1 ] && [ -f "$freerdp_override" ]; then
    echo "  hid           FreeRDP's 'xfreerdp' icon from the menu"
fi
echo

case ":$PATH:" in
    *":$bindir:"*) ;;
    *) if [ "$alias_rc" = 1 ]; then
           echo "$bindir isn't on PATH; the $ALIAS_NAME alias covers that."
           echo "To use it in scripts too, add to ~/.profile:"
           echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
       else
           warn "$bindir isn't on PATH — typing '$ALIAS_NAME' won't work."
           warn "Add to ~/.profile:  export PATH=\"\$HOME/.local/bin:\$PATH\""
       fi ;;
esac

if [ "$warnings" -gt 0 ]; then
    echo
    echo "Installed, but with $warnings warning(s) above." >&2
fi

echo "Try it:  $launcher"
if [ "$alias_rc" = 1 ]; then
    echo "Open a new terminal (or: . ~/.bashrc) then type '$ALIAS_NAME' to run it."
fi
echo "Double-clicking a .rdp file in the file manager also opens it with this app."
echo "Previously *.rdp was application/x-remmina; now it's $MIME_TYPE."
echo "To revert: $0 --uninstall"
