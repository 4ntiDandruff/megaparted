"""AOMEI-style graphical Resize/Move, Create Partition, and Split Partition dialogs."""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QPainter, QPaintEvent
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
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.dialogs_ops import FORMAT_FS_CHOICES
from megaparted.ui.theme import PALETTE, fs_stripe_color


class _RangePreviewBar(QWidget):
    """Visual AOMEI-style proportional preview showing Before Gap, Partition, and After Gap."""

    def __init__(self, fstype: str | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fstype, self._total, self._before, self._size, self._used = fstype, 100, 0, 100, 0
        self.setMinimumHeight(42)

    def set_metrics(self, total: int, before: int, size: int, used: int = 0) -> None:
        self._total, self._before = max(1, total), max(0, before)
        self._size, self._used = max(1, size), max(0, used)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PALETTE["bg_canvas"]))
        p.drawRoundedRect(QRect(0, 0, w, h), 8, 8)

        x = int((self._before / self._total) * w)
        pw = max(12, int((self._size / self._total) * w))
        if x + pw > w:
            pw = max(12, w - x)

        stripe = fs_stripe_color(self._fstype, False, False)
        p.setBrush(QColor(PALETTE["bg_selected"]))
        p.drawRoundedRect(QRect(x, 2, pw, h - 4), 6, 6)
        p.setBrush(QColor(stripe))
        p.drawRoundedRect(QRect(x, 2, pw, 6), 3, 3)

        if self._used > 0:
            uw = min(pw - 4, max(4, int((self._used / self._total) * w)))
            p.setBrush(QColor(stripe))
            p.drawRoundedRect(QRect(x + 2, h - 9, uw, 5), 2, 2)
        p.end()


class ResizeMoveDialog(ThemedDialog):
    """AOMEI-style Resize/Move Partition dialog with before/size/after MB controls & preview."""

    def __init__(
        self, part: PartitionInfo, bounds: ResizeBounds, parent: QWidget | None = None
    ) -> None:
        super().__init__("Resize/Move Partition", width=520, parent=parent)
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

        self._preview = _RangePreviewBar(part.fstype)
        self.body.addWidget(self._preview)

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

        self.slider_size = QSlider(Qt.Orientation.Horizontal)
        self.slider_size.setRange(bounds.min_mb, self._total_zone_mb)
        self.slider_size.setValue(bounds.curr_mb)
        self.body.addWidget(self.slider_size)

        if bounds.reason:
            note = QLabel(bounds.reason)
            note.setObjectName("mutedLabel")
            note.setWordWrap(True)
            self.body.addWidget(note)

        self.spin_before.valueChanged.connect(self._on_before_changed)
        self.spin_size.valueChanged.connect(self._on_size_changed)
        self.spin_after.valueChanged.connect(self._on_after_changed)
        self.slider_size.valueChanged.connect(self.spin_size.setValue)
        self._refresh_preview()
        self.add_footer("OK", "Cancel")

    def _spin_row(self, label: str, lo: int, hi: int, val: int) -> QSpinBox:
        row = QHBoxLayout()
        lbl = QLabel(label)
        sp = QSpinBox()
        sp.setRange(lo, max(lo, hi))
        sp.setValue(max(lo, min(val, max(lo, hi))))
        sp.setSuffix(" MB")
        row.addWidget(lbl, 1)
        row.addWidget(sp)
        self.body.addLayout(row)
        return sp

    def _refresh_preview(self) -> None:
        self._preview.set_metrics(
            self._total_zone_mb, self.spin_before.value(), self.spin_size.value(), self._used_mb
        )

    def _on_before_changed(self, before: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        max_sz = max(self._bounds.min_mb, self._total_zone_mb - before)
        sz = min(self.spin_size.value(), max_sz)
        self.spin_size.setValue(sz)
        self.slider_size.setValue(sz)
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
        self.slider_size.setValue(sz)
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
            self.slider_size.setValue(sz)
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

        self.body.addWidget(QLabel("Partition Size (MB)"))
        self.spin_mb = QSpinBox()
        self.spin_mb.setSuffix(" MB")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.body.addWidget(self.spin_mb)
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

        self.lbl_summary = QLabel()
        self.lbl_summary.setStyleSheet(
            f"background-color: {PALETTE['bg_subtle']}; border-radius: 8px; "
            "padding: 10px; font-weight: 600;"
        )
        self.body.addWidget(self.lbl_summary)

        self.spin_keep = QSpinBox()
        self.spin_keep.setRange(min_keep, max_keep)
        self.spin_keep.setValue((min_keep + max_keep) // 2)
        self.spin_keep.setSuffix(" MB")
        self.body.addWidget(QLabel(f"Keep on /dev/{part.name} (MB)"))
        self.body.addWidget(self.spin_keep)

        self.body.addWidget(QLabel("New Partition File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        self.body.addWidget(QLabel("New Partition Label (optional)"))
        self.edit_label = QLineEdit()
        self.edit_label.setPlaceholderText("e.g. DATA2")
        self.body.addWidget(self.edit_label)

        self.spin_keep.valueChanged.connect(self._update_summary)
        self._update_summary()
        self.add_footer("OK", "Cancel")

    def _update_summary(self) -> None:
        keep = self.spin_keep.value()
        new_sz = max(0, self._total_mb - keep)
        self.lbl_summary.setText(f"Original: {keep} MB   |   New Partition: {new_sz} MB")

    def values(self) -> tuple[int, str, str]:
        """Return (keep_size_mb, new_fs, new_label)."""
        return (
            self.spin_keep.value(),
            str(self.combo_fs.currentData()),
            self.edit_label.text().strip(),
        )
