"""CLI and desktop module entrypoint (`python3 -m megaparted`)."""

from __future__ import annotations

import os
import sys

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from megaparted.ui.icons import app_icon
from megaparted.ui.main_window import MainWindow
from megaparted.ui.theme import build_stylesheet


def _bootstrap_display_env() -> None:
    uid = os.getuid()
    if not os.environ.get("XDG_RUNTIME_DIR"):
        os.environ["XDG_RUNTIME_DIR"] = f"/run/user/{uid}"
    if not os.environ.get("WAYLAND_DISPLAY") and os.path.exists(f"/run/user/{uid}/wayland-0"):
        os.environ["WAYLAND_DISPLAY"] = "wayland-0"
    if not os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY"):
        os.environ["DISPLAY"] = ":0"
    if not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = (
            "wayland;xcb" if os.environ.get("WAYLAND_DISPLAY") else "xcb"
        )


def main(argv: list[str] | None = None) -> int:
    """Launch MegaParted native PyQt6 Fusion desktop window."""
    _bootstrap_display_env()
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("MegaParted")
    app.setDesktopFileName("megaparted")
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    app.setFont(QFont("Ubuntu Sans", 10))
    app.setStyleSheet(build_stylesheet())
    window = MainWindow(auto_scan=True)
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
