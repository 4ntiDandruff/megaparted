"""AOMEI v10.10-v11.0 proportional partition strip with 7px 3-state usage bar & matte selection."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import QSizePolicy, QToolTip, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, format_bytes, format_dec_id
from megaparted.ui.palette import PALETTE


def usage_bar_color(
    used_ratio: float | None, is_selected: bool, is_unallocated: bool
) -> str:
    """Return AOMEI v10.10 3-state usage bar color: muted #93A5C1, blue #2568FF, red #F63F42."""
    if is_unallocated:
        return PALETTE["fs_unalloc"]
    if used_ratio is not None and used_ratio >= 0.90:
        return PALETTE["bar_critical"]
    if is_selected:
        return PALETTE["bar_selected"]
    return PALETTE["bar_normal"]


class AomeiPartitionBar(QWidget):
    """Painted AOMEI-style partition strip with thin 7px rounded 3-state top usage bar."""

    segmentClicked = pyqtSignal(str, object)
    segmentRightClicked = pyqtSignal(str, object, QPoint)
    segmentActivated = pyqtSignal(str, object)

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._disk = disk
        self._selected_key: tuple[bool, int, str] | None = None
        self._hover_idx: int = -1
        self._rects: list[tuple[QRect, PartitionInfo]] = []
        self.setFixedHeight(78)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_selection(self, part: PartitionInfo | None) -> None:
        self._selected_key = (
            (part.is_unallocated, part.start_b, part.name) if part is not None else None
        )
        self.update()

    def _compute_rects(self) -> list[tuple[QRect, PartitionInfo]]:
        """Allocate widths honestly by byte share with small floors for tiny EFI/gap slices."""
        segs = self._disk.layout
        if not segs:
            return []
        pad, gap = 3, 5
        w = max(1, self.width() - pad * 2)
        h = max(1, self.height() - pad * 2)
        usable_w = max(1, w - gap * (len(segs) - 1))
        total_b = max(1, sum(max(1, s.size) for s in segs))

        mins: list[int] = []
        for s in segs:
            share = s.size / total_b
            if s.is_unallocated and share < 0.01:
                mins.append(12)
            elif share < 0.015:
                mins.append(18)
            elif share < 0.05:
                mins.append(28)
            else:
                mins.append(54)

        min_sum = sum(mins)
        if min_sum >= usable_w:
            scale = usable_w / max(1, min_sum)
            widths = [max(10, int(m * scale)) for m in mins]
        else:
            rem_w = usable_w - min_sum
            widths = [
                m + int((max(1, s.size) / total_b) * rem_w)
                for m, s in zip(mins, segs, strict=True)
            ]

        diff = usable_w - sum(widths)
        if widths and diff != 0:
            big_i = max(range(len(segs)), key=lambda i: segs[i].size)
            widths[big_i] = max(10, widths[big_i] + diff)

        out: list[tuple[QRect, PartitionInfo]] = []
        x = pad
        for seg, sw in zip(segs, widths, strict=True):
            out.append((QRect(x, pad, sw, h), seg))
            x += sw + gap
        return out

    def _tooltip_text(self, seg: PartitionInfo) -> str:
        total_b = max(1, self._disk.size)
        share_pct = (seg.size / total_b) * 100.0
        if seg.is_unallocated:
            return (
                f"Unallocated Space on /dev/{self._disk.name}\n"
                f"Size: {seg.size_human} ({format_dec_id(share_pct, 1)}% of disk)"
            )
        fs = (seg.fstype or "RAW").upper()
        title = f"/dev/{seg.name}" + (f" ({seg.label})" if seg.label else "")
        lines = [
            title,
            f"FS: {fs} · Capacity: {seg.size_human} ({format_dec_id(share_pct, 1)}% of disk)",
        ]
        if seg.fs_used is not None and seg.size > 0:
            pct = min(100, round((seg.fs_used / seg.size) * 100))
            free_b = max(0, seg.size - seg.fs_used)
            lines.append(
                f"Used: {format_bytes(seg.fs_used)} ({pct}%) · Free: {format_bytes(free_b)}"
            )
        if seg.mountpoints:
            lines.append(f"Mount: {', '.join(seg.mountpoints)}")
        if seg.flags:
            lines.append(f"Flags: {', '.join(seg.flags)}")
        lines.append("Alignment: 4K Aligned" if seg.aligned_4k else "Alignment: Unaligned")
        return "\n".join(lines)

    def paintEvent(self, event: QPaintEvent | None) -> None:
        _ = event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.fillRect(self.rect(), QColor(PALETTE["bg_subtle"]))

        self._rects = self._compute_rects()
        f_title = QFont(self.font())
        f_title.setPointSize(9)
        f_title.setBold(True)
        f_sub = QFont(self.font())
        f_sub.setPointSize(8)

        for idx, (rect, seg) in enumerate(self._rects):
            key = (seg.is_unallocated, seg.start_b, seg.name)
            is_sel, is_hov = key == self._selected_key, idx == self._hover_idx
            ratio = (
                max(0.0, min(1.0, seg.fs_used / seg.size))
                if (not seg.is_unallocated and seg.fs_used is not None and seg.size > 0)
                else None
            )

            clip_path = QPainterPath()
            clip_path.addRoundedRect(QRectF(rect), 6.0, 6.0)
            painter.save()
            painter.setClipPath(clip_path)

            if seg.is_unallocated:
                bg = (
                    PALETTE["bg_selected"] if is_sel
                    else (PALETTE["bg_hover"] if is_hov else "#E7EDF5")
                )
                painter.fillRect(rect, QColor(bg))
                painter.fillRect(rect, QBrush(QColor("#CBD5E1"), Qt.BrushStyle.BDiagPattern))
            else:
                base_bg = (
                    PALETTE["bg_selected"] if is_sel
                    else (PALETTE["bg_hover"] if is_hov else PALETTE["bg_panel"])
                )
                painter.fillRect(rect, QColor(base_bg))

                # Thin 7px rounded AOMEI top usage bar inside #E6ECF2 track
                if rect.width() >= 22:
                    bx, by = rect.x() + 8, rect.y() + 8
                    bw, bh = max(8, rect.width() - 16), 7
                    painter.setBrush(QColor(PALETTE["bg_track"]))
                    painter.drawRoundedRect(QRectF(bx, by, bw, bh), 3.5, 3.5)
                    fill_hex = (
                        PALETTE["warning"]
                        if seg.pending_tag
                        else usage_bar_color(ratio, is_sel, False)
                    )
                    fill_w = bw if ratio is None else max(4, round(bw * ratio))
                    if ratio is None or ratio > 0.0:
                        painter.setBrush(QColor(fill_hex))
                        painter.drawRoundedRect(QRectF(bx, by, fill_w, bh), 3.5, 3.5)

            # Deep navy matte focus indicator on selected tile (100% borderless Opsi A)
            if is_sel:
                painter.fillRect(
                    QRect(rect.x(), rect.y(), 3, rect.height()),
                    QColor(PALETTE["selection_navy"]),
                )

            if rect.width() >= 54:
                tx = rect.x() + 9
                tw = max(10, rect.width() - 16)
                painter.setFont(f_title)
                painter.setPen(
                    QColor(PALETTE["text_muted"] if seg.is_unallocated else PALETTE["text_primary"])
                )
                base_lbl = "Unallocated" if seg.is_unallocated else (seg.label or seg.name)
                tag_s = f" [{seg.pending_tag}]" if seg.pending_tag else ""
                el1 = painter.fontMetrics().elidedText(
                    base_lbl + tag_s, Qt.TextElideMode.ElideRight, tw
                )
                painter.drawText(QRect(tx, rect.y() + 20, tw, 17), Qt.AlignmentFlag.AlignLeft, el1)

                painter.setFont(f_sub)
                painter.setPen(
                    QColor(PALETTE["warning"] if seg.pending_tag else PALETTE["text_secondary"])
                )
                if seg.is_unallocated:
                    sub1, sub2 = seg.size_human, "Free Space"
                else:
                    free_s = f" ({100 - round(ratio * 100)}% free)" if ratio is not None else ""
                    sub1 = f"{seg.size_human}{free_s}"
                    fs_s = (seg.fstype or "RAW").upper()
                    fl = ",".join(seg.flags[:2]) if seg.flags else "Primary"
                    sub2 = f"{fs_s}, {fl}"
                el2 = painter.fontMetrics().elidedText(sub1, Qt.TextElideMode.ElideRight, tw)
                el3 = painter.fontMetrics().elidedText(sub2, Qt.TextElideMode.ElideRight, tw)
                painter.drawText(QRect(tx, rect.y() + 38, tw, 15), Qt.AlignmentFlag.AlignLeft, el2)
                painter.drawText(QRect(tx, rect.y() + 53, tw, 15), Qt.AlignmentFlag.AlignLeft, el3)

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

    def leaveEvent(self, _event: QEvent | None) -> None:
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
