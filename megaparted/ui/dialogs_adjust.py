"""AOMEI 1-Click Adjust Space visual multi-partition slider dialog."""

from __future__ import annotations

from PyQt6.QtCore import QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp, format_int_id
from megaparted.core.ops_quick import MIB, MIN_PART_MB, plan_one_click_adjust_ops
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE
from megaparted.ui.unit_controls import SmartSizeSpinBox, UnitToggle


class MultiPartAdjustStrip(QWidget):
    """Whole-disk strip highlighting the target partition with Royal Blue || drag handle."""

    sizeDragged = pyqtSignal(int)

    def __init__(
        self, disk: DiskInfo, target: PartitionInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._disk = disk
        self._target = target
        self._target_mb = max(MIN_PART_MB, target.size // MIB)
        self._min_mb = MIN_PART_MB
        self._max_mb = max(self._target_mb, disk.size // MIB)
        self._donor_name = ""
        self._dragging = False
        self._handle_x = 0
        self.setFixedHeight(78)
        self.setCursor(Qt.CursorShape.SplitHCursor)

    def set_bounds(
        self, min_mb: int, max_mb: int, target_mb: int, donor_name: str = ""
    ) -> None:
        self._min_mb = max(MIN_PART_MB, min_mb)
        self._max_mb = max(self._min_mb, max_mb)
        self._target_mb = max(self._min_mb, min(self._max_mb, target_mb))
        self._donor_name = donor_name
        self.update()

    def paintEvent(self, event: QPaintEvent | None) -> None:
        _ = event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(PALETTE["bg_subtle"]))

        segs = self._disk.layout
        total_mb = max(1, sum(max(1, s.size // MIB) for s in segs))
        cur_mb = max(1, self._target.size // MIB)
        delta_mb = self._target_mb - cur_mb
        x = 6
        usable_w = max(1, w - 12)
        f = QFont(self.font())
        f.setPointSize(8)
        f.setBold(True)
        p.setFont(f)

        for seg in segs:
            is_tgt = (not seg.is_unallocated) and seg.name == self._target.name
            seg_mb = self._target_mb if is_tgt else max(1, seg.size // MIB)
            if not is_tgt and delta_mb > 0:
                if self._donor_name and not seg.is_unallocated and seg.name == self._donor_name:
                    seg_mb = max(MIN_PART_MB, seg_mb - delta_mb)
                    delta_mb = 0
                elif not self._donor_name and seg.is_unallocated:
                    take = min(seg_mb - 1, delta_mb)
                    seg_mb = max(1, seg_mb - take)
                    delta_mb -= take
            sw = max(24, round((seg_mb / total_mb) * usable_w))
            rect = QRect(x, 8, min(sw, max(12, w - 6 - x)), h - 16)
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), 6.0, 6.0)
            p.fillPath(
                path,
                QColor(PALETTE["bg_selected"] if is_tgt else PALETTE["bg_panel"]),
            )
            bar_col = PALETTE["bar_selected"] if is_tgt else PALETTE["bar_normal"]
            if seg.is_unallocated:
                bar_col = PALETTE["fs_unalloc"]
            p.fillRect(
                QRect(rect.x() + 6, rect.y() + 6, max(4, rect.width() - 12), 6),
                QColor(bar_col),
            )
            p.setPen(QColor(PALETTE["text_primary"]))
            lbl = "Free" if seg.is_unallocated else (seg.label or seg.name)
            p.drawText(
                QRect(rect.x() + 6, rect.y() + 18, max(8, rect.width() - 12), 34),
                Qt.AlignmentFlag.AlignCenter,
                f"{lbl}\n{format_int_id(seg_mb)} MB",
            )
            p.setPen(Qt.PenStyle.NoPen)
            if is_tgt:
                hx = rect.right() - 10
                self._handle_x = hx
                p.setBrush(QColor(PALETTE["bar_selected"]))
                p.drawRoundedRect(QRectF(hx, rect.y() + 2, 12, rect.height() - 4), 4.0, 4.0)
                p.setBrush(QColor("#FFFFFF"))
                p.drawRect(hx + 3, rect.y() + 18, 2, rect.height() - 36)
                p.drawRect(hx + 7, rect.y() + 18, 2, rect.height() - 36)
            x += rect.width() + 4
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._update_from_x(event.position().x())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._update_from_x(event.position().x())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        _ = event
        self._dragging = False

    def _update_from_x(self, px: float) -> None:
        frac = max(0.0, min(1.0, px / max(1, self.width())))
        val = round(self._min_mb + frac * (self._max_mb - self._min_mb))
        val = max(self._min_mb, min(self._max_mb, val))
        if val != self._target_mb:
            self._target_mb = val
            self.update()
            self.sizeDragged.emit(val)


class OneClickAdjustDialog(ThemedDialog):
    """AOMEI 1-Click Adjust Space dialog allowing instant resize or neighbor space transfer."""

    def __init__(
        self, disk: DiskInfo, part: PartitionInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__("1-Click Adjust Space", width=620, parent=parent)
        self._disk = disk
        self._part = part
        self._donors = [
            s for s in disk.layout if not s.is_unallocated and s.name != part.name
        ]
        self.unit_toggle = UnitToggle("GB" if disk.size >= 1024 * MIB else "MB")
        self.add_header(
            f"1-Click Adjust Space - /dev/{part.name}",
            "Drag the blue || handle or enter a new size to borrow free space from neighbors.",
            right_widget=self.unit_toggle,
            icon_key="adjust",
        )

        self.strip = MultiPartAdjustStrip(disk, part)
        self.body.addWidget(self.strip)

        row_donor = QHBoxLayout()
        row_donor.addWidget(QLabel("Neighbor Donor Partition:"))
        self.combo_donor = QComboBox()
        for nb in self._donors:
            free_mb = max(0, (nb.size - (nb.fs_used or 0)) // MIB - 32)
            self.combo_donor.addItem(
                f"/dev/{nb.name} ({nb.label or (nb.fstype or 'RAW').upper()}) "
                f"- {format_int_id(free_mb)} MB free",
                nb.name,
            )
        if not self._donors:
            self.combo_donor.addItem("Adjacent Unallocated Space Only", "")
        row_donor.addWidget(self.combo_donor, 1)
        self.body.addLayout(row_donor)

        row_sz = QHBoxLayout()
        row_sz.addWidget(QLabel("Target Size:"))
        self.spin_target = SmartSizeSpinBox(unit=self.unit_toggle.unit)
        row_sz.addWidget(self.spin_target, 1)
        self.body.addLayout(row_sz)

        self.lbl_summary = QLabel("")
        self.lbl_summary.setStyleSheet(
            f"background-color: {PALETTE['accent_soft']}; color: {PALETTE['accent']};"
            "border-radius: 8px; padding: 8px 10px; font-weight: 600;"
        )
        self.lbl_summary.setWordWrap(True)
        self.body.addWidget(self.lbl_summary)

        self.add_footer("OK", "Cancel")

        self.unit_toggle.unitChanged.connect(self.spin_target.set_unit)
        self.combo_donor.currentIndexChanged.connect(self._refresh_bounds)
        self.strip.sizeDragged.connect(self.set_target_size_mb)
        self.spin_target.mbChanged.connect(self._on_spin_changed)
        self._refresh_bounds()

    def _selected_donor(self) -> PartitionInfo | None:
        name = str(self.combo_donor.currentData() or "")
        return next((d for d in self._donors if d.name == name), None)

    def _refresh_bounds(self) -> None:
        curr_mb = max(MIN_PART_MB, self._part.size // MIB)
        min_mb = max(MIN_PART_MB, ((self._part.fs_used or 0) // MIB) + 16)
        max_unalloc = max(curr_mb, self._part.max_resize_bytes // MIB)
        donor = self._selected_donor()
        donor_free = (
            max(0, (donor.size - (donor.fs_used or 0)) // MIB - 32) if donor else 0
        )
        max_mb = max(max_unalloc, curr_mb + donor_free)
        self._min_mb, self._max_mb = min_mb, max_mb
        self.spin_target.set_mb_range(min_mb, max_mb)
        self.spin_target.set_mb_value(curr_mb)
        self.strip.set_bounds(min_mb, max_mb, curr_mb, donor.name if donor else "")
        self._update_summary(curr_mb)

    def set_target_size_mb(self, size_mb: int) -> None:
        """Set target size in MiB cleanly across spinbox, strip, and summary."""
        self.spin_target.set_mb_value(size_mb)
        self._on_spin_changed(self.spin_target.mb_value())

    def _on_spin_changed(self, size_mb: int) -> None:
        donor = self._selected_donor()
        self.strip.set_bounds(
            self._min_mb, self._max_mb, size_mb, donor.name if donor else ""
        )
        self._update_summary(size_mb)

    def _update_summary(self, size_mb: int) -> None:
        curr_mb = max(1, self._part.size // MIB)
        delta = size_mb - curr_mb
        donor = self._selected_donor()
        if delta == 0:
            self.lbl_summary.setText(f"No size change ({format_int_id(curr_mb)} MB).")
        elif delta < 0:
            self.lbl_summary.setText(
                f"Shrink /dev/{self._part.name} by {format_int_id(abs(delta))} MB "
                f"-> {format_int_id(size_mb)} MB."
            )
        elif size_mb <= max(curr_mb, self._part.max_resize_bytes // MIB):
            self.lbl_summary.setText(
                f"Expand /dev/{self._part.name} by {format_int_id(delta)} MB into free space."
            )
        elif donor is not None:
            self.lbl_summary.setText(
                f"Transfer {format_int_id(delta)} MB free space from /dev/{donor.name} "
                f"-> /dev/{self._part.name}."
            )

    def planned_ops(self) -> list[QueuedOp]:
        """Compile current slider/spinbox state into validated staged QueuedOps."""
        return plan_one_click_adjust_ops(
            self._disk, self._part, self.spin_target.mb_value(), self._selected_donor()
        )
