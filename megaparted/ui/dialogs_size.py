"""AOMEI-style Resize/Move and Create dialogs with unified GB/MB toggle (re-exports SplitDialog)."""

from __future__ import annotations

from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from megaparted.core.models import PartitionInfo, ResizeBounds
from megaparted.core.ops_partition import MIN_CREATE_MB
from megaparted.core.scanner import MIB
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.dialogs_ops import FORMAT_FS_CHOICES
from megaparted.ui.resize_slider import DraggableResizeBar
from megaparted.ui.split_slider import SplitDialog
from megaparted.ui.unit_controls import (
    SmartSizeSpinBox,
    UnitToggle,
    default_unit_for_mb,
    format_mb_unit,
)

__all__ = ["CreateDialog", "ResizeMoveDialog", "SplitDialog"]


def _size_row(
    parent_lay: QVBoxLayout, label: str, unit: str, lo: int = 0, hi: int = 0, val: int = 0
) -> tuple[QLabel, SmartSizeSpinBox]:
    row = QHBoxLayout()
    lbl = QLabel(label)
    sp = SmartSizeSpinBox(unit)
    sp.set_mb_range(lo, hi)
    sp.set_mb_value(val)
    row.addWidget(lbl, 1)
    row.addWidget(sp)
    parent_lay.addLayout(row)
    return lbl, sp


