"""Interactive two-partition Split divider bar and SplitDialog with unified GB/MB toggle."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QWidget

from megaparted.core.models import PartitionInfo, ResizeBounds
from megaparted.core.ops_partition import MIN_CREATE_MB
from megaparted.core.scanner import MIB
from megaparted.ui.dialogs_base import MetricCard, ThemedDialog
from megaparted.ui.dialogs_ops import FORMAT_FS_CHOICES
from megaparted.ui.resize_slider import (
    BAR_H,
    BAR_Y,
    HANDLE_W,
    HIT_PAD,
    TOP_H,
    draw_grip,
    draw_ruler,
)
from megaparted.ui.theme import PALETTE, fs_stripe_color
from megaparted.ui.unit_controls import (
    SmartSizeSpinBox,
    UnitToggle,
    default_unit_for_mb,
    format_mb_unit,
    snap_drag_mb,
)


class DraggableSplitBar(QWidget):
    """Two-partition interactive Split bar with draggable center divider and unit-aware ruler."""

    splitChanged = pyqtSignal(int)

    def __init__(
        self, orig_fs: str | None, new_fs: str, unit: str = "GB", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._orig_fs, self._new_fs = orig_fs, new_fs
        self._unit = "GB" if unit == "GB" else "MB"
        self._total, self._keep, self._min_k, self._max_k, self._used = 100, 50, 20, 80, 0
        self._dragging = False
        self._hover = False
        self.setFixedHeight(104)
        self.setMouseTracking(True)

    def set_unit(self, unit: str) -> None:
        self._unit = "GB" if unit == "GB" else "MB"
        self.update()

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
        raw = (x / w) * self._total
        keep = snap_drag_mb(raw, self._total, self._unit, self._min_k, self._max_k)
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

    def leaveEvent(self, _event: QEvent | None) -> None:
        self._hover = False
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, sx, u = self.width(), self._split_x(), self._unit
        new_mb = max(0, self._total - self._keep)

        f_sm = QFont(self.font())
        f_sm.setPointSize(8)
        f_sm.setBold(True)
        p.setFont(f_sm)
        p.setPen(QColor(PALETTE["text_primary"]))
        p.drawText(
            QRect(0, 0, w // 2, TOP_H),
            Qt.AlignmentFlag.AlignLeft,
            f"Original: {format_mb_unit(self._keep, u)}",
        )
        p.setPen(QColor(PALETTE["accent"]))
        p.drawText(
            QRect(w // 2, 0, w - w // 2, TOP_H),
            Qt.AlignmentFlag.AlignRight,
            f"New: {format_mb_unit(new_mb, u)}",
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
        p.fillRect(QRectF(0, BAR_Y, sx, 5), QColor(fs_stripe_color(self._orig_fs, False, False)))

        p.fillRect(QRectF(sx, BAR_Y, w - sx, BAR_H), QColor("#F3F7FD"))
        new_col = fs_stripe_color(self._new_fs, False, False)
        p.fillRect(QRectF(sx, BAR_Y, w - sx, 5), QColor(new_col))

        draw_grip(p, sx - HANDLE_W / 2, BAR_Y, BAR_H, self._dragging or self._hover)
        p.restore()
        draw_ruler(p, w, self._total, u)
        p.end()


class SplitDialog(ThemedDialog):
    """Split an existing partition into two adjacent partitions with unified GB/MB toggle."""

    def __init__(
        self, part: PartitionInfo, bounds: ResizeBounds, parent: QWidget | None = None
    ) -> None:
        super().__init__("Split Partition", width=550, parent=parent)
        self._part_name = part.name
        self._total_mb, self._min_keep = bounds.curr_mb, bounds.min_mb
        self._max_keep = max(self._min_keep, self._total_mb - 20)
        self._used_mb = (bounds.used_bytes // MIB) if bounds.used_bytes is not None else 0
        self._syncing = False

        u = default_unit_for_mb(self._total_mb)
        self.unit_toggle = UnitToggle(u)
        self._sub_lbl = self.add_header(f"Split /dev/{part.name}", " ", self.unit_toggle)
        self.split_bar = DraggableSplitBar(part.fstype, "ext4", unit=u)
        self.body.addWidget(self.split_bar)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_keep = MetricCard(f"Keep on /dev/{part.name}", "-")
        self.card_new = MetricCard("New Partition", "-")
        cards.addWidget(self.card_keep, 1)
        cards.addWidget(self.card_new, 1)
        self.body.addLayout(cards)

        k_row = QHBoxLayout()
        self._lbl_keep = QLabel("")
        self.spin_keep = SmartSizeSpinBox(u)
        self.spin_keep.set_mb_range(self._min_keep, self._max_keep)
        self.spin_keep.set_mb_value((self._min_keep + self._max_keep) // 2)
        k_row.addWidget(self._lbl_keep, 1)
        k_row.addWidget(self.spin_keep)
        self.body.addLayout(k_row)

        self.body.addWidget(QLabel("New Partition File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        self.body.addWidget(QLabel("New Partition Label (optional)"))
        self.edit_label = QLineEdit()
        self.edit_label.setPlaceholderText("e.g. DATA2")
        self.body.addWidget(self.edit_label)

        self.unit_toggle.unitChanged.connect(self._on_unit_changed)
        self.combo_fs.currentIndexChanged.connect(self._on_fs_changed)
        self.spin_keep.mbChanged.connect(self._on_spin_changed)
        self.split_bar.splitChanged.connect(self._on_bar_changed)
        self.btn_ok = self.add_footer("OK", "Cancel")
        self._on_fs_changed()

    def _on_unit_changed(self, u: str) -> None:
        self.split_bar.set_unit(u)
        self.spin_keep.set_unit(u)
        self._sync_unit_texts(u)
        self._update_summary()

    def _on_fs_changed(self) -> None:
        fs = str(self.combo_fs.currentData() or "ext4")
        self.split_bar.set_new_fs(fs)
        min_new = MIN_CREATE_MB.get(fs, 20)
        self._can_split = (self._total_mb - self._min_keep) >= min_new
        self._max_keep = max(self._min_keep, self._total_mb - min_new)
        self._syncing = True
        self.spin_keep.set_mb_range(self._min_keep, self._max_keep)
        if not self._can_split:
            self.spin_keep.set_mb_value(self._min_keep)
        self._syncing = False
        self.btn_ok.setEnabled(self._can_split)
        self._sync_unit_texts(self.unit_toggle.unit)
        self._update_summary()

    def _sync_unit_texts(self, u: str) -> None:
        fs = str(self.combo_fs.currentData() or "ext4")
        min_new = MIN_CREATE_MB.get(fs, 20)
        if self._sub_lbl is not None:
            if not getattr(self, "_can_split", True):
                self._sub_lbl.setText(
                    f"Not enough free space to create {fs.upper()} "
                    f"(needs >= {format_mb_unit(min_new, u)})."
                )
            else:
                self._sub_lbl.setText(
                    f"Total: {format_mb_unit(self._total_mb, u)} · Drag the center handle to split."
                )
        self._lbl_keep.setText(f"Keep on /dev/{self._part_name} ({u}):")

    def _on_spin_changed(self, _v: int) -> None:
        if not self._syncing:
            self._update_summary()

    def _on_bar_changed(self, keep: int) -> None:
        self._syncing = True
        self.spin_keep.set_mb_value(keep)
        self._syncing = False
        self._update_summary()

    def _update_summary(self) -> None:
        u = self.unit_toggle.unit
        keep = self.spin_keep.mb_value()
        new_sz = max(0, self._total_mb - keep)
        self.card_keep.set_value(format_mb_unit(keep, u))
        self.card_new.set_value(format_mb_unit(new_sz, u))
        self.split_bar.set_metrics(
            self._total_mb, keep, self._min_keep, self._max_keep, self._used_mb
        )

    def values(self) -> tuple[int, str, str]:
        """Return (keep_size_mb, new_fs, new_label)."""
        return (
            self.spin_keep.mb_value(),
            str(self.combo_fs.currentData()),
            self.edit_label.text().strip(),
        )
