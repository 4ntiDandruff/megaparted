"""True-scale AOMEI solid matte partition strip with filled used area, hatch gaps, and tooltips."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import QSizePolicy, QToolTip, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, format_bytes, format_dec_id
from megaparted.ui.theme import PALETTE, fs_stripe_color


def _used_tint(ratio: float) -> str:
    """Return subtle solid matte fill tint representing filled data area inside a partition."""
    if ratio >= 0.90:
        return "#F9D6D6"
    if ratio >= 0.75:
        return "#FDE8BD"
    return "#DFECFC"


class AomeiPartitionBar(QWidget):
    """Painted AOMEI-style proportional partition bar with clear filled-data area & tooltips."""

    segmentClicked = pyqtSignal(str, object)
    segmentRightClicked = pyqtSignal(str, object, QPoint)
    segmentActivated = pyqtSignal(str, object)

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._disk = disk
        self._selected_key: tuple[bool, int, str] | None = None
        self._hover_idx: int = -1
        self._rects: list[tuple[QRect, PartitionInfo]] = []
        self.setFixedHeight(76)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_selection(self, part: PartitionInfo | None) -> None:
        self._selected_key = (
            (part.is_unallocated, part.start_b, part.name) if part is not None else None
        )
        self.update()

    def _compute_rects(self) -> list[tuple[QRect, PartitionInfo]]:
        """Allocate widths honestly by byte share; tiny gaps stay slim instead of inflating."""
        segs = self._disk.layout
        if not segs:
            return []
        pad, gap = 4, 4
        w = max(1, self.width() - pad * 2)
        h = max(1, self.height() - pad * 2)
        usable_w = max(1, w - gap * (len(segs) - 1))
        total_b = max(1, sum(max(1, s.size) for s in segs))

        # Assign honest minimal floors only so tiny partitions remain clickable without distorting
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
                mins.append(48)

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
            # Give rounding remainder to the largest segment so small gaps never stretch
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
            pct = min(100, int((seg.fs_used / seg.size) * 100))
            free_b = max(0, seg.size - seg.fs_used)
            lines.append(
                f"Used: {format_bytes(seg.fs_used)} ({pct}%) · Free: {format_bytes(free_b)}"
            )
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
        total_b = max(1, self._disk.size)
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
                bg = (
                    PALETTE["bg_selected"]
                    if is_sel
                    else (PALETTE["bg_hover"] if is_hov else "#E7EDF5")
                )
                painter.fillRect(rect, QColor(bg))
                painter.fillRect(rect, QBrush(QColor("#CBD5E1"), Qt.BrushStyle.BDiagPattern))
            else:
                base_bg = (
                    "#E8F1FD"
                    if is_sel
                    else ("#F7FAFF" if is_hov else PALETTE["bg_panel"])
                )
                painter.fillRect(rect, QColor(base_bg))

                # Proportional filled-data body region (clearly shows Used vs Free inside block)
                if seg.fs_used is not None and seg.size > 0:
                    ratio = max(0.0, min(1.0, seg.fs_used / seg.size))
                    if ratio > 0.0:
                        used_w = max(4, int(rect.width() * ratio))
                        tint = "#CFE2FC" if is_sel else _used_tint(ratio)
                        painter.fillRect(
                            QRect(rect.x(), rect.y() + 5, used_w, rect.height() - 5),
                            QColor(tint),
                        )

                # Single clean top 5px identity stripe (FS color / OS Lock / Pending)
                painter.fillRect(QRect(rect.x(), rect.y(), rect.width(), 5), QColor(stripe_hex))

            # Clean left 4px focus bar when selected (never collides with used area or top stripe)
            if is_sel:
                painter.fillRect(
                    QRect(rect.x(), rect.y(), 4, rect.height()), QColor(PALETTE["accent"])
                )

            if rect.width() >= 54:
                tx = rect.x() + (11 if is_sel else 9)
                tw = rect.width() - (tx - rect.x()) - 8
                share_pct = round((seg.size / total_b) * 100)
                show_share = rect.width() >= 150 and share_pct >= 1

                title_w = tw - 38 if show_share else tw
                painter.setFont(f_title)
                painter.setPen(
                    QColor(PALETTE["text_muted"] if seg.is_unallocated else PALETTE["text_primary"])
                )
                base_lbl = "Unallocated" if seg.is_unallocated else (seg.label or seg.name)
                tag_s = f" [{seg.pending_tag}]" if seg.pending_tag else ""
                el1 = painter.fontMetrics().elidedText(
                    base_lbl + tag_s, Qt.TextElideMode.ElideRight, max(10, title_w)
                )
                painter.drawText(
                    QRect(tx, rect.y() + 13, max(10, title_w), 18), Qt.AlignmentFlag.AlignLeft, el1
                )

                if show_share:
                    painter.setFont(f_sub)
                    painter.setPen(QColor(PALETTE["text_muted"]))
                    painter.drawText(
                        QRect(rect.right() - 44, rect.y() + 14, 36, 16),
                        Qt.AlignmentFlag.AlignRight,
                        f"{share_pct}%",
                    )

                painter.setFont(f_sub)
                painter.setPen(
                    QColor(PALETTE["warning"] if seg.pending_tag else PALETTE["text_secondary"])
                )
                if seg.is_unallocated:
                    sub_txt = seg.size_human
                else:
                    fs_s = (seg.fstype or "RAW").upper()
                    used_s = ""
                    if seg.fs_used is not None and seg.size > 0 and rect.width() >= 170:
                        u_pct = min(100, int((seg.fs_used / seg.size) * 100))
                        used_s = f" · {u_pct}% used"
                    sub_txt = f"{fs_s} · {seg.size_human}{used_s}"
                el2 = painter.fontMetrics().elidedText(sub_txt, Qt.TextElideMode.ElideRight, tw)
                painter.drawText(QRect(tx, rect.y() + 36, tw, 16), Qt.AlignmentFlag.AlignLeft, el2)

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
