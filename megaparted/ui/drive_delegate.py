"""Custom 100% borderless delegate for rendering physical drives in the sidebar."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate

from megaparted.core.models import DiskInfo
from megaparted.ui.icons import render_svg_pixmap
from megaparted.ui.theme import COLORS


class DriveItemDelegate(QStyledItemDelegate):
    """Render each physical drive as a flat matte OLED tile without borders or wrapper boxes."""

    def sizeHint(self, option, _index) -> QSize:  # type: ignore[override]
        return QSize(option.rect.width(), 72)

    def paint(self, painter: QPainter, option, index) -> None:  # type: ignore[override]
        disk: DiskInfo | None = index.data(Qt.ItemDataRole.UserRole)
        if disk is None:
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = option.rect.adjusted(2, 4, -2, -4)
        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        bg = (
            COLORS["active"]
            if is_selected
            else (COLORS["surface"] if is_hover else COLORS["card"])
        )
        card_path = QPainterPath()
        card_path.addRoundedRect(QRectF(rect), 14, 14)
        painter.fillPath(card_path, QColor(bg))

        # Subtle solid selection bar on left inside clip (no border/stroke)
        if is_selected:
            painter.save()
            painter.setClipPath(card_path)
            painter.fillRect(
                QRectF(rect.left(), rect.top() + 14, 4, rect.height() - 28),
                QColor(COLORS["accent_hi"]),
            )
            painter.restore()

        # Direct solid filled SVG icon (zero wrapper box)
        if disk.is_system:
            icon_name, icon_color = "shield", COLORS["danger_ink"]
        elif disk.is_usb:
            icon_name, icon_color = "usb", COLORS["accent_hi"]
        else:
            icon_name, icon_color = "disk", COLORS["muted"]

        pix = render_svg_pixmap(icon_name, icon_color, 22)
        painter.drawPixmap(rect.left() + 16, rect.top() + (rect.height() - 22) // 2, pix)

        text_x = rect.left() + 50
        max_w = max(40, rect.right() - text_x - 14)

        f_name = QFont("Ubuntu Sans", 10, QFont.Weight.Bold)
        f_name.setPixelSize(14)
        painter.setFont(f_name)
        painter.setPen(QColor(COLORS["ink"]))
        name_text = disk.name.upper()
        painter.drawText(text_x, rect.top() + 26, name_text)
        name_w = painter.fontMetrics().horizontalAdvance(name_text)

        f_size = QFont("monospace")
        f_size.setPixelSize(12)
        painter.setFont(f_size)
        size_color = COLORS["accent_hi"] if (is_selected and disk.is_usb) else COLORS["muted"]
        painter.setPen(QColor(size_color))
        painter.drawText(text_x + name_w + 10, rect.top() + 26, disk.size_human)

        f_sub = QFont("Ubuntu Sans")
        f_sub.setPixelSize(12)
        painter.setFont(f_sub)
        painter.setPen(QColor(COLORS["muted"] if is_selected else COLORS["muted_lo"]))
        sub = disk.model or ("Disk Sistem OS" if disk.is_system else "Storage Fisik")
        if disk.pttype is None:
            sub = f"{sub} (Belum Diinisialisasi)"
        elided = painter.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, max_w)
        painter.drawText(text_x, rect.top() + 48, elided)

        painter.restore()
