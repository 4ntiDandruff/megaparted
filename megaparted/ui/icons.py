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
    "ssd": (
        '<path d="M4 4a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4z'
        'm3 3v8h10V7H7zm2 2h6v4H9V9zm-1 9h8v2H8v-2z"/>'
    ),
    "usb": (
        '<path d="M15 7v4h1v2h-3V5h2l-3-4-3 4h2v8H8v-2.07c.7-.37 1.2-1.08 1.2-1.93'
        ' 0-1.21-.99-2.2-2.2-2.2S4.8 7.79 4.8 9c0 .85.5 1.56 1.2 1.93V13c0 1.11.89 2 2 2h3v3.05'
        'c-.71.37-1.2 1.1-1.2 1.95a2.2 2.2 0 0 0 4.4 0c0-.85-.49-1.58-1.2-1.95V15h3'
        'c1.11 0 2-.89 2-2v-2h1V7h-4z"/>'
    ),
    "shield": (
        '<path d="M12 2 4 5v6.09c0 5.05 3.41 9.76 8 10.91'
        ' 4.59-1.15 8-5.86 8-10.91V5l-8-3z"/>'
    ),
    "resize": '<path d="M8 7 3 12l5 5v-3.5h8V17l5-5-5-5v3.5H8V7z"/>',
    "adjust": '<path d="M3 7h18v10H3V7zm5 2v6h2V9H8zm6 0v6h2V9h-2z"/>',
    "quick": '<path d="M3 4h4v16H3V4zm6 0h6v16H9V4zm8 0h4v16h-4V4z"/>',
    "split": '<path d="M3 5h8v14H3V5zm10 0h8v14h-8V5z"/>',
    "merge": '<path d="M4 5h6v5H4V5zm10 0h6v5h-6V5zM4 13h16v6H4v-6z"/>',
    "allocate": '<path d="M4 6h7v12H4V6zm9 0h7v5h-7V6zm0 7h7v5h-7v-5z"/>',
    "create": '<path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>',
    "format": (
        '<path d="M17.65 6.35A8 8 0 1 0 20 12h-2a6 6 0 1 1-1.76-4.24'
        'L13 11h7V4l-2.35 2.35z"/>'
    ),
    "label": (
        '<path d="M21.41 11.58 12.41 2.58A2 2 0 0 0 11 2H4a2 2 0 0 0-2 2v7'
        'a2 2 0 0 0 .59 1.42l9 9A2 2 0 0 0 13 22a2 2 0 0 0 1.41-.59l7-7'
        'a2 2 0 0 0 0-2.83zM6.5 8A1.5 1.5 0 1 1 8 6.5 1.5 1.5 0 0 1 6.5 8z"/>'
    ),
    "flags": '<path d="M14.4 6 14 4H5v17h2v-7h5.6l.4 2h7V6h-5.6z"/>',
    "delete": (
        '<path d="M6 19a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7H6v12z'
        'M19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/>'
    ),
    "wipe": (
        '<path d="M16.24 3.56 21.19 8.5c.78.78.78 2.05 0 2.83L12 20.53H6.34'
        'L2.81 17a2 2 0 0 1 0-2.83L13.41 3.56a2 2 0 0 1 2.83 0z"/>'
    ),
    "convert": (
        '<path d="M6.99 11 3 15l3.99 4v-3H14v-2H6.99v-3z'
        'M21 9l-3.99-4v3H10v2h7.01v3L21 9z"/>'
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
    "info": '<path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z"/>',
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
    "menu": '<path d="M3 6h18v2H3V6zm0 5h18v2H3v-2zm0 5h18v2H3v-2z"/>',
    "back": '<path d="M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20v-2z"/>',
    "copy": (
        '<path d="M16 1H4a2 2 0 0 0-2 2v14h2V3h12V1zm3 4H8a2 2 0 0 0-2 2v14'
        'a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2zm0 16H8V7h11v14z"/>'
    ),
    "chevron_right": '<path d="M10 6 8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z"/>',
    "chevron_down": '<path d="M7.41 8.59 12 13.17l4.59-4.58L18 10l-6 6-6-6z"/>',
    "chevron_up": '<path d="M7.41 15.41 12 10.83l4.59 4.58L18 14l-6-6-6 6z"/>',
    "speed": (
        '<path d="M20.38 8.57 19.15 10.5a8 8 0 0 1-.82 7.5H5.67a8 8 0 0 1 12.38-9.66'
        'l1.36-1.75A10 10 0 0 0 3.74 19a2 2 0 0 0 1.72 1h13.08a2 2 0 0 0 1.72-1'
        ' 10 10 0 0 0 .12-10.43zM10.59 15.41a2 2 0 0 0 2.83 0l4.66-7.49-7.49 4.66'
        'a2 2 0 0 0 0 2.83z"/>'
    ),
    "free_up": (
        '<path d="M19.36 2.72 20.78 4.14l-5.66 5.66 2.12 2.12-1.41 1.41-1.41-1.41'
        '-4.95 4.95a3 3 0 0 1-4.24 0L3.1 14.75a3 3 0 0 1 0-4.24l4.95-4.95-1.41-1.41'
        'L8.05 2.74l2.12 2.12 5.66-5.66z"/>'
    ),
    "folder_move": (
        '<path d="M20 6h-8l-2-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8'
        'a2 2 0 0 0-2-2zm-6 11v-3H9v-2h5V9l4 4-4 4z"/>'
    ),
    "duplicate": (
        '<path d="M4 6H2v14a2 2 0 0 0 2 2h14v-2H4V6zm16-4H8a2 2 0 0 0-2 2v12'
        'a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2z'
        'm-1 9h-4v4h-2v-4H9V9h4V5h2v4h4v2z"/>'
    ),
    "large_files": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6z'
        'm2 14H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z"/>'
    ),
    "analyzer": (
        '<path d="M11 2v20A10 10 0 0 1 11 2zm2 0a10 10 0 0 1 9 9h-9V2z'
        'm0 11h9a10 10 0 0 1-9 9v-9z"/>'
    ),
    "boot_repair": (
        '<path d="M22.7 19 13.6 9.9c.9-2.3.4-5-1.5-6.9-2-2-5-2.4-7.4-1.3L9 6 6 9 1.6 4.7'
        'C.4 7.1.9 10.1 2.9 12.1c1.9 1.9 4.6 2.4 6.9 1.5l9.1 9.1c.4.4 1 .4 1.4 0l2.3-2.3'
        'c.5-.4.5-1.1.1-1.4z"/>'
    ),
    "shred": (
        '<path d="M5 4h14v2H5V4zm2 4h10v4H7V8zm-1 6h2v6H6v-6z'
        'm4 0h2v6h-2v-6zm4 0h2v6h-2v-6zm4 0h1v6h-1v-6z"/>'
    ),
    "vhd": (
        '<path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v4H4V6zm0 6h16v6a2 2 0 0 1-2 2H6'
        'a2 2 0 0 1-2-2v-6zm4 2a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z"/>'
    ),
    "backup": (
        '<path d="M19.35 10.04A7.49 7.49 0 0 0 12 4C9.11 4 6.6 5.64 5.35 8.04'
        'A5.994 5.994 0 0 0 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5'
        ' 0-2.64-2.05-4.78-4.65-4.96zM14 13v4h-4v-4H7l5-5 5 5h-3z"/>'
    ),
    "tools": (
        '<path d="M22.7 19 13.6 9.9c.9-2.3.4-5-1.5-6.9-2-2-5-2.4-7.4-1.3L9 6 6 9 1.6 4.7'
        'C.4 7.1.9 10.1 2.9 12.1c1.9 1.9 4.6 2.4 6.9 1.5l9.1 9.1c.4.4 1 .4 1.4 0l2.3-2.3'
        'c.5-.4.5-1.1.1-1.4z"/>'
    ),
    "users": (
        '<path d="M16 11c1.66 0 2.99-1.34 2.99-3S17.66 5 16 5s-3 1.34-3 3 1.34 3 3 3z'
        'm-8 0c1.66 0 2.99-1.34 2.99-3S9.66 5 8 5 5 6.34 5 8s1.34 3 3 3z'
        'm0 2c-2.33 0-7 1.17-7 3.5V19h14v-2.5c0-2.33-4.67-3.5-7-3.5z'
        'm8 0c-.29 0-.62.02-.97.05 1.16.84 1.97 1.97 1.97 3.45V19h6v-2.5'
        'c0-2.33-4.67-3.5-7-3.5z"/>'
    ),
    "lock": (
        '<path d="M18 8h-1V6a5 5 0 0 0-10 0v2H6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h12'
        'a2 2 0 0 0 2-2V10a2 2 0 0 0-2-2zm-6 9a2 2 0 1 1 0-4 2 2 0 0 1 0 4z'
        'M9 8V6a3 3 0 0 1 6 0v2H9z"/>'
    ),
    "key": (
        '<path d="M12.65 10A6 6 0 1 0 7 18a6 6 0 0 0 5.65-4H17v4h4v-4h2v-4H12.65z'
        'M7 14a2 2 0 1 1 0-4 2 2 0 0 1 0 4z"/>'
    ),
    "bolt": (
        '<path d="M11 21h-1l1-7H7.5c-.58 0-.57-.32-.38-.66L12.5 3h1l-1 7h3.5'
        'c.49 0 .56.33.47.51L11 21z"/>'
    ),
    "defrag": (
        '<path d="M3 3h8v8H3V3zm10 0h8v4h-8V3zm0 6h8v4h-8V9z'
        'M3 13h8v8H3v-8zm10 2h8v6h-8v-6z"/>'
    ),
    "align": '<path d="M4 5h2v14H4V5zm4 2h12v4H8V7zm0 6h8v4H8v-4z"/>',
    "hide": (
        '<path d="M12 7c2.76 0 5 2.24 5 5 0 .65-.13 1.26-.36 1.83l2.92 2.92'
        'c1.51-1.26 2.7-2.89 3.43-4.75-1.73-4.39-6-7.5-11-7.5-1.4 0-2.74.25-3.98.7'
        'l2.16 2.16C10.74 7.13 11.35 7 12 7zM2 4.27l2.28 2.28.46.46'
        'A11.8 11.8 0 0 0 1 12c1.73 4.39 6 7.5 11 7.5 1.55 0 3.03-.3 4.38-.84'
        'l.42.42L19.73 22 21 20.73 3.27 3 2 4.27z"/>'
    ),
    "settings": (
        '<path d="M19.14 12.94c.04-.31.06-.63.06-.94s-.02-.63-.06-.94l2.03-1.58'
        'a.5.5 0 0 0 .12-.64l-1.92-3.32a.5.5 0 0 0-.61-.22l-2.39.96'
        'a7 7 0 0 0-1.63-.94l-.36-2.54a.49.49 0 0 0-.49-.42h-3.84'
        'a.49.49 0 0 0-.49.42l-.36 2.54a7 7 0 0 0-1.63.94l-2.39-.96'
        'a.5.5 0 0 0-.61.22L2.7 8.84a.5.5 0 0 0 .12.64l2.03 1.58'
        'c-.04.31-.06.63-.06.94s.02.63.06.94L2.82 14.52a.5.5 0 0 0-.12.64'
        'l1.92 3.32a.5.5 0 0 0 .61.22l2.39-.96c.5.39 1.05.71 1.63.94l.36 2.54'
        'a.49.49 0 0 0 .49.42h3.84a.49.49 0 0 0 .49-.42l.36-2.54'
        'c.58-.23 1.13-.55 1.63-.94l2.39.96a.5.5 0 0 0 .61-.22l1.92-3.32'
        'a.5.5 0 0 0-.12-.64l-2.03-1.58zM12 15.5a3.5 3.5 0 1 1 0-7'
        ' 3.5 3.5 0 0 1 0 7z"/>'
    ),
    "expand": (
        '<path d="M15 3h6v6h-2V5h-4V3zM9 3v2H5v4H3V3h6z'
        'm6 18v-2h4v-4h2v6h-6zM9 21H3v-6h2v4h4v2z"/>'
    ),
    "checklist": (
        '<path d="M19 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5'
        'a2 2 0 0 0-2-2zm-9 14-4-4 1.41-1.41L10 14.17l6.59-6.59L18 9l-8 8z"/>'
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
