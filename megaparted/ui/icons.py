"""Solid inline 24x24 SVG icon registry rendered cleanly in-memory via QIcon/QPixmap."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

_SVG_PATHS: dict[str, str] = {
    "apply": '<path d="M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/>',
    "undo": (
        '<path d="M12.5 8c-2.65 0-5.05 1-6.9 2.6L2 7v9h9l-3.62-3.62'
        'c1.39-1.16 3.16-1.88 5.12-1.88 3.54 0 6.55 2.31 7.6 5.5l2.37-.78'
        'C21.08 11.03 17.15 8 12.5 8z"/>'
    ),
    "redo": (
        '<path d="M18.4 10.6C16.55 9 14.15 8 11.5 8c-4.65 0-8.58 3.03-9.96 7.22'
        'L3.9 16c1.05-3.19 4.05-5.5 7.6-5.5 1.95 0 3.73.72 5.12 1.88L13 16h9V7l-3.6 3.6z"/>'
    ),
    "discard": (
        '<path d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 '
        '5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/>'
    ),
    "refresh": (
        '<path d="M17.65 6.35A7.958 7.958 0 0 0 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8'
        'c3.73 0 6.84-2.55 7.73-6h-2.08A5.99 5.99 0 0 1 12 18c-3.31 0-6-2.69-6-6s2.69-6 6-6'
        'c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z"/>'
    ),
    "disk": (
        '<path d="M4 5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5z'
        'm4 11a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm4 1v1h6v-1h-6z"/>'
    ),
    "usb": (
        '<path d="M15 7v4h1v2h-3V5h2l-3-4-3 4h2v8H8v-2.07c.7-.37 1.2-1.08 1.2-1.93'
        ' 0-1.21-.99-2.2-2.2-2.2S4.8 7.79 4.8 9c0 .85.5 1.56 1.2 1.93V13c0 1.11.89 2 2 2h3v3.05'
        'c-.71.37-1.2 1.1-1.2 1.95a2.2 2.2 0 0 0 4.4 0c0-.85-.49-1.58-1.2-1.95V15h3'
        'c1.11 0 2-.89 2-2v-2h1V7h-4z"/>'
    ),
    "shield": (
        '<path d="M12 2 4 5v6.09c0 5.05 3.41 9.76 8 10.91 4.59-1.15 8-5.86 8-10.91V5l-8-3z"/>'
    ),
    "resize": (
        '<path d="M8 7 3 12l5 5v-3.5h8V17l5-5-5-5v3.5H8V7z"/>'
    ),
    "split": (
        '<path d="M3 5h8v14H3V5zm10 0h8v14h-8V5z"/>'
    ),
    "merge": (
        '<path d="M4 5h6v5H4V5zm10 0h6v5h-6V5zM4 13h16v6H4v-6z"/>'
    ),
    "allocate": (
        '<path d="M4 6h7v12H4V6zm9 0h7v5h-7V6zm0 7h7v5h-7v-5z"/>'
    ),
    "create": (
        '<path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>'
    ),
    "format": (
        '<path d="M17.65 6.35A8 8 0 1 0 20 12h-2a6 6 0 1 1-1.76-4.24L13 11h7V4l-2.35 2.35z"/>'
    ),
    "label": (
        '<path d="M21.41 11.58 12.41 2.58A2 2 0 0 0 11 2H4a2 2 0 0 0-2 2v7'
        'a2 2 0 0 0 .59 1.42l9 9A2 2 0 0 0 13 22a2 2 0 0 0 1.41-.59l7-7'
        'a2 2 0 0 0 0-2.83zM6.5 8A1.5 1.5 0 1 1 8 6.5 1.5 1.5 0 0 1 6.5 8z"/>'
    ),
    "flags": (
        '<path d="M14.4 6 14 4H5v17h2v-7h5.6l.4 2h7V6h-5.6z"/>'
    ),
    "delete": (
        '<path d="M6 19a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/>'
    ),
    "wipe": (
        '<path d="M16.24 3.56 21.19 8.5c.78.78.78 2.05 0 2.83L12 20.53H6.34'
        'L2.81 17a2 2 0 0 1 0-2.83L13.41 3.56a2 2 0 0 1 2.83 0z"/>'
    ),
    "convert": (
        '<path d="M6.99 11 3 15l3.99 4v-3H14v-2H6.99v-3zM21 9l-3.99-4v3H10v2h7.01v3L21 9z"/>'
    ),
    "health": (
        '<path d="M12 21.35 10.55 20.03C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3'
        'c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5'
        'c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>'
    ),
    "check": (
        '<path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm-2 15-5-5 1.41-1.41L10 14.17'
        'l7.59-7.59L19 8l-9 9z"/>'
    ),
    "surface": (
        '<path d="M3 3h4v4H3V3zm6 0h4v4H9V3zm6 0h4v4h-4V3zM3 9h4v4H3V9zm6 0h4v4H9V9z'
        'm6 0h4v4h-4V9zM3 15h4v4H3v-4zm6 0h4v4H9v-4zm6 0h4v4h-4v-4z"/>'
    ),
    "info": (
        '<path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z"/>'
    ),
    "clone": (
        '<path d="M16 1H4a2 2 0 0 0-2 2v14h2V3h12V1zm3 4H8a2 2 0 0 0-2 2v14'
        'a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2zm0 16H8V7h11v14z"/>'
    ),
    "recover": (
        '<path d="M13 3a9 9 0 0 0-9 9H1l3.89 3.89.07.14L9 12H6a7 7 0 1 1 2.05 4.95'
        'l-1.42 1.42A9 9 0 1 0 13 3zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z"/>'
    ),
    "windows": (
        '<path d="M3 5.5 10.5 4.4V11.5H3V5.5zm8.5-1.2L21 3v8.5h-9.5V4.3z'
        'M3 12.5h7.5v7.1L3 18.5v-6zm8.5 0H21V21l-9.5-1.3v-7.2z"/>'
    ),
    "tools": (
        '<path d="M22.7 19 13.6 9.9c.9-2.3.4-5-1.5-6.9-2-2-5-2.4-7.4-1.3L9 6 6 9 1.6 4.7'
        'C.4 7.1.9 10.1 2.9 12.1c1.9 1.9 4.6 2.4 6.9 1.5l9.1 9.1c.4.4 1 .4 1.4 0l2.3-2.3'
        'c.5-.4.5-1.1.1-1.4z"/>'
    ),
}


def render_svg_pixmap(name: str, color: str = "#0F172A", size: int = 18) -> QPixmap:
    """Render a solid 24x24 inline SVG icon to a QPixmap in memory."""
    body = _SVG_PATHS.get(name, _SVG_PATHS["disk"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="{color}">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()
    return pm


def make_icon(name: str, color: str = "#0F172A", size: int = 18) -> QIcon:
    """Create a QIcon backed by a crisp solid matte SVG pixmap."""
    icon = QIcon()
    icon.addPixmap(render_svg_pixmap(name, color, size))
    return icon


def icon_size(px: int = 18) -> QSize:
    """Convenience QSize helper for toolbar and sidebar icon buttons."""
    return QSize(px, px)


def render_app_logo(size: int = 34) -> QPixmap:
    """Render the MegaParted brand squircle SVG into a crisp HiDPI QPixmap."""
    svg_path = Path(__file__).resolve().parent / "svg" / "megaparted.svg"
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    if svg_path.exists():
        renderer = QSvgRenderer(str(svg_path))
        painter = QPainter(pm)
        renderer.render(painter)
        painter.end()
    return pm


def app_icon() -> QIcon:
    """Return multi-size QIcon for MegaParted window titlebar and KDE taskbar."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128):
        icon.addPixmap(render_app_logo(sz))
    return icon
