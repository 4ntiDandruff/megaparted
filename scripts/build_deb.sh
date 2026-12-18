#!/usr/bin/env bash
# Zero-bloat native Debian (.deb) package builder for MegaParted (dpkg-deb only)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "[!] Missing required tool: dpkg-deb" >&2
    exit 1
fi

VERSION="$(python3 -c "import megaparted; print(megaparted.__version__)")"
OUT_DIR="${1:-/tmp}"
mkdir -p "$OUT_DIR"
OUT_DEB="${OUT_DIR%/}/megaparted_${VERSION}_all.deb"

STAGE_DIR="$(mktemp -d /tmp/megaparted-deb.XXXXXX)"
chmod 0755 "$STAGE_DIR"
trap 'rm -rf "$STAGE_DIR"' EXIT

PKG_PY="$STAGE_DIR/usr/lib/python3/dist-packages/megaparted"
ICON_BASE="$STAGE_DIR/usr/share/icons/hicolor"

mkdir -p \
    "$STAGE_DIR/DEBIAN" \
    "$STAGE_DIR/usr/bin" \
    "$STAGE_DIR/usr/lib/python3/dist-packages" \
    "$STAGE_DIR/usr/share/applications" \
    "$STAGE_DIR/usr/share/doc/megaparted" \
    "$ICON_BASE/48x48/apps" \
    "$ICON_BASE/256x256/apps" \
    "$ICON_BASE/512x512/apps" \
    "$ICON_BASE/scalable/apps"

python3 - "$ROOT_DIR" "$PKG_PY" "$ICON_BASE" << "PYEOF"
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
dst_pkg = Path(sys.argv[2])
icon_base = Path(sys.argv[3])

shutil.copytree(
    root / "megaparted",
    dst_pkg,
    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
)

src_svg = root / "megaparted" / "ui" / "svg" / "megaparted.svg"
src_png = root / "megaparted" / "ui" / "svg" / "megaparted.png"
shutil.copy2(src_svg, icon_base / "scalable" / "apps" / "megaparted.svg")
shutil.copy2(src_png, icon_base / "512x512" / "apps" / "megaparted.png")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage

img = QImage(str(src_png))
if img.isNull():
    raise SystemExit(f"[!] Failed to load master icon: {src_png}")
for size in (256, 48):
    scaled = img.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    out_png = icon_base / f"{size}x{size}" / "apps" / "megaparted.png"
    if not scaled.save(str(out_png), "PNG"):
        raise SystemExit(f"[!] Failed to save scaled icon: {out_png}")
PYEOF

cp "$ROOT_DIR/LICENSE" "$STAGE_DIR/usr/share/doc/megaparted/copyright"

cat << "BINEOF" > "$STAGE_DIR/usr/bin/megaparted"
#!/usr/bin/env bash
# MegaParted Native Desktop Launcher (Debian/Ubuntu system install)
set -euo pipefail

if [ -z "${XDG_RUNTIME_DIR:-}" ]; then
    export XDG_RUNTIME_DIR="/run/user/$(id -u)"
fi
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -S "/run/user/$(id -u)/wayland-0" ]; then
    export WAYLAND_DISPLAY="wayland-0"
fi
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -z "${DISPLAY:-}" ]; then
    export DISPLAY=":0"
fi
if [ -z "${QT_QPA_PLATFORM:-}" ]; then
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then
        export QT_QPA_PLATFORM="wayland;xcb"
    else
        export QT_QPA_PLATFORM="xcb"
    fi
fi

cd /
exec /usr/bin/python3 -m megaparted "$@"
BINEOF

cat << "DESKEOF" > "$STAGE_DIR/usr/share/applications/megaparted.desktop"
[Desktop Entry]
Version=1.0
Name=MegaParted
GenericName=Disk Partition Manager
Comment=Zero-Bloat Native Linux Partition Assistant
Exec=/usr/bin/megaparted
Icon=megaparted
Terminal=false
Type=Application
Categories=System;Filesystem;
Keywords=partition;disk;format;resize;clone;gpt;mbr;ntfs;ext4;smart;uefi;bitlocker;
StartupWMClass=megaparted
DESKEOF

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$STAGE_DIR/usr/share/applications/megaparted.desktop"
fi

find "$STAGE_DIR/usr" -type d -exec chmod 0755 {} +
find "$STAGE_DIR/usr" -type f -exec chmod 0644 {} +
chmod 0755 "$STAGE_DIR/usr/bin/megaparted"

INSTALLED_KB="$(du -sk "$STAGE_DIR/usr" | awk '{print $1}')"

cat << CTRLEOF > "$STAGE_DIR/DEBIAN/control"
Package: megaparted
Version: ${VERSION}
Section: admin
Priority: optional
Architecture: all
Maintainer: Hizam Nahari <148306345+4ntiDandruff@users.noreply.github.com>
Homepage: https://github.com/4ntiDandruff/megaparted
Installed-Size: ${INSTALLED_KB}
Depends: python3 (>= 3.10), python3-pyqt6, util-linux, parted, gdisk, e2fsprogs, dosfstools, ntfs-3g, exfatprogs, btrfs-progs, smartmontools, udev, pkexec | policykit-1 | sudo
Recommends: gddrescue, partclone, testdisk, efibootmgr, chntpw, dislocker
Description: Zero-bloat native PyQt6 Linux disk partition assistant
 Native Linux desktop partition manager and storage bench servicing tool
 styled after AOMEI Partition Assistant, built with PyQt6 Fusion.
 Includes virtual staging queue, OS disk write lock, S.M.A.R.T. health,
 surface test, ddrescue/partclone cloning, testdisk recovery, and
 Windows servicing tools (UEFI, chntpw SAM reset, BitLocker unlock).
CTRLEOF

cat << "POSTINSTEOF" > "$STAGE_DIR/DEBIAN/postinst"
#!/usr/bin/env bash
set -euo pipefail
if [ "${1:-}" = "configure" ]; then
    /usr/bin/python3 -m compileall -q /usr/lib/python3/dist-packages/megaparted || true
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -f -t /usr/share/icons/hicolor || true
fi
POSTINSTEOF

cat << "PRERMEOF" > "$STAGE_DIR/DEBIAN/prerm"
#!/usr/bin/env bash
set -euo pipefail
if [ "${1:-}" = "remove" ] || [ "${1:-}" = "upgrade" ] || [ "${1:-}" = "deconfigure" ]; then
    find /usr/lib/python3/dist-packages/megaparted -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
fi
PRERMEOF

cat << "POSTRMEOF" > "$STAGE_DIR/DEBIAN/postrm"
#!/usr/bin/env bash
set -euo pipefail
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -f -t /usr/share/icons/hicolor || true
POSTRMEOF

chmod 0755 "$STAGE_DIR/DEBIAN/postinst" "$STAGE_DIR/DEBIAN/prerm" "$STAGE_DIR/DEBIAN/postrm"
chmod 0644 "$STAGE_DIR/DEBIAN/control"

dpkg-deb --build --root-owner-group "$STAGE_DIR" "$OUT_DEB"
echo "[+] Built: $OUT_DEB ($(du -h "$OUT_DEB" | awk '{print $1}'))"
