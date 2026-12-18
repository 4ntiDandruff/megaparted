"""Solid filled 24x24 inline SVG icons rendered in-memory to QPixmap and QIcon."""

from __future__ import annotations

from PyQt6 import QtSvg
from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap

SVG_PATHS: dict[str, str] = {
    "disk": (
        '<path d="M4 5a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v8H4V5Zm0 10h16v4a3 3 0 0 1-3 3H7'
        'a3 3 0 0 1-3-3v-4Zm12.5 2a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Z"/>'
    ),
    "usb": (
        '<path d="M8 3a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v5H8V3Zm2 1.5v1.5h1.5V4.5H10Zm2.5 '
        '0v1.5H14V4.5h-1.5ZM6 9h12v9a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V9Z"/>'
    ),
    "shield": (
        '<path d="M12 2 4 5v6.2c0 5.1 3.4 9.8 8 10.8 4.6-1 8-5.7 8-10.8V5l-8-3Zm-1 '
        '13.5-3.2-3.2 1.4-1.4 1.8 1.8 4-4 1.4 1.4-5.4 5.4Z"/>'
    ),
    "format": (
        '<path d="M14.7 3.3a2.5 2.5 0 0 1 3.5 0l2.5 2.5a2.5 2.5 0 0 1 0 3.5L11.5 18.5H21'
        'v2.5H7.2l-3.9-3.9a2.5 2.5 0 0 1 0-3.5L14.7 3.3Z"/>'
    ),
    "resize": (
        '<path d="M14 3h7v7h-2.5V7.3l-4.2 4.2-1.8-1.8 4.2-4.2H14V3ZM3 14h2.5v2.7l4.2-4.2'
        ' 1.8 1.8-4.2 4.2H10V21H3v-7Z"/>'
    ),
    "plus": (
        '<path d="M11 4h2v7h7v2h-7v7h-2v-7H4v-2h7V4Z"/>'
    ),
    "trash": (
        '<path d="M9 3h6l1 2h4v2H4V5h4l1-2Zm-3 6h12l-1 11a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2L6 9Z"/>'
    ),
    "tag": (
        '<path d="M3 3h8.4a2 2 0 0 1 1.4.6l7.6 7.6a2 2 0 0 1 0 2.8l-6.4 6.4a2 2 0 0 1-2.8 0'
        'L3.6 12.8A2 2 0 0 1 3 11.4V3Zm4.5 3A1.5 1.5 0 1 0 9 7.5 1.5 1.5 0 0 0 7.5 6Z"/>'
    ),
    "refresh": (
        '<path d="M12 4a8 8 0 0 1 6.7 3.6L21 5v7h-7l2.7-2.7A5.5 5.5 0 1 0 17.5 13h2.6'
        'A8 8 0 1 1 12 4Z"/>'
    ),
    "check": (
        '<path d="M9.5 16.2 5.3 12l-1.8 1.8L9.5 19.8 20.5 8.8 18.7 7l-9.2 9.2Z"/>'
    ),
    "wipe": (
        '<path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2Zm5 13.2L15.2 17 12 13.8 '
        '8.8 17 7 15.2 10.2 12 7 8.8 8.8 7 12 10.2 15.2 7 17 8.8 13.8 12 17 15.2Z"/>'
    ),
    "close": (
        '<path d="M6.4 5 12 10.6 17.6 5 19 6.4 13.4 12 19 17.6 17.6 19 12 13.4 6.4 19 '
        '5 17.6 10.6 12 5 6.4 6.4 5Z"/>'
    ),
    "undo": (
        '<path d="M9 5 3 11l6 6v-4h5.5a3.5 3.5 0 1 1 0 7H12v2.5h2.5a6 6 0 1 0 0-12H9V5Z"/>'
    ),
    "chevron_down": (
        '<path d="M6.7 8.7 12 14l5.3-5.3 1.4 1.4-6.7 6.7-6.7-6.7 1.4-1.4Z"/>'
    ),
    "chevron_up": (
        '<path d="M17.3 15.3 12 10l-5.3 5.3-1.4-1.4 6.7-6.7 6.7 6.7-1.4 1.4Z"/>'
    ),
}

_PIXMAP_CACHE: dict[tuple[str, str, int], QPixmap] = {}


def render_svg_pixmap(name: str, color: str = "#F5F5F7", size: int = 18) -> QPixmap:
    """Render a solid filled inline SVG icon directly into an in-memory QPixmap."""
    key = (name, color, size)
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached
    body = SVG_PATHS.get(name, SVG_PATHS["disk"])
    svg_xml = f'<svg viewBox="0 0 24 24" fill="{color}">{body}</svg>'
    renderer = QtSvg.QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    _PIXMAP_CACHE[key] = pixmap
    return pixmap


def render_svg_icon(name: str, color: str = "#F5F5F7", size: int = 18) -> QIcon:
    """Return a QIcon backed by the cached in-memory solid SVG QPixmap."""
    return QIcon(render_svg_pixmap(name, color, size))
