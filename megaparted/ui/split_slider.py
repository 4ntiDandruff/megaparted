"""Interactive two-partition Split divider bar with used-space floor and capacity ruler."""

from __future__ import annotations

from PyQt6.QtCore import QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import QWidget

from megaparted.ui.resize_slider import (
    BAR_H,
    BAR_Y,
    HANDLE_W,
    HIT_PAD,
    TOP_H,
    draw_grip,
    draw_ruler,
    fmt_mb,
)
from megaparted.ui.theme import PALETTE, fs_stripe_color


class DraggableSplitBar(QWidget):
    """Two-partition interactive Split bar with a draggable center divider and scale ruler."""

    splitChanged = pyqtSignal(int)

    def __init__(self, orig_fs: str | None, new_fs: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._orig_fs, self._new_fs = orig_fs, new_fs
        self._total, self._keep, self._min_k, self._max_k, self._used = 100, 50, 20, 80, 0
        self._dragging = False
        self._hover = False
        self.setFixedHeight(104)
        self.setMouseTracking(True)

    def set_new_fs(self, new_fs: str) -> None:
        self._new_fs = new_fs
        self.update()

    def set_metrics(self, total: int, keep: int, min_k: int, max_k: int, used: int = 0) -> None:
        self._total = max(1, total)
        self._min_k = max(1, min(min_k, self._total))
        self._max_k = max(self._min_k, min(max_k, self._total))
        self._keep = max(self._min_k, min(keep, self._max_k))
        self._used = max(0, used)
        self.update()

    def _split_x(self) -> int:
        w = max(1, self.width())
        return max(HANDLE_W, min(w - HANDLE_W, int((self._keep / self._total) * w)))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        x, y = event.position().x(), event.position().y()
        sx = self._split_x()
        if not self._dragging:
            on_h = (BAR_Y <= y <= BAR_Y + BAR_H) and abs(x - sx) <= HIT_PAD
            if on_h != self._hover:
                self._hover = on_h
                self.update()
            self.setCursor(Qt.CursorShape.SizeHorCursor if on_h else Qt.CursorShape.ArrowCursor)
            return
        w = max(1, self.width())
        keep = max(self._min_k, min(self._max_k, round((x / w) * self._total)))
        if keep != self._keep:
            self._keep = keep
            self.update()
            self.splitChanged.emit(keep)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._hover:
            self._dragging = True
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.update()

    def leaveEvent(self, _event) -> None:
        self._hover = False
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, sx = self.width(), self._split_x()
        new_mb = max(0, self._total - self._keep)

        f_sm = QFont(self.font())
        f_sm.setPointSize(8)
        f_sm.setBold(True)
        p.setFont(f_sm)
        p.setPen(QColor(PALETTE["text_primary"]))
        p.drawText(
            QRect(0, 0, w // 2, TOP_H),
            Qt.AlignmentFlag.AlignLeft,
            f"Original: {fmt_mb(self._keep)}",
        )
        p.setPen(QColor(PALETTE["accent"]))
        p.drawText(
            QRect(w // 2, 0, w - w // 2, TOP_H),
            Qt.AlignmentFlag.AlignRight,
            f"New: {fmt_mb(new_mb)}",
        )

        p.setPen(Qt.PenStyle.NoPen)
        box = QRectF(0, BAR_Y, w, BAR_H)
        b_path = QPainterPath()
        b_path.addRoundedRect(box, 9, 9)
        p.save()
        p.setClipPath(b_path)

        p.fillRect(QRectF(0, BAR_Y, sx, BAR_H), QColor(PALETTE["bg_panel"]))
        if self._used > 0:
            uw = min(sx - HANDLE_W // 2, max(4, int((self._used / self._total) * w)))
            p.fillRect(QRectF(0, BAR_Y + 5, uw, BAR_H - 5), QColor("#CFE2FC"))
            p.fillRect(QRectF(max(0, uw - 2), BAR_Y + 5, 2, BAR_H - 5), QColor(PALETTE["accent"]))
        orig_col = fs_stripe_color(self._orig_fs, False, False)
        new_col = fs_stripe_color(self._new_fs, False, False)
        p.fillRect(QRectF(0, BAR_Y, sx, 5), QColor(orig_col))

        p.fillRect(QRectF(sx, BAR_Y, w - sx, BAR_H), QColor("#F3F7FD"))
        p.fillRect(QRectF(sx, BAR_Y, w - sx, 5), QColor(new_col))

        draw_grip(p, sx - HANDLE_W / 2, BAR_Y, BAR_H, self._dragging or self._hover)
        p.restore()

        draw_ruler(p, w, self._total)
        p.end()
