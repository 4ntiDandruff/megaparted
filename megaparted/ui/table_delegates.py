"""Custom Qt paint delegates for AOMEI VolumeTable FS color dots and inline Usage bars."""

from __future__ import annotations

from PyQt6.QtCore import QModelIndex, QRect, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from megaparted.ui.theme import PALETTE

ROLE_DISK = Qt.ItemDataRole.UserRole + 1
ROLE_PART = Qt.ItemDataRole.UserRole + 2
ROLE_USAGE_PCT = Qt.ItemDataRole.UserRole + 3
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


class UsageBarDelegate(QStyledItemDelegate):
    """Paints an AOMEI-style inline horizontal capacity usage bar + right-aligned percentage."""

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        pct = index.data(ROLE_USAGE_PCT)
        if pct is None:
            super().paint(painter, option, index)
            return

        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor(PALETTE["bg_selected"]))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(option.rect, QColor(PALETTE["bg_hover"]))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        r = option.rect
        bar_w = max(24, r.width() - 52)
        bar_h = 8
        bar_x = r.x() + 6
        bar_y = r.y() + (r.height() - bar_h) // 2

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PALETTE["bg_track"]))
        painter.drawRoundedRect(QRect(bar_x, bar_y, bar_w, bar_h), 4, 4)

        pct_val = max(0, min(100, int(pct)))
        if pct_val > 0:
            fill_col = (
                PALETTE["danger"]
                if pct_val >= 90
                else (
                    PALETTE["warning"]
                    if pct_val >= 75
                    else str(index.data(ROLE_COLOR_HEX) or PALETTE["accent"])
                )
            )
            painter.setBrush(QColor(fill_col))
            painter.drawRoundedRect(
                QRect(bar_x, bar_y, max(6, int((pct_val / 100.0) * bar_w)), bar_h), 4, 4
            )

        painter.setPen(QColor(PALETTE["text_secondary"]))
        painter.drawText(
            QRect(bar_x + bar_w + 4, r.y(), 38, r.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            f"{pct_val}%",
        )
        painter.restore()
