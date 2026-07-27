#!/bin/sh
# Package LumenRDC into a .deb for installing with apt/dpkg on Ubuntu.
#
#   ./packaging/build-deb.sh                build dist/lumenrdc_<ver>-1_all.deb
#   ./packaging/build-deb.sh --output DIR   put the .deb somewhere else
#   ./packaging/build-deb.sh --revision N   add a Debian revision number (none by default)
#   ./packaging/build-deb.sh --install      build then install it (needs sudo)
#
# The package does exactly what install.sh does, differing only in where files
# go and how dependencies are handled:
#
#                    install.sh                  .deb package
#   scope            one user (~/.local)         whole machine (/usr)
#   FreeRDP          runs apt-get install        declared in Depends, apt handles it
#   GTK, Python      only warns if missing       declared in Depends
#   menu, MIME, icon copy then call update-*      dpkg triggers run automatically
#   alias            written to ~/.bashrc/.zshrc not needed — /usr/bin is on PATH
#   uninstall        install.sh --uninstall      sudo apt remove lumenrdc
#
# No debhelper needed: a pure-data package, Architecture: all, so dpkg-deb is
# enough. Only dpkg-deb is required (the dpkg package, present on every Ubuntu).

set -eu

usage() { awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; }

src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

APP_ID="io.github.nguyenhuuducit91.LumenRDC"
PKG="lumenrdc"
# A secondary command with the corresponding Windows program name, for habit.
COMPAT="mstsc"

outdir="$src/dist"
revision=""
do_install=0
while [ $# -gt 0 ]; do
    case $1 in
        --install)      do_install=1 ;;
        --output=*)     outdir=${1#--output=} ;;
        --output|-o)
            shift
            [ $# -gt 0 ] || { echo "build-deb.sh: --output needs a directory" >&2; exit 2; }
            outdir=$1 ;;
        --revision=*)   revision=${1#--revision=} ;;
        --revision)
            shift
            [ $# -gt 0 ] || { echo "build-deb.sh: --revision needs a number" >&2; exit 2; }
            revision=$1 ;;
        --help|-h)      usage; exit 0 ;;
        *)              echo "build-deb.sh: unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

command -v dpkg-deb >/dev/null 2>&1 || {
    echo "build-deb.sh: dpkg-deb is missing. Install: sudo apt install dpkg-dev" >&2
    exit 1
}

# Take the version straight from the source so it isn't kept in two places.
version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$src/lumenrdc_app/__init__.py")
[ -n "$version" ] || { echo "build-deb.sh: couldn't read __version__" >&2; exit 1; }

# The package maintainer. Not taken from git config: every build machine would
# produce a different address, and the builder's company address isn't the
# project's identity. Override with the DEB_MAINTAINER environment variable.
maintainer=${DEB_MAINTAINER:-"Nguyen Huu Duc <nguyenhuuducit91@users.noreply.github.com>"}

# The full version: without --revision use the "native" form (just 1.0.0), and
# the .deb file name stays compact too — lumenrdc_1.0.0.deb.
full_version=$version${revision:+-$revision}

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT INT TERM

# --------------------------------------------------------------------------
# The file tree exactly as installed: /usr/bin, /usr/share/…
#
# The launcher locates the package via "<its own dir>/../share/lumenrdc", so
# placed in /usr/bin it finds /usr/share/lumenrdc/lumenrdc_app with no changes.
# --------------------------------------------------------------------------
mkdir -p "$stage/DEBIAN" \
         "$stage/usr/bin" \
         "$stage/usr/share/lumenrdc" \
         "$stage/usr/share/applications" \
         "$stage/usr/share/icons/hicolor/scalable/apps" \
         "$stage/usr/share/icons/hicolor/scalable/mimetypes" \
         "$stage/usr/share/mime/packages" \
         "$stage/usr/share/doc/$PKG"