class ResizeMoveDialog(ThemedDialog):
    """AOMEI-style Resize/Move dialog with unified GB/MB toggle, ruler bar, and smart spinboxes."""

    def __init__(
        self, part: PartitionInfo, bounds: ResizeBounds, parent: QWidget | None = None
    ) -> None:
        super().__init__("Resize/Move Partition", width=570, parent=parent)
        self._part, self._bounds, self._syncing = part, bounds, False
        self._zone_start_b = max(MIB, min(part.left_free_start_b, part.start_b))
        self._zone_end_b = max(part.right_free_end_b, part.end_b)
        zone_mb = (self._zone_end_b - self._zone_start_b + 1) // MIB
        self._total_zone_mb = max(bounds.curr_mb, zone_mb)
        self._init_before_mb = max(0, (part.start_b - self._zone_start_b) // MIB)
        self._used_mb = (bounds.used_bytes // MIB) if bounds.used_bytes is not None else 0

        u = default_unit_for_mb(self._total_zone_mb)
        self.unit_toggle = UnitToggle(u)
        self._sub_lbl = self.add_header(f"Resize/Move /dev/{part.name}", " ", self.unit_toggle)

        self._preview = DraggableResizeBar(part.fstype, allow_move=True, unit=u)
        self.body.addWidget(self._preview)

        self.lbl_info = QLabel("")
        self.lbl_info.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_info)

        max_gap = max(0, self._total_zone_mb - bounds.min_mb)
        init_after = max(0, self._total_zone_mb - self._init_before_mb - bounds.curr_mb)
        self._lbl_before, self.spin_before = _size_row(
            self.body, "", u, 0, max_gap, self._init_before_mb
        )
        self._lbl_size, self.spin_size = _size_row(
            self.body, "", u, bounds.min_mb, self._total_zone_mb, bounds.curr_mb
        )
        self._lbl_after, self.spin_after = _size_row(self.body, "", u, 0, max_gap, init_after)

        if bounds.reason:
            note = QLabel(bounds.reason)
            note.setObjectName("mutedLabel")
            note.setWordWrap(True)
            self.body.addWidget(note)

        self.unit_toggle.unitChanged.connect(self._on_unit_changed)
        self._preview.rangeChanged.connect(self._on_bar_dragged)
        self.spin_before.mbChanged.connect(self._on_before_changed)
        self.spin_size.mbChanged.connect(self._on_size_changed)
        self.spin_after.mbChanged.connect(self._on_after_changed)
        self._sync_unit_texts(u)
        self._refresh_preview()
        self.add_footer("OK", "Cancel")

    def _on_unit_changed(self, u: str) -> None:
        self._preview.set_unit(u)
        for sp in (self.spin_before, self.spin_size, self.spin_after):
            sp.set_unit(u)
        self._sync_unit_texts(u)

    def _sync_unit_texts(self, u: str) -> None:
        fs = (self._part.fstype or "RAW").upper()
        if self._sub_lbl is not None:
            self._sub_lbl.setText(
                f"FS: {fs} · Available Zone: {format_mb_unit(self._total_zone_mb, u)} · "
                "Drag handles to resize or drag the bar to move."
            )
        self._lbl_before.setText(f"Unallocated Space Before ({u}):")
        self._lbl_size.setText(f"Partition Size ({u}):")
        self._lbl_after.setText(f"Unallocated Space After ({u}):")
        self._update_info_line()

    def _update_info_line(self) -> None:
        u = self.unit_toggle.unit
        sz = self.spin_size.mb_value()
        free_mb = max(0, sz - self._used_mb)
        self.lbl_info.setText(
            f"Used: {format_mb_unit(self._used_mb, u)} · "
            f"Free: {format_mb_unit(free_mb, u)} · "
            f"Min Safe: {format_mb_unit(self._bounds.min_mb, u)}"
        )

    def _refresh_preview(self) -> None:
        self._preview.set_metrics(
            self._total_zone_mb,
            self.spin_before.mb_value(),
            self.spin_size.mb_value(),
            self._bounds.min_mb,
            self._used_mb,
        )
        self._update_info_line()

    def _on_bar_dragged(self, before: int, size: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.spin_before.set_mb_value(before)
        self.spin_size.set_mb_value(size)
        self.spin_after.set_mb_value(max(0, self._total_zone_mb - before - size))
        self._syncing = False
        self._update_info_line()

    def _on_before_changed(self, before: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        sz = min(self.spin_size.mb_value(), max(self._bounds.min_mb, self._total_zone_mb - before))
        self.spin_size.set_mb_value(sz)
        self.spin_after.set_mb_value(max(0, self._total_zone_mb - before - sz))
        self._syncing = False
        self._refresh_preview()

    def _on_size_changed(self, sz: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        before = self.spin_before.mb_value()
        if before + sz > self._total_zone_mb:
            before = max(0, self._total_zone_mb - sz)
            self.spin_before.set_mb_value(before)
        self.spin_after.set_mb_value(max(0, self._total_zone_mb - before - sz))
        self._syncing = False
        self._refresh_preview()

    def _on_after_changed(self, after: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        sz = self.spin_size.mb_value()
        before = self._total_zone_mb - sz - after
        if before < 0:
            before = 0
            sz = max(self._bounds.min_mb, self._total_zone_mb - after)
            self.spin_size.set_mb_value(sz)
        self.spin_before.set_mb_value(before)
        self._syncing = False
        self._refresh_preview()

    def values(self) -> tuple[int, int]:
        """Return (new_start_b, new_size_mb)."""
        return self._zone_start_b + (self.spin_before.mb_value() * MIB), self.spin_size.mb_value()


class CreateDialog(ThemedDialog):
    """Create a new partition inside an Unallocated region with unified GB/MB toggle."""

    def __init__(self, gap: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Create Partition", width=530, parent=parent)
        safe_start = max(MIB, gap.start_b)
        usable_bytes = max(0, gap.end_b - safe_start + 1)
        self._max_mb, self._syncing = usable_bytes // MIB, False

        u = default_unit_for_mb(self._max_mb)
        self.unit_toggle = UnitToggle(u)
        self._sub_lbl = self.add_header(
            f"Create Partition on /dev/{gap.disk}", " ", self.unit_toggle
        )
        self.preview = DraggableResizeBar("ext4", allow_move=False, unit=u)
        self.body.addWidget(self.preview)

        self.body.addWidget(QLabel("File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        self._lbl_size, self.spin_mb = _size_row(self.body, "", u)

        self.body.addWidget(QLabel("Volume Label (optional)"))
        self.edit_label = QLineEdit()
        self.edit_label.setPlaceholderText("e.g. DATA, GAMES, LINUX")
        self.body.addWidget(self.edit_label)

        self.unit_toggle.unitChanged.connect(self._on_unit_changed)
        self.combo_fs.currentIndexChanged.connect(self._sync_min)
        self.spin_mb.mbChanged.connect(self._on_spin_changed)
        self.preview.rangeChanged.connect(self._on_bar_changed)
        self.btn_ok = self.add_footer("OK", "Cancel")
        self._sync_unit_texts(u)
        self._sync_min()
        self.spin_mb.set_mb_value(self._max_mb)
        self._refresh_bar()

    def _on_unit_changed(self, u: str) -> None:
        self.preview.set_unit(u)
        self.spin_mb.set_unit(u)
        self._sync_unit_texts(u)

    def _sync_unit_texts(self, u: str) -> None:
        if self._sub_lbl is not None:
            self._sub_lbl.setText(f"Available unallocated space: {format_mb_unit(self._max_mb, u)}")
        self._lbl_size.setText(f"Partition Size ({u}):")

    def _sync_min(self) -> None:
        fs = str(self.combo_fs.currentData() or "ext4")
        self.preview.set_fstype(fs)
        min_req = MIN_CREATE_MB.get(fs, 20)
        enough = self._max_mb >= min_req
        self.spin_mb.set_mb_range(min_req if enough else 0, self._max_mb if enough else 0)
        self.btn_ok.setEnabled(enough)
        self._refresh_bar()

    def _refresh_bar(self) -> None:
        min_req = MIN_CREATE_MB.get(str(self.combo_fs.currentData() or "ext4"), 20)
        self.preview.set_metrics(max(1, self._max_mb), 0, self.spin_mb.mb_value(), min_req, 0)

    def _on_spin_changed(self, _val: int) -> None:
        if not self._syncing:
            self._refresh_bar()

    def _on_bar_changed(self, _before: int, size: int) -> None:
        self._syncing = True
        self.spin_mb.set_mb_value(size)
        self._syncing = False

    def values(self) -> tuple[int, str, str]:
        """Return (size_mb, fs_type, label)."""
        return (
            self.spin_mb.mb_value(),
            str(self.combo_fs.currentData()),
            self.edit_label.text().strip(),
        )
