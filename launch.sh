#!/usr/bin/env bash
# MegaParted Native Desktop Launcher (100% PyQt6 Native Linux App)
# Zero Browser, Zero Webview, Zero HTTP Server
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Siapkan environment Wayland / X11
if [ -z "$WAYLAND_DISPLAY" ] && [ -S "/run/user/$(id -u)/wayland-0" ]; then
    export WAYLAND_DISPLAY="wayland-0"
fi
if [ -z "$DISPLAY" ]; then
    export DISPLAY=":0"
fi
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export QT_QPA_PLATFORM="wayland;xcb"

cd "$DIR"
exec python3 main_qt.py "$@"
