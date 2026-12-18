"""Interactive AOMEI-style mouse-draggable Resize & Move graphical bar."""

from __future__ import annotations

from PyQt6.QtCore import QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
)
from PyQt6.QtWidgets import QWidget

from megaparted.core.models import format_bytes
from megaparted.core.scanner import MIB
from megaparted.ui.theme import PALETTE, fs_stripe_color

_HANDLE_W = 12
_HIT_PAD = 11


class DraggableResizeBar(QWidget):
    """Graphical bar supporting left/right edge resize handles and middle body drag-to-move."""

    rangeChanged = pyqtSignal(int, int)

    def __init__(self, fstype: str | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fstype = fstype
        self._total = 100
        self._before = 0
        self._size = 100
        self._min_size = 1
        self._used = 0
        self._mode: str | None = None
        self._drag_origin_x = 0.0
        self._orig_before = 0
        self._orig_size = 100
        self.setMinimumHeight(60)
        self.setMouseTracking(True)

    def set_metrics(
        self, total: int, before: int, size: int, min_size: int = 1, used: int = 0
    ) -> None:
        """Update displayed MB geometry from dialog spinboxes."""
        self._total = max(1, total)
        self._min_size = max(1, min(min_size, self._total))
        self._size = max(self._min_size, min(size, self._total))
        self._before = max(0, min(before, self._total - self._size))
        self._used = max(0, used)
        self.update()

    def _bar_rect(self) -> tuple[int, int]:
        w = max(1, self.width())
        px = int((self._before / self._total) * w)
        pw = max(28, int((self._size / self._total) * w))
        if px + pw > w:
            px = max(0, w - pw)
        return px, pw

    def _hit_zone(self, x: float) -> str | None:
        px, pw = self._bar_rect()
        right = px + pw
        if abs(x - px) <= _HIT_PAD:
            return "left"
        if abs(x - right) <= _HIT_PAD:
            return "right"
        if px < x < right:
            return "move"
        return None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        x = event.position().x()
        if self._mode is None:
            zone = self._hit_zone(x)
            if zone in ("left", "right"):
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif zone == "move":
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.unsetCursor()
            return

        w = max(1, self.width())
        delta_mb = round(((x - self._drag_origin_x) / w) * self._total)
        before, size = self._orig_before, self._orig_size

        if self._mode == "move":
            before = max(0, min(self._total - size, self._orig_before + delta_mb))
        elif self._mode == "right":
            max_sz = self._total - before
            size = max(self._min_size, min(max_sz, self._orig_size + delta_mb))
        elif self._mode == "left":
            end = self._orig_before + self._orig_size
            before = max(0, min(end - self._min_size, self._orig_before + delta_mb))
            size = end - before

        if before != self._before or size != self._size:
            self._before, self._size = before, size
            self.update()
            self.rangeChanged.emit(before, size)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        zone = self._hit_zone(event.position().x())
        if zone is None:
            return
        self._mode = zone
        self._drag_origin_x = event.position().x()
        self._orig_before = self._before
        self._orig_size = self._size
        if zone == "move":
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._mode is not None:
            self._mode = None
            self.mouseMoveEvent(event)
            self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)

        # Hatched unallocated recessed track
        track = QRectF(0, 0, w, h)
        track_path = QPainterPath()
        track_path.addRoundedRect(track, 10, 10)
        p.fillPath(track_path, QColor(PALETTE["bg_track"]))
        p.save()
        p.setClipPath(track_path)
        p.fillRect(QRect(0, 0, w, h), QBrush(QColor("#CBD5E1"), Qt.BrushStyle.BDiagPattern))
        p.restore()

        # Partition block with clipped top stripe
        px, pw = self._bar_rect()
        seg = QRectF(px, 3, pw, h - 6)
        seg_path = QPainterPath()
        seg_path.addRoundedRect(seg, 7, 7)
        body_col = PALETTE["bg_selected"] if self._mode else PALETTE["bg_panel"]
        p.fillPath(seg_path, QColor(body_col))

        stripe = fs_stripe_color(self._fstype, False, False)
        p.save()
        p.setClipPath(seg_path)
        p.fillRect(QRectF(px, 3, pw, 6), QColor(stripe))

        # Used-data floor fill
        if self._used > 0 and pw > 24:
            uw = min(pw - 24, max(6, int((self._used / self._total) * w)))
            p.setBrush(QColor(stripe))
            p.drawRoundedRect(QRectF(px + 12, h - 12, uw, 5), 2.5, 2.5)

        # Left & right draggable solid matte handles
        h_col = QColor(PALETTE["accent"])
        for hx in (px, px + pw - _HANDLE_W):
            p.fillRect(QRectF(hx, 9, _HANDLE_W, h - 18), h_col)
            p.setBrush(QColor("#FFFFFF"))
            cy = h / 2.0
            p.drawRoundedRect(QRectF(hx + 4, cy - 7, 1.5, 14), 0.75, 0.75)
            p.drawRoundedRect(QRectF(hx + 7, cy - 7, 1.5, 14), 0.75, 0.75)
        p.restore()

        # Centered size readout inside bar
        if pw >= 96:
            p.setPen(QColor(PALETTE["text_primary"]))
            f = p.font()
            f.setPointSize(9)
            f.setBold(True)
            p.setFont(f)
            label = format_bytes(self._size * MIB)
            p.drawText(QRect(px + _HANDLE_W, 9, pw - _HANDLE_W * 2, h - 20),
                       Qt.AlignmentFlag.AlignCenter, label)
        p.end()
