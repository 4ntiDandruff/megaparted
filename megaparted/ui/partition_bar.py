"""Borderless solid matte AOMEI partition strip widget with top color stripe & used bar."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent
from PyQt6.QtWidgets import QSizePolicy, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.ui.theme import PALETTE, fs_stripe_color


class AomeiPartitionBar(QWidget):
    """Painted AOMEI-style partition bar showing proportional blocks, stripes, and usage."""

    segmentClicked = pyqtSignal(str, object)
    segmentRightClicked = pyqtSignal(str, object, QPoint)

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._disk = disk
        self._selected_key: tuple[bool, int, str] | None = None
        self._hover_idx: int = -1
        self._rects: list[tuple[QRect, PartitionInfo]] = []
        self.setMinimumHeight(74)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def set_selection(self, part: PartitionInfo | None) -> None:
        """Update selected segment highlight on this disk bar."""
        self._selected_key = (
            (part.is_unallocated, part.start_b, part.name) if part is not None else None
        )
        self.update()

    def _compute_rects(self) -> list[tuple[QRect, PartitionInfo]]:
        segs = self._disk.layout
        if not segs:
            return []
        w, h, gap, min_w = max(1, self.width()), max(1, self.height()), 4, 76
        total_bytes = sum(max(1, s.size) for s in segs)
        usable_w = max(1, w - gap * (len(segs) - 1))

        widths = [max(min_w, int((max(1, s.size) / total_bytes) * usable_w)) for s in segs]
        sum_w = sum(widths)
        if sum_w > usable_w and sum_w > 0:
            scale = usable_w / sum_w
            widths = [max(24, int(x * scale)) for x in widths]
        if widths:
            widths[-1] = max(24, widths[-1] + (usable_w - sum(widths)))

        out: list[tuple[QRect, PartitionInfo]] = []
        x = 0
        for seg, sw in zip(segs, widths, strict=True):
            out.append((QRect(x, 2, sw, h - 4), seg))
            x += sw + gap
        return out

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        if not self._disk.layout:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(PALETTE["bg_subtle"]))
            painter.drawRoundedRect(QRect(0, 2, w, h - 4), 8, 8)
            painter.setPen(QColor(PALETTE["text_muted"]))
            msg = (
                "Uninitialized Disk (No GPT/MBR Table) - Right-click Disk header to Initialize"
                if not self._disk.pttype
                else "Empty Partition Table"
            )
            painter.drawText(QRect(12, 2, w - 24, h - 4), Qt.AlignmentFlag.AlignVCenter, msg)
            painter.end()
            return

        self._rects = self._compute_rects()
        f_title = QFont(self.font())
        f_title.setPointSize(9)
        f_title.setBold(True)
        f_sub = QFont(self.font())
        f_sub.setPointSize(8)

        for idx, (rect, seg) in enumerate(self._rects):
            key = (seg.is_unallocated, seg.start_b, seg.name)
            is_sel, is_hov = key == self._selected_key, idx == self._hover_idx
            if seg.is_unallocated:
                bg = (
                    PALETTE["bg_selected"]
                    if is_sel
                    else (PALETTE["bg_hover"] if is_hov else PALETTE["bg_canvas"])
                )
            else:
                bg = (
                    PALETTE["bg_selected"]
                    if is_sel
                    else (PALETTE["bg_hover"] if is_hov else PALETTE["bg_subtle"])
                )

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(bg))
            painter.drawRoundedRect(rect, 8, 8)

            stripe_hex = (
                PALETTE["warning"]
                if seg.pending_tag
                else fs_stripe_color(seg.fstype, seg.is_unallocated, self._disk.is_system)
            )
            painter.setBrush(QColor(stripe_hex))
            painter.drawRoundedRect(QRect(rect.x(), rect.y(), rect.width(), 6), 3, 3)

            if not seg.is_unallocated and seg.fs_used is not None and seg.size > 0:
                ratio = max(0.0, min(1.0, seg.fs_used / seg.size))
                bar_w = max(0, rect.width() - 16)
                bar_y = rect.bottom() - 9
                painter.setBrush(QColor("#DCE3EC"))
                painter.drawRoundedRect(QRect(rect.x() + 8, bar_y, bar_w, 4), 2, 2)
                if ratio > 0:
                    painter.setBrush(QColor(stripe_hex))
                    painter.drawRoundedRect(
                        QRect(rect.x() + 8, bar_y, max(4, int(bar_w * ratio)), 4), 2, 2
                    )

            if rect.width() >= 48:
                tx, tw = rect.x() + 8, rect.width() - 16
                painter.setFont(f_title)
                painter.setPen(
                    QColor(PALETTE["text_muted"] if seg.is_unallocated else PALETTE["text_primary"])
                )
                top_lbl = "Unallocated" if seg.is_unallocated else (seg.label or seg.name)
                el1 = painter.fontMetrics().elidedText(top_lbl, Qt.TextElideMode.ElideRight, tw)
                painter.drawText(QRect(tx, rect.y() + 10, tw, 18), Qt.AlignmentFlag.AlignLeft, el1)

                painter.setFont(f_sub)
                painter.setPen(QColor(PALETTE["text_secondary"]))
                fs_txt = "" if seg.is_unallocated else f"{(seg.fstype or 'RAW').upper()} · "
                el2 = painter.fontMetrics().elidedText(
                    f"{fs_txt}{seg.size_human}", Qt.TextElideMode.ElideRight, tw
                )
                painter.drawText(QRect(tx, rect.y() + 28, tw, 16), Qt.AlignmentFlag.AlignLeft, el2)

                if seg.pending_tag and rect.width() >= 76:
                    painter.setPen(QColor(PALETTE["warning"]))
                    el3 = painter.fontMetrics().elidedText(
                        f"[{seg.pending_tag}]", Qt.TextElideMode.ElideRight, tw
                    )
                    painter.drawText(
                        QRect(tx, rect.y() + 44, tw, 14), Qt.AlignmentFlag.AlignLeft, el3
                    )

        painter.end()

    def _hit_test(self, pos: QPoint) -> tuple[int, PartitionInfo | None]:
        for idx, (rect, seg) in enumerate(self._rects):
            if rect.contains(pos):
                return idx, seg
        return -1, None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        idx, _ = self._hit_test(event.position().toPoint())
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.update()

    def leaveEvent(self, _event) -> None:
        self._hover_idx = -1
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        _, seg = self._hit_test(event.position().toPoint())
        if seg is None:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.segmentClicked.emit(self._disk.name, seg)
        elif event.button() == Qt.MouseButton.RightButton:
            self.segmentClicked.emit(self._disk.name, seg)
            self.segmentRightClicked.emit(self._disk.name, seg, event.globalPosition().toPoint())
