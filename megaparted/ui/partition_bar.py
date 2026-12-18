"""Refined AOMEI solid matte partition strip with clipped top stripes, hatch gaps, and tooltips."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import QSizePolicy, QToolTip, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, format_bytes
from megaparted.ui.theme import PALETTE, fs_stripe_color


class AomeiPartitionBar(QWidget):
    """Painted AOMEI-style partition bar with clipped flush stripes, hatch gaps, and tooltips."""

    segmentClicked = pyqtSignal(str, object)
    segmentRightClicked = pyqtSignal(str, object, QPoint)
    segmentActivated = pyqtSignal(str, object)

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._disk = disk
        self._selected_key: tuple[bool, int, str] | None = None
        self._hover_idx: int = -1
        self._rects: list[tuple[QRect, PartitionInfo]] = []
        self.setMinimumHeight(78)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_selection(self, part: PartitionInfo | None) -> None:
        self._selected_key = (
            (part.is_unallocated, part.start_b, part.name) if part is not None else None
        )
        self.update()

    def _compute_rects(self) -> list[tuple[QRect, PartitionInfo]]:
        segs = self._disk.layout
        if not segs:
            return []
        pad = 4
        w, h, gap, min_w = max(1, self.width() - pad * 2), max(1, self.height() - pad * 2), 5, 74
        total_bytes = sum(max(1, s.size) for s in segs)
        usable_w = max(1, w - gap * (len(segs) - 1))

        widths = [max(min_w, int((max(1, s.size) / total_bytes) * usable_w)) for s in segs]
        sum_w = sum(widths)
        if sum_w > usable_w and sum_w > 0:
            scale = usable_w / sum_w
            widths = [max(30, int(x * scale)) for x in widths]
        if widths:
            widths[-1] = max(30, widths[-1] + (usable_w - sum(widths)))

        out: list[tuple[QRect, PartitionInfo]] = []
        x = pad
        for seg, sw in zip(segs, widths, strict=True):
            out.append((QRect(x, pad, sw, h), seg))
            x += sw + gap
        return out

    def _tooltip_text(self, seg: PartitionInfo) -> str:
        if seg.is_unallocated:
            return f"Unallocated Space on /dev/{self._disk.name}\nCapacity: {seg.size_human}"
        fs = (seg.fstype or "RAW").upper()
        title = f"/dev/{seg.name}" + (f" ({seg.label})" if seg.label else "")
        lines = [title, f"File System: {fs}  |  Capacity: {seg.size_human}"]
        if seg.fs_used is not None and seg.size > 0:
            pct = min(100, int((seg.fs_used / seg.size) * 100))
            lines.append(f"Used: {format_bytes(seg.fs_used)} ({pct}%)")
        if seg.mountpoints:
            lines.append(f"Mount: {', '.join(seg.mountpoints)}")
        if seg.flags:
            lines.append(f"Flags: {', '.join(seg.flags)}")
        lines.append("Alignment: 4K Aligned" if seg.aligned_4k else "Alignment: Unaligned")
        if seg.pending_tag:
            lines.append(f"Pending Stage: {seg.pending_tag}")
        return "\n".join(lines)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        # Soft recessed disk track housing all partition blocks
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PALETTE["bg_track"]))
        painter.drawRoundedRect(QRect(0, 0, w, h), 10, 10)

        if not self._disk.layout:
            painter.setPen(QColor(PALETTE["text_muted"]))
            msg = (
                "Uninitialized Disk (No GPT/MBR Table) - Right-click Disk header to Initialize"
                if not self._disk.pttype
                else "Empty Partition Table"
            )
            painter.drawText(QRect(14, 0, w - 28, h), Qt.AlignmentFlag.AlignVCenter, msg)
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
            stripe_hex = (
                PALETTE["warning"]
                if seg.pending_tag
                else fs_stripe_color(seg.fstype, seg.is_unallocated, self._disk.is_system)
            )

            clip_path = QPainterPath()
            clip_path.addRoundedRect(QRectF(rect), 7.0, 7.0)
            painter.save()
            painter.setClipPath(clip_path)

            if seg.is_unallocated:
                bg = PALETTE["bg_selected"] if is_sel else (
                    PALETTE["bg_hover"] if is_hov else "#E7EDF5"
                )
                painter.fillRect(rect, QColor(bg))
                painter.fillRect(rect, QBrush(QColor("#CBD5E1"), Qt.BrushStyle.BDiagPattern))
            else:
                bg = (
                    PALETTE["bg_selected"]
                    if is_sel
                    else ("#F5F9FF" if is_hov else PALETTE["bg_panel"])
                )
                painter.fillRect(rect, QColor(bg))
                # Flush clipped top 6px AOMEI color bar
                painter.fillRect(QRect(rect.x(), rect.y(), rect.width(), 6), QColor(stripe_hex))

            # Selected bottom accent bar (replaces ugly borders while giving crisp focus)
            if is_sel:
                painter.fillRect(
                    QRect(rect.x(), rect.bottom() - 2, rect.width(), 3), QColor(PALETTE["accent"])
                )

            # Bottom usage progress meter inside formatted partitions
            if not seg.is_unallocated and seg.fs_used is not None and seg.size > 0:
                ratio = max(0.0, min(1.0, seg.fs_used / seg.size))
                bar_w = max(0, rect.width() - 18)
                bar_y = rect.bottom() - 11
                painter.setBrush(QColor(PALETTE["bg_track"]))
                painter.drawRoundedRect(QRect(rect.x() + 9, bar_y, bar_w, 5), 2, 2)
                if ratio > 0:
                    painter.setBrush(QColor(stripe_hex))
                    painter.drawRoundedRect(
                        QRect(rect.x() + 9, bar_y, max(4, int(bar_w * ratio)), 5), 2, 2
                    )

            if rect.width() >= 48:
                tx, tw = rect.x() + 9, rect.width() - 18
                painter.setFont(f_title)
                painter.setPen(
                    QColor(PALETTE["text_muted"] if seg.is_unallocated else PALETTE["text_primary"])
                )
                base_lbl = "Unallocated" if seg.is_unallocated else (seg.label or seg.name)
                tag_s = f"  [{seg.pending_tag}]" if seg.pending_tag else ""
                el1 = painter.fontMetrics().elidedText(
                    base_lbl + tag_s, Qt.TextElideMode.ElideRight, tw
                )
                painter.drawText(QRect(tx, rect.y() + 13, tw, 18), Qt.AlignmentFlag.AlignLeft, el1)

                painter.setFont(f_sub)
                painter.setPen(
                    QColor(PALETTE["warning"] if seg.pending_tag else PALETTE["text_secondary"])
                )
                fs_txt = "" if seg.is_unallocated else f"{(seg.fstype or 'RAW').upper()} · "
                el2 = painter.fontMetrics().elidedText(
                    f"{fs_txt}{seg.size_human}", Qt.TextElideMode.ElideRight, tw
                )
                painter.drawText(QRect(tx, rect.y() + 33, tw, 16), Qt.AlignmentFlag.AlignLeft, el2)

            painter.restore()
        painter.end()

    def _hit_test(self, pos: QPoint) -> tuple[int, PartitionInfo | None]:
        for idx, (rect, seg) in enumerate(self._rects):
            if rect.contains(pos):
                return idx, seg
        return -1, None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        idx, seg = self._hit_test(event.position().toPoint())
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.update()
        if seg is not None:
            QToolTip.showText(event.globalPosition().toPoint(), self._tooltip_text(seg), self)
        else:
            QToolTip.hideText()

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

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        _, seg = self._hit_test(event.position().toPoint())
        if seg is not None and event.button() == Qt.MouseButton.LeftButton:
            self.segmentActivated.emit(self._disk.name, seg)
