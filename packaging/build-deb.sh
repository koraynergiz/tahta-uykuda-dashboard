#!/bin/sh
# Build tahta-uykuda_<version>_all.deb  (run on Pardus/Debian: needs dpkg-deb; Node.js only if web/dist is missing)
#   ./packaging/build-deb.sh
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/backend/tahta_uykuda/__init__.py")
STAGE=$(mktemp -d)
PKG="$STAGE/tahta-uykuda_${VERSION}_all"
trap 'rm -rf "$STAGE"' EXIT

if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
    echo "Building the web dashboard…"
    (cd "$ROOT/frontend" && npm ci && npm run build)
fi

install -d "$PKG/DEBIAN" "$PKG/usr/lib/python3/dist-packages" "$PKG/usr/bin" "$PKG/usr/share/tahta-uykuda/web" \
    "$PKG/lib/systemd/system" "$PKG/etc/polkit-1/rules.d" "$PKG/lib/udev/rules.d" "$PKG/etc/xdg/autostart" \
    "$PKG/etc/tahta-uykuda" "$PKG/usr/share/icons/hicolor/scalable/apps" "$PKG/usr/share/doc/tahta-uykuda"

cp -r "$ROOT/backend/tahta_uykuda" "$PKG/usr/lib/python3/dist-packages/"
find "$PKG" -name __pycache__ -type d -prune -exec rm -rf {} +
cp -r "$ROOT/frontend/dist/." "$PKG/usr/share/tahta-uykuda/web/"
printf '#!/bin/sh\nexec python3 -m tahta_uykuda "$@"\n' > "$PKG/usr/bin/tahta-uykuda"
chmod 755 "$PKG/usr/bin/tahta-uykuda"
cp "$ROOT"/packaging/systemd/* "$PKG/lib/systemd/system/"
cp "$ROOT/packaging/polkit/50-tahta-uykuda.rules" "$PKG/etc/polkit-1/rules.d/"
cp "$ROOT/packaging/udev/90-tahta-uykuda-rtc.rules" "$PKG/lib/udev/rules.d/"
cp "$ROOT/packaging/xdg/tahta-uykuda-panel.desktop" "$PKG/etc/xdg/autostart/"
cp "$ROOT/packaging/xdg/tahta-uykuda.svg" "$PKG/usr/share/icons/hicolor/scalable/apps/"
cp "$ROOT/config/config.example.toml" "$PKG/etc/tahta-uykuda/config.toml"
cp "$ROOT/README.md" "$ROOT"/docs/*.md "$PKG/usr/share/doc/tahta-uykuda/"

sed "s/@VERSION@/$VERSION/" "$ROOT/packaging/debian/control" > "$PKG/DEBIAN/control"
cp "$ROOT/packaging/debian/postinst" "$ROOT/packaging/debian/prerm" "$ROOT/packaging/debian/conffiles" "$PKG/DEBIAN/"
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm"

mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$PKG" "$ROOT/dist/tahta-uykuda_${VERSION}_all.deb"
echo "Built $ROOT/dist/tahta-uykuda_${VERSION}_all.deb"
