"""Custom Qt paint delegate for AOMEI VolumeTable filesystem color dots."""

from __future__ import annotations

from PyQt6.QtCore import QModelIndex, QRect, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from megaparted.ui.theme import PALETTE

ROLE_DISK = Qt.ItemDataRole.UserRole + 1
ROLE_PART = Qt.ItemDataRole.UserRole + 2
ROLE_COLOR_HEX = Qt.ItemDataRole.UserRole + 4


class FsDotDelegate(QStyledItemDelegate):
    """Draws a crisp 8px solid matte FS indicator dot beside the filesystem label."""

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        self.initStyleOption(option, index)
        color_hex = index.data(ROLE_COLOR_HEX)
        if not color_hex:
            super().paint(painter, option, index)
            return

        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor(PALETTE["bg_selected"]))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(option.rect, QColor(PALETTE["bg_hover"]))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = option.rect
        dot_y = r.y() + (r.height() - 8) // 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(str(color_hex)))
        painter.drawEllipse(r.x() + 8, dot_y, 8, 8)
        painter.setPen(QColor(PALETTE["text_primary"]))
        painter.drawText(
            QRect(r.x() + 22, r.y(), max(1, r.width() - 26), r.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            str(index.data() or ""),
        )
        painter.restore()
