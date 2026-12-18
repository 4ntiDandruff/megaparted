"""AOMEI-style graphical Resize/Move, Create Partition, and Split Partition dialogs."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSlider,
    QSpinBox,
    QWidget,
)

from megaparted.core.models import PartitionInfo, ResizeBounds, format_bytes
from megaparted.core.ops_partition import MIN_CREATE_MB
from megaparted.core.scanner import MIB
from megaparted.ui.dialogs_base import MetricCard, ThemedDialog
from megaparted.ui.dialogs_ops import FORMAT_FS_CHOICES
from megaparted.ui.resize_slider import DraggableResizeBar


class ResizeMoveDialog(ThemedDialog):
    """AOMEI-style Resize/Move Partition dialog with interactive drag bar & MB spinboxes."""

    def __init__(
        self, part: PartitionInfo, bounds: ResizeBounds, parent: QWidget | None = None
    ) -> None:
        super().__init__("Resize/Move Partition", width=540, parent=parent)
        self._part = part
        self._bounds = bounds
        self._syncing = False

        self._zone_start_b = max(MIB, min(part.left_free_start_b, part.start_b))
        self._zone_end_b = max(part.right_free_end_b, part.end_b)
        zone_mb = (self._zone_end_b - self._zone_start_b + 1) // MIB
        self._total_zone_mb = max(bounds.curr_mb, zone_mb)
        self._init_before_mb = max(0, (part.start_b - self._zone_start_b) // MIB)
        self._used_mb = (bounds.used_bytes // MIB) if bounds.used_bytes is not None else 0

        self.add_header(
            f"Resize/Move /dev/{part.name}",
            f"FS: {(part.fstype or 'RAW').upper()} · Available Zone: {self._total_zone_mb} MB · "
            f"Min Safe Size: {bounds.min_mb} MB",
        )

        self._preview = DraggableResizeBar(part.fstype)
        self.body.addWidget(self._preview)

        hint = QLabel("Drag the blue handles to resize, or drag the partition bar to move.")
        hint.setObjectName("mutedLabel")
        self.body.addWidget(hint)

        self.spin_before = self._spin_row(
            "Unallocated Space Before (MB):", 0, max(0, self._total_zone_mb - bounds.min_mb),
            self._init_before_mb,
        )
        self.spin_size = self._spin_row(
            "Partition Size (MB):", bounds.min_mb, self._total_zone_mb, bounds.curr_mb
        )
        init_after = max(0, self._total_zone_mb - self._init_before_mb - bounds.curr_mb)
        self.spin_after = self._spin_row(
            "Unallocated Space After (MB):", 0, max(0, self._total_zone_mb - bounds.min_mb),
            init_after,
        )

        if bounds.reason:
            note = QLabel(bounds.reason)
            note.setObjectName("mutedLabel")
            note.setWordWrap(True)
            self.body.addWidget(note)

        self._preview.rangeChanged.connect(self._on_bar_dragged)
        self.spin_before.valueChanged.connect(self._on_before_changed)
        self.spin_size.valueChanged.connect(self._on_size_changed)
        self.spin_after.valueChanged.connect(self._on_after_changed)
        self._refresh_preview()
        self.add_footer("OK", "Cancel")

    def _spin_row(self, label: str, lo: int, hi: int, val: int) -> QSpinBox:
        row = QHBoxLayout()
        lbl = QLabel(label)
        sp = QSpinBox()
        sp.setRange(lo, max(lo, hi))
        sp.setValue(max(lo, min(val, max(lo, hi))))
        sp.setSuffix(" MB")
        sp.setAlignment(Qt.AlignmentFlag.AlignRight)
        sp.setMinimumWidth(144)
        row.addWidget(lbl, 1)
        row.addWidget(sp)
        self.body.addLayout(row)
        return sp

    def _refresh_preview(self) -> None:
        self._preview.set_metrics(
            self._total_zone_mb,
            self.spin_before.value(),
            self.spin_size.value(),
            self._bounds.min_mb,
            self._used_mb,
        )

    def _on_bar_dragged(self, before: int, size: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.spin_before.setValue(before)
        self.spin_size.setValue(size)
        self.spin_after.setValue(max(0, self._total_zone_mb - before - size))
        self._syncing = False

    def _on_before_changed(self, before: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        max_sz = max(self._bounds.min_mb, self._total_zone_mb - before)
        sz = min(self.spin_size.value(), max_sz)
        self.spin_size.setValue(sz)
        self.spin_after.setValue(max(0, self._total_zone_mb - before - sz))
        self._syncing = False
        self._refresh_preview()

    def _on_size_changed(self, sz: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        before = self.spin_before.value()
        if before + sz > self._total_zone_mb:
            before = max(0, self._total_zone_mb - sz)
            self.spin_before.setValue(before)
        self.spin_after.setValue(max(0, self._total_zone_mb - before - sz))
        self._syncing = False
        self._refresh_preview()

    def _on_after_changed(self, after: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        sz = self.spin_size.value()
        before = self._total_zone_mb - sz - after
        if before < 0:
            before = 0
            sz = max(self._bounds.min_mb, self._total_zone_mb - after)
            self.spin_size.setValue(sz)
        self.spin_before.setValue(before)
        self._syncing = False
        self._refresh_preview()

    def values(self) -> tuple[int, int]:
        """Return (new_start_b, new_size_mb)."""
        new_start_b = self._zone_start_b + (self.spin_before.value() * MIB)
        return new_start_b, self.spin_size.value()


class CreateDialog(ThemedDialog):
    """Create a new partition inside an Unallocated region."""

    def __init__(self, gap: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Create Partition", width=480, parent=parent)
        safe_start = max(MIB, gap.start_b)
        usable_bytes = max(0, gap.end_b - safe_start + 1)
        self._max_mb = usable_bytes // MIB
        self.add_header(
            f"Create Partition on /dev/{gap.disk}",
            f"Available free space: {format_bytes(usable_bytes)} ({self._max_mb} MB)",
        )

        self.body.addWidget(QLabel("File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        sz_row = QHBoxLayout()
        sz_row.addWidget(QLabel("Partition Size (MB):"), 1)
        self.spin_mb = QSpinBox()
        self.spin_mb.setSuffix(" MB")
        self.spin_mb.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spin_mb.setMinimumWidth(144)
        sz_row.addWidget(self.spin_mb)
        self.body.addLayout(sz_row)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.body.addWidget(self.slider)

        self.body.addWidget(QLabel("Volume Label (optional)"))
        self.edit_label = QLineEdit()
        self.edit_label.setPlaceholderText("e.g. DATA, GAMES, LINUX")
        self.body.addWidget(self.edit_label)

        self.combo_fs.currentIndexChanged.connect(self._sync_min)
        self.spin_mb.valueChanged.connect(self.slider.setValue)
        self.slider.valueChanged.connect(self.spin_mb.setValue)
        self.btn_ok = self.add_footer("OK", "Cancel")
        self._sync_min()
        self.spin_mb.setValue(self._max_mb)

    def _sync_min(self) -> None:
        fs = str(self.combo_fs.currentData() or "ext4")
        min_req = MIN_CREATE_MB.get(fs, 20)
        enough = self._max_mb >= min_req
        lo, hi = (min_req, self._max_mb) if enough else (0, 0)
        self.spin_mb.setRange(lo, hi)
        self.slider.setRange(lo, hi)
        self.btn_ok.setEnabled(enough)

    def values(self) -> tuple[int, str, str]:
        """Return (size_mb, fs_type, label)."""
        return (
            self.spin_mb.value(), str(self.combo_fs.currentData()), self.edit_label.text().strip()
        )


class SplitDialog(ThemedDialog):
    """Split an existing partition into two adjacent partitions."""

    def __init__(
        self, part: PartitionInfo, bounds: ResizeBounds, parent: QWidget | None = None
    ) -> None:
        super().__init__("Split Partition", width=480, parent=parent)
        self._total_mb = bounds.curr_mb
        min_keep = bounds.min_mb
        max_keep = max(min_keep, self._total_mb - 20)
        self.add_header(
            f"Split /dev/{part.name}",
            f"Original size: {self._total_mb} MB. Choose how much space stays on /dev/{part.name}.",
        )

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_keep = MetricCard(f"Keep on /dev/{part.name}", "-")
        self.card_new = MetricCard("New Partition", "-")
        cards.addWidget(self.card_keep, 1)
        cards.addWidget(self.card_new, 1)
        self.body.addLayout(cards)

        k_row = QHBoxLayout()
        k_row.addWidget(QLabel(f"Keep on /dev/{part.name} (MB):"), 1)
        self.spin_keep = QSpinBox()
        self.spin_keep.setRange(min_keep, max_keep)
        self.spin_keep.setValue((min_keep + max_keep) // 2)
        self.spin_keep.setSuffix(" MB")
        self.spin_keep.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spin_keep.setMinimumWidth(144)
        k_row.addWidget(self.spin_keep)
        self.body.addLayout(k_row)

        self.slider_keep = QSlider(Qt.Orientation.Horizontal)
        self.slider_keep.setRange(min_keep, max_keep)
        self.slider_keep.setValue(self.spin_keep.value())
        self.body.addWidget(self.slider_keep)

        self.body.addWidget(QLabel("New Partition File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        self.body.addWidget(QLabel("New Partition Label (optional)"))
        self.edit_label = QLineEdit()
        self.edit_label.setPlaceholderText("e.g. DATA2")
        self.body.addWidget(self.edit_label)

        self.spin_keep.valueChanged.connect(self.slider_keep.setValue)
        self.slider_keep.valueChanged.connect(self.spin_keep.setValue)
        self.spin_keep.valueChanged.connect(self._update_summary)
        self._update_summary()
        self.add_footer("OK", "Cancel")

    def _update_summary(self) -> None:
        keep = self.spin_keep.value()
        new_sz = max(0, self._total_mb - keep)
        self.card_keep.set_value(f"{keep:,} MB")
        self.card_new.set_value(f"{new_sz:,} MB")

    def values(self) -> tuple[int, str, str]:
        """Return (keep_size_mb, new_fs, new_label)."""
        return (
            self.spin_keep.value(),
            str(self.combo_fs.currentData()),
            self.edit_label.text().strip(),
        )
