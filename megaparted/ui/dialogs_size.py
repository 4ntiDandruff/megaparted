"""AOMEI-style graphical Resize/Move, Create Partition, and Split Partition dialogs."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QWidget

from megaparted.core.models import PartitionInfo, ResizeBounds, format_bytes
from megaparted.core.ops_partition import MIN_CREATE_MB
from megaparted.core.scanner import MIB
from megaparted.ui.dialogs_base import MetricCard, ThemedDialog
from megaparted.ui.dialogs_ops import FORMAT_FS_CHOICES
from megaparted.ui.resize_slider import DraggableResizeBar
from megaparted.ui.split_slider import DraggableSplitBar


def _spin_row(parent_lay, label: str, lo: int = 0, hi: int = 0, val: int = 0) -> QSpinBox:
    row = QHBoxLayout()
    sp = QSpinBox()
    sp.setRange(lo, max(lo, hi))
    sp.setValue(max(lo, min(val, max(lo, hi))))
    sp.setSuffix(" MB")
    sp.setAlignment(Qt.AlignmentFlag.AlignRight)
    sp.setMinimumWidth(144)
    row.addWidget(QLabel(label), 1)
    row.addWidget(sp)
    parent_lay.addLayout(row)
    return sp


class ResizeMoveDialog(ThemedDialog):
    """AOMEI-style Resize/Move Partition dialog with interactive drag bar & MB spinboxes."""

    def __init__(
        self, part: PartitionInfo, bounds: ResizeBounds, parent: QWidget | None = None
    ) -> None:
        super().__init__("Resize/Move Partition", width=560, parent=parent)
        self._part, self._bounds, self._syncing = part, bounds, False
        self._zone_start_b = max(MIB, min(part.left_free_start_b, part.start_b))
        self._zone_end_b = max(part.right_free_end_b, part.end_b)
        zone_mb = (self._zone_end_b - self._zone_start_b + 1) // MIB
        self._total_zone_mb = max(bounds.curr_mb, zone_mb)
        self._init_before_mb = max(0, (part.start_b - self._zone_start_b) // MIB)
        self._used_mb = (bounds.used_bytes // MIB) if bounds.used_bytes is not None else 0

        self.add_header(
            f"Resize/Move /dev/{part.name}",
            f"FS: {(part.fstype or 'RAW').upper()} · Total Zone: {self._total_zone_mb:,} MB · "
            f"Min Safe: {bounds.min_mb:,} MB",
        )
        self._preview = DraggableResizeBar(part.fstype, allow_move=True)
        self.body.addWidget(self._preview)

        hint = QLabel("Drag handles to resize or drag the bar to move. Blue fill = Used data.")
        hint.setObjectName("mutedLabel")
        self.body.addWidget(hint)

        max_gap = max(0, self._total_zone_mb - bounds.min_mb)
        init_after = max(0, self._total_zone_mb - self._init_before_mb - bounds.curr_mb)
        self.spin_before = _spin_row(
            self.body, "Unallocated Space Before (MB):", 0, max_gap, self._init_before_mb
        )
        self.spin_size = _spin_row(
            self.body, "Partition Size (MB):", bounds.min_mb, self._total_zone_mb, bounds.curr_mb
        )
        self.spin_after = _spin_row(
            self.body, "Unallocated Space After (MB):", 0, max_gap, init_after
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
        sz = min(self.spin_size.value(), max(self._bounds.min_mb, self._total_zone_mb - before))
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
        return self._zone_start_b + (self.spin_before.value() * MIB), self.spin_size.value()


class CreateDialog(ThemedDialog):
    """Create a new partition inside an Unallocated region with draggable visual preview."""

    def __init__(self, gap: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Create Partition", width=520, parent=parent)
        safe_start = max(MIB, gap.start_b)
        usable_bytes = max(0, gap.end_b - safe_start + 1)
        self._max_mb, self._syncing = usable_bytes // MIB, False
        self.add_header(
            f"Create Partition on /dev/{gap.disk}",
            f"Available unallocated space: {format_bytes(usable_bytes)} ({self._max_mb:,} MB)",
        )
        self.preview = DraggableResizeBar("ext4", allow_move=False)
        self.body.addWidget(self.preview)

        self.body.addWidget(QLabel("File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        self.spin_mb = _spin_row(self.body, "Partition Size (MB):")

        self.body.addWidget(QLabel("Volume Label (optional)"))
        self.edit_label = QLineEdit()
        self.edit_label.setPlaceholderText("e.g. DATA, GAMES, LINUX")
        self.body.addWidget(self.edit_label)

        self.combo_fs.currentIndexChanged.connect(self._sync_min)
        self.spin_mb.valueChanged.connect(self._on_spin_changed)
        self.preview.rangeChanged.connect(self._on_bar_changed)
        self.btn_ok = self.add_footer("OK", "Cancel")
        self._sync_min()
        self.spin_mb.setValue(self._max_mb)

    def _sync_min(self) -> None:
        fs = str(self.combo_fs.currentData() or "ext4")
        self.preview.set_fstype(fs)
        min_req = MIN_CREATE_MB.get(fs, 20)
        enough = self._max_mb >= min_req
        self.spin_mb.setRange(min_req if enough else 0, self._max_mb if enough else 0)
        self.btn_ok.setEnabled(enough)
        self._refresh_bar()

    def _refresh_bar(self) -> None:
        min_req = MIN_CREATE_MB.get(str(self.combo_fs.currentData() or "ext4"), 20)
        self.preview.set_metrics(max(1, self._max_mb), 0, self.spin_mb.value(), min_req, 0)

    def _on_spin_changed(self, _val: int) -> None:
        if not self._syncing:
            self._refresh_bar()

    def _on_bar_changed(self, _before: int, size: int) -> None:
        self._syncing = True
        self.spin_mb.setValue(size)
        self._syncing = False

    def values(self) -> tuple[int, str, str]:
        """Return (size_mb, fs_type, label)."""
        return (
            self.spin_mb.value(), str(self.combo_fs.currentData()), self.edit_label.text().strip()
        )


class SplitDialog(ThemedDialog):
    """Split an existing partition into two adjacent partitions via draggable divider bar."""

    def __init__(
        self, part: PartitionInfo, bounds: ResizeBounds, parent: QWidget | None = None
    ) -> None:
        super().__init__("Split Partition", width=540, parent=parent)
        self._total_mb, self._min_keep = bounds.curr_mb, bounds.min_mb
        self._max_keep = max(self._min_keep, self._total_mb - 20)
        self._used_mb = (bounds.used_bytes // MIB) if bounds.used_bytes is not None else 0
        self._syncing = False
        self.add_header(
            f"Split /dev/{part.name}",
            f"Total: {self._total_mb:,} MB · Drag the center handle to split into two partitions.",
        )
        self.split_bar = DraggableSplitBar(part.fstype, "ext4")
        self.body.addWidget(self.split_bar)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_keep = MetricCard(f"Keep on /dev/{part.name}", "-")
        self.card_new = MetricCard("New Partition", "-")
        cards.addWidget(self.card_keep, 1)
        cards.addWidget(self.card_new, 1)
        self.body.addLayout(cards)

        self.spin_keep = _spin_row(
            self.body, f"Keep on /dev/{part.name} (MB):",
            self._min_keep, self._max_keep, (self._min_keep + self._max_keep) // 2,
        )

        self.body.addWidget(QLabel("New Partition File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        self.body.addWidget(QLabel("New Partition Label (optional)"))
        self.edit_label = QLineEdit()
        self.edit_label.setPlaceholderText("e.g. DATA2")
        self.body.addWidget(self.edit_label)

        self.combo_fs.currentIndexChanged.connect(
            lambda: self.split_bar.set_new_fs(str(self.combo_fs.currentData() or "ext4"))
        )
        self.spin_keep.valueChanged.connect(self._on_spin_changed)
        self.split_bar.splitChanged.connect(self._on_bar_changed)
        self._update_summary()
        self.add_footer("OK", "Cancel")

    def _on_spin_changed(self, _v: int) -> None:
        if not self._syncing:
            self._update_summary()

    def _on_bar_changed(self, keep: int) -> None:
        self._syncing = True
        self.spin_keep.setValue(keep)
        self._syncing = False
        self._update_summary()

    def _update_summary(self) -> None:
        keep = self.spin_keep.value()
        new_sz = max(0, self._total_mb - keep)
        self.card_keep.set_value(f"{keep:,} MB")
        self.card_new.set_value(f"{new_sz:,} MB")
        self.split_bar.set_metrics(
            self._total_mb, keep, self._min_keep, self._max_keep, self._used_mb
        )

    def values(self) -> tuple[int, str, str]:
        """Return (keep_size_mb, new_fs, new_label)."""
        return (
            self.spin_keep.value(),
            str(self.combo_fs.currentData()),
            self.edit_label.text().strip(),
        )