cp -R "$src/lumenrdc_app" "$stage/usr/share/lumenrdc/lumenrdc_app"
find "$stage/usr/share/lumenrdc/lumenrdc_app" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$stage/usr/share/lumenrdc/lumenrdc_app" -type f -exec chmod 644 {} +
find "$stage/usr/share/lumenrdc/lumenrdc_app" -type d -exec chmod 755 {} +

install -m 755 "$src/lumenrdc" "$stage/usr/bin/lumenrdc"
# Relative symlink: dpkg preserves it, and it doesn't depend on the build dir.
ln -sf lumenrdc "$stage/usr/bin/$COMPAT"

sed "s|@EXEC@|/usr/bin/lumenrdc|g" "$src/packaging/$APP_ID.desktop" \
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

# Changelog: dpkg requires one, and it must be compressed. The date is the run time.
cat > "$stage/usr/share/doc/$PKG/changelog.Debian" <<EOF
$PKG ($full_version) unstable; urgency=medium

  * Built from source at $(git -C "$src" rev-parse --short HEAD 2>/dev/null || echo "working tree").

 -- $maintainer  $(date -R)
EOF
gzip -9n "$stage/usr/share/doc/$PKG/changelog.Debian"
chmod 644 "$stage/usr/share/doc/$PKG/changelog.Debian.gz"

# --------------------------------------------------------------------------
# The package's control part
# --------------------------------------------------------------------------
for s in postinst prerm postrm; do
    install -m 755 "$src/packaging/deb/$s" "$stage/DEBIAN/$s"
done

# mktemp makes a 0700 directory and the builder's umask may be 002; normalize
# everything to 755 so the installed package carries no odd permissions.
chmod 755 "$stage"
find "$stage/usr" -type d -exec chmod 755 {} +

size=$(du -ks "$stage/usr" | cut -f1)
sed -e "s|@VERSION@|$full_version|" \
    -e "s|@MAINTAINER@|$maintainer|" \
    -e "s|@SIZE@|$size|" \
    "$src/packaging/deb/control.in" > "$stage/DEBIAN/control"
chmod 644 "$stage/DEBIAN/control"

# md5sums: paths relative to the package root, with no leading "./".
(cd "$stage" && find usr -type f -exec md5sum {} + | sort -k2) > "$stage/DEBIAN/md5sums"
chmod 644 "$stage/DEBIAN/md5sums"

# --------------------------------------------------------------------------
mkdir -p "$outdir"
deb="$outdir/${PKG}_${full_version}.deb"
# --root-owner-group: files in the package are root:root even when built as a normal user.
dpkg-deb --build --root-owner-group "$stage" "$deb" >/dev/null

# A checksum to publish alongside the file on the Releases page: downloaders can
# verify it without trusting the transport. It's the standard sha256sum format,
# so checking with "sha256sum -c" just works.
if command -v sha256sum >/dev/null 2>&1; then
    (cd "$outdir" && sha256sum "$(basename "$deb")" > "$(basename "$deb").sha256")
fi

echo "Built: $deb"
dpkg-deb --info "$deb" | sed -n '2,6p'
echo
echo "Install:  sudo apt install $deb"
echo "Remove:   sudo apt remove $PKG"
if [ -f "$deb.sha256" ]; then
    echo
    echo "Checksum: $deb.sha256"
    cat "$deb.sha256"
    echo
    echo "Release: upload both files to"
    echo "  https://github.com/nguyenhuuducit91/LumenRDC/releases/new?tag=v$version"
    echo "See docs/release.md for the remaining steps."
fi

if [ "$do_install" = 1 ]; then
    echo
    if [ "$(id -u)" = 0 ]; then
        apt-get install -y "$deb"
    elif command -v sudo >/dev/null 2>&1; then
        sudo apt-get install -y "$deb"
    else
        echo "build-deb.sh: no sudo; install it yourself: apt install $deb" >&2
        exit 1
    fi
fi
