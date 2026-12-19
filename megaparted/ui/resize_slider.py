"""Interactive AOMEI Resize/Move/Create partition bar with unit-aware ruler and drag snap."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import QWidget

from megaparted.ui.theme import PALETTE, fs_stripe_color
from megaparted.ui.unit_controls import format_mb_unit, format_ruler_unit, snap_drag_mb

HANDLE_W = 14
HIT_PAD = 12
TOP_H = 22
BAR_H = 54
BAR_Y = TOP_H + 2
RULER_Y = BAR_Y + BAR_H + 4


def draw_grip(p: QPainter, hx: float, y: float, h: float, active: bool) -> None:
    """Draw a solid matte draggable handle with crisp dual grip ticks."""
    col = PALETTE["accent_hover" if active else "accent"]
    p.fillRect(QRectF(hx, y, HANDLE_W, h), QColor(col))
    p.setBrush(QColor("#FFFFFF"))
    cy = y + h / 2.0
    p.drawRoundedRect(QRectF(hx + 4.5, cy - 8, 1.8, 16), 0.9, 0.9)
    p.drawRoundedRect(QRectF(hx + 8.0, cy - 8, 1.8, 16), 0.9, 0.9)


def draw_ruler(p: QPainter, w: int, total_mb: int, unit: str) -> None:
    """Draw a 5-point proportional scale ruler (0%..100%) in the active display unit."""
    f = QFont(p.font())
    f.setPointSize(8)
    p.setFont(f)
    for i in range(5):
        frac = i / 4.0
        tx = int(frac * (w - 2)) + 1
        p.fillRect(QRect(tx, RULER_Y, 1, 5), QColor("#94A3B8"))
        lbl = format_ruler_unit(round(total_mb * frac), unit)
        p.setPen(QColor(PALETTE["text_muted"]))
        if i == 0:
            p.drawText(QRect(0, RULER_Y + 6, 94, 14), Qt.AlignmentFlag.AlignLeft, lbl)
        elif i == 4:
            p.drawText(QRect(w - 104, RULER_Y + 6, 104, 14), Qt.AlignmentFlag.AlignRight, lbl)
        else:
            p.drawText(QRect(tx - 52, RULER_Y + 6, 104, 14), Qt.AlignmentFlag.AlignCenter, lbl)


class DraggableResizeBar(QWidget):
    """Graphical Resize/Move/Create bar synced to active GB/MB unit with smooth GB snapping."""

    rangeChanged = pyqtSignal(int, int)

    def __init__(
        self,
        fstype: str | None,
        allow_move: bool = True,
        unit: str = "GB",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._fstype, self._allow_move = fstype, allow_move
        self._unit = "GB" if unit == "GB" else "MB"
        self._total, self._before, self._size, self._min_size, self._used = 100, 0, 100, 1, 0
        self._mode: str | None = None
        self._hover_zone: str | None = None
        self._drag_origin_x = 0.0
        self._orig_before, self._orig_size = 0, 100
        self.setFixedHeight(104)
        self.setMouseTracking(True)

    def set_unit(self, unit: str) -> None:
        self._unit = "GB" if unit == "GB" else "MB"
        self.update()

    def set_fstype(self, fstype: str) -> None:
        self._fstype = fstype
        self.update()

    def set_metrics(
        self, total: int, before: int, size: int, min_size: int = 1, used: int = 0
    ) -> None:
        """Update displayed MiB geometry from dialog controls."""
        self._total = max(1, total)
        self._min_size = max(1, min(min_size, self._total))
        self._size = max(self._min_size, min(size, self._total))
        self._before = 0 if not self._allow_move else max(0, min(before, self._total - self._size))
        self._used = max(0, used)
        self.update()

    def _bar_rect(self) -> tuple[int, int]:
        w = max(1, self.width())
        px = int((self._before / self._total) * w)
        pw = max(32, int((self._size / self._total) * w))
        if px + pw > w:
            px = max(0, w - pw)
        return px, pw

    def _hit_zone(self, x: float, y: float) -> str | None:
        if not (BAR_Y - 4 <= y <= BAR_Y + BAR_H + 4):
            return None
        px, pw = self._bar_rect()
        right = px + pw
        if self._allow_move and abs(x - px) <= HIT_PAD:
            return "left"
        if abs(x - right) <= HIT_PAD:
            return "right"
        if self._allow_move and px < x < right:
            return "move"
        return None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        x, y = event.position().x(), event.position().y()
        if self._mode is None:
            zone = self._hit_zone(x, y)
            if zone != self._hover_zone:
                self._hover_zone = zone
                self.update()
            if zone in ("left", "right"):
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif zone == "move":
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.unsetCursor()
            return

        w = max(1, self.width())
        delta = ((x - self._drag_origin_x) / w) * self._total
        before, size = self._orig_before, self._orig_size
        if self._mode == "move":
            before = snap_drag_mb(
                self._orig_before + delta, self._total, self._unit, 0, self._total - size
            )
        elif self._mode == "right":
            size = snap_drag_mb(
                self._orig_size + delta,
                self._total,
                self._unit,
                self._min_size,
                self._total - before,
            )
        elif self._mode == "left":
            end = self._orig_before + self._orig_size
            before = snap_drag_mb(
                self._orig_before + delta, self._total, self._unit, 0, end - self._min_size
            )
            size = end - before

        if before != self._before or size != self._size:
            self._before, self._size = before, size
            self.update()
            self.rangeChanged.emit(before, size)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        zone = self._hit_zone(event.position().x(), event.position().y())
        if zone is None:
            return
        self._mode = zone
        self._drag_origin_x = event.position().x()
        self._orig_before, self._orig_size = self._before, self._size
        if zone == "move":
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._mode is not None:
            self._mode = None
            self.mouseMoveEvent(event)
            self.update()

    def leaveEvent(self, _event: QEvent | None) -> None:
        self._hover_zone = None
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, u = self.width(), self._unit
        after = max(0, self._total - self._before - self._size)

        f_sm = QFont(self.font())
        f_sm.setPointSize(8)
        f_sm.setBold(True)
        p.setFont(f_sm)
        if self._allow_move:
            p.setPen(QColor(PALETTE["warning"] if self._before > 0 else PALETTE["text_muted"]))
            p.drawText(
                QRect(0, 0, w // 3, TOP_H),
                Qt.AlignmentFlag.AlignLeft,
                f"Before: {format_mb_unit(self._before, u)}",
            )
            p.setPen(QColor(PALETTE["text_primary"]))
            p.drawText(
                QRect(0, 0, w, TOP_H),
                Qt.AlignmentFlag.AlignCenter,
                f"Size: {format_mb_unit(self._size, u)}",
            )
        else:
            p.setPen(QColor(PALETTE["text_primary"]))
            p.drawText(
                QRect(0, 0, w // 2, TOP_H),
                Qt.AlignmentFlag.AlignLeft,
                f"New Partition: {format_mb_unit(self._size, u)}",
            )

        p.setPen(QColor(PALETTE["warning"] if after > 0 else PALETTE["text_muted"]))
        after_lbl = "Unallocated" if not self._allow_move else "After"
        p.drawText(
            QRect(w - w // 2, 0, w // 2, TOP_H),
            Qt.AlignmentFlag.AlignRight,
            f"{after_lbl}: {format_mb_unit(after, u)}",
        )

        p.setPen(Qt.PenStyle.NoPen)
        track = QRectF(0, BAR_Y, w, BAR_H)
        t_path = QPainterPath()
        t_path.addRoundedRect(track, 9, 9)
        p.fillPath(t_path, QColor(PALETTE["bg_track"]))
        p.save()
        p.setClipPath(t_path)
        p.fillRect(track, QBrush(QColor("#CBD5E1"), Qt.BrushStyle.BDiagPattern))
        p.restore()

        px, pw = self._bar_rect()
        seg = QRectF(px, BAR_Y + 2, pw, BAR_H - 4)
        s_path = QPainterPath()
        s_path.addRoundedRect(seg, 7, 7)
        p.fillPath(s_path, QColor("#EBF3FE" if self._mode else PALETTE["bg_panel"]))
        stripe = fs_stripe_color(self._fstype, False, False)

        p.save()
        p.setClipPath(s_path)
        left_pad = HANDLE_W if self._allow_move else 0
        inner_w = max(0, pw - left_pad - HANDLE_W)
        if self._used > 0 and inner_w > 4:
            uw = min(inner_w, max(4, int((self._used / self._total) * w)))
            p.fillRect(QRectF(px + left_pad, BAR_Y + 7, uw, BAR_H - 9), QColor("#CFE2FC"))
            p.fillRect(
                QRectF(px + left_pad + uw - 2, BAR_Y + 7, 2, BAR_H - 9),
                QColor(PALETTE["accent"]),
            )
        p.fillRect(QRectF(px, BAR_Y + 2, pw, 5), QColor(stripe))

        if self._allow_move:
            l_act = self._mode == "left" or self._hover_zone == "left"
            draw_grip(p, px, BAR_Y + 7, BAR_H - 9, l_act)
        r_act = self._mode == "right" or self._hover_zone == "right"
        draw_grip(p, px + pw - HANDLE_W, BAR_Y + 7, BAR_H - 9, r_act)
        p.restore()

        if inner_w >= 76:
            p.setPen(QColor(PALETTE["text_primary"]))
            f_b = QFont(self.font())
            f_b.setPointSize(9)
            f_b.setBold(True)
            p.setFont(f_b)
            p.drawText(
                QRect(px + left_pad, BAR_Y + 7, inner_w, BAR_H - 9),
                Qt.AlignmentFlag.AlignCenter,
                format_mb_unit(self._size, u),
            )

        draw_ruler(p, w, self._total, u)
        p.end()
