#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '$ROOT_DIR/src'); import noteanchor; print(noteanchor.__version__)")"

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

PKG_ROOT="$STAGE_DIR/noteanchor_${VERSION}_all"
DIST_DIR="$ROOT_DIR/dist"
mkdir -p "$DIST_DIR"

mkdir -p \
    "$PKG_ROOT/DEBIAN" \
    "$PKG_ROOT/usr/bin" \
    "$PKG_ROOT/usr/lib/noteanchor" \
    "$PKG_ROOT/usr/share/applications" \
    "$PKG_ROOT/usr/share/doc/noteanchor" \
    "$PKG_ROOT/usr/share/icons/hicolor/64x64/apps" \
    "$PKG_ROOT/usr/share/icons/hicolor/128x128/apps" \
    "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps" \
    "$PKG_ROOT/usr/share/metainfo"

# Copy Python package without bytecode caches
cp -r "$ROOT_DIR/src/noteanchor" "$PKG_ROOT/usr/lib/noteanchor/"
find "$PKG_ROOT/usr/lib/noteanchor" -name "__pycache__" -type d -exec rm -rf {} +
find "$PKG_ROOT/usr/lib/noteanchor" -name "*.pyc" -type f -delete

# Executable launcher wrapper
cat > "$PKG_ROOT/usr/bin/noteanchor" <<'EOF'
#!/usr/bin/env python3
import sys

sys.path.insert(0, "/usr/lib/noteanchor")

from noteanchor.app import main

if __name__ == "__main__":
    sys.exit(main())
EOF
chmod 0755 "$PKG_ROOT/usr/bin/noteanchor"

# Desktop entry, AppStream metadata, license, and vector/raster icons
install -m 0644 "$ROOT_DIR/packaging/debian/noteanchor.desktop" \
    "$PKG_ROOT/usr/share/applications/noteanchor.desktop"
install -m 0644 "$ROOT_DIR/packaging/debian/io.github.kingdream_cn.noteanchor.metainfo.xml" \
    "$PKG_ROOT/usr/share/metainfo/io.github.kingdream_cn.noteanchor.metainfo.xml"
install -m 0644 "$ROOT_DIR/packaging/debian/copyright" \
    "$PKG_ROOT/usr/share/doc/noteanchor/copyright"
install -m 0644 "$ROOT_DIR/packaging/debian/noteanchor.svg" \
    "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps/noteanchor.svg"

# Render crisp 64x64 and 128x128 PNG icons from the SVG for broader desktop/store support
QT_QPA_PLATFORM=offscreen python3 - "$ROOT_DIR/packaging/debian/noteanchor.svg" "$PKG_ROOT" <<'PYEOF'
import sys
from pathlib import Path
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QImage, QPainter
from PyQt5.QtSvg import QSvgRenderer

svg_path = Path(sys.argv[1])
pkg_root = Path(sys.argv[2])
renderer = QSvgRenderer(str(svg_path))
if renderer.isValid():
    for size in (64, 128):
        img = QImage(size, size, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        renderer.render(painter, QRectF(0, 0, size, size))
        painter.end()
        out = pkg_root / f"usr/share/icons/hicolor/{size}x{size}/apps/noteanchor.png"
        img.save(str(out), "PNG")
PYEOF

# Maintainer scripts
install -m 0755 "$ROOT_DIR/packaging/debian/postinst" "$PKG_ROOT/DEBIAN/postinst"
install -m 0755 "$ROOT_DIR/packaging/debian/postrm" "$PKG_ROOT/DEBIAN/postrm"

# Compute Installed-Size (KiB)
INSTALLED_SIZE="$(du -sk "$PKG_ROOT/usr" | awk '{print $1}')"

sed \
    -e "s/@VERSION@/${VERSION}/g" \
    -e "s/@INSTALLED_SIZE@/${INSTALLED_SIZE}/g" \
    "$ROOT_DIR/packaging/debian/control.in" > "$PKG_ROOT/DEBIAN/control"
chmod 0644 "$PKG_ROOT/DEBIAN/control"

# Normalize permissions across entire staging tree (Debian policy 0755 dirs, 0644 data files)
find "$PKG_ROOT" -type d -exec chmod 0755 {} +
find "$PKG_ROOT/usr/lib/noteanchor" -type f -exec chmod 0644 {} +
find "$PKG_ROOT/usr/share" -type f -exec chmod 0644 {} +

OUT_DEB="$DIST_DIR/noteanchor_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$PKG_ROOT" "$OUT_DEB"

echo "Built package: $OUT_DEB"
ls -lh "$OUT_DEB"
