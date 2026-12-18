"""Dialogs for Merge Partitions (Unallocated or adjacent data) and Allocate Free Space."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QSlider, QSpinBox, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.scanner import MIB, MIN_RESIZE_MB, get_resize_bounds
from megaparted.ui.dialogs_base import MetricCard, ThemedDialog
from megaparted.ui.theme import PALETTE


class MergeDialog(ThemedDialog):
    """Merge a partition with adjacent Unallocated space or an adjacent data partition."""

    def __init__(
        self, disk: DiskInfo, target: PartitionInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__("Merge Partitions", width=480, parent=parent)
        self._target = target
        self.add_header(
            f"Merge into /dev/{target.name}",
            f"Target: {(target.fstype or 'RAW').upper()} ({target.size_human}). "
            "Select an adjacent unallocated region or adjacent partition to merge.",
        )

        self.body.addWidget(QLabel("Adjacent Region / Partition to Absorb"))
        self.combo_donor = QComboBox()
        layout = disk.layout
        idx = next(
            (
                i for i, s in enumerate(layout)
                if s.name == target.name and s.start_b == target.start_b
            ),
            -1,
        )
        neighbors: list[PartitionInfo] = []
        if idx > 0:
            neighbors.append(layout[idx - 1])
        if idx >= 0 and idx + 1 < len(layout):
            neighbors.append(layout[idx + 1])

        for nb in neighbors:
            if nb.is_unallocated:
                self.combo_donor.addItem(f"Unallocated Space ({nb.size_human})", nb)
            else:
                lbl = f" ({nb.label})" if nb.label else ""
                self.combo_donor.addItem(
                    f"/dev/{nb.name}{lbl} - {(nb.fstype or 'RAW').upper()} ({nb.size_human})", nb
                )
        self.body.addWidget(self.combo_donor)

        self.lbl_folder = QLabel("Destination Folder for Donor Files")
        self.edit_folder = QLineEdit("merged_data")
        self.body.addWidget(self.lbl_folder)
        self.body.addWidget(self.edit_folder)

        self.combo_donor.currentIndexChanged.connect(self._sync_folder_visibility)
        self._sync_folder_visibility()
        btn_ok = self.add_footer("OK", "Cancel")
        btn_ok.setEnabled(self.combo_donor.count() > 0)

    def _sync_folder_visibility(self) -> None:
        nb: PartitionInfo | None = self.combo_donor.currentData()
        is_part = nb is not None and not nb.is_unallocated
        self.lbl_folder.setVisible(is_part)
        self.edit_folder.setVisible(is_part)

    def values(self) -> tuple[PartitionInfo | None, str]:
        """Return (neighbor_segment, merge_folder_name)."""
        return self.combo_donor.currentData(), self.edit_folder.text().strip()


class AllocateDialog(ThemedDialog):
    """Allocate free space from another resizable partition on the same disk."""

    def __init__(
        self, disk: DiskInfo, target: PartitionInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__("Allocate Free Space", width=500, parent=parent)
        self._target_mb = target.size // MIB
        self._donor_sizes: dict[str, int] = {}
        self.add_header(
            f"Allocate Free Space to /dev/{target.name}",
            f"Target current size: {target.size_human}. Choose a donor partition to borrow space.",
        )

        self.body.addWidget(QLabel("Donor Partition (Free Space Source)"))
        self.combo_donor = QComboBox()
        self._donor_max: dict[str, int] = {}
        for seg in disk.layout:
            if seg.is_unallocated or seg.name == target.name:
                continue
            bounds = get_resize_bounds(seg, probe_used=not seg.is_virtual)
            if not bounds.supported:
                continue
            spare_mb = (
                max(0, bounds.curr_mb - bounds.min_mb)
                if bounds.can_shrink
                else (max(0, (seg.size // MIB) - MIN_RESIZE_MB) if seg.is_virtual else 0)
            )
            if spare_mb >= MIN_RESIZE_MB:
                self._donor_max[seg.name] = spare_mb
                self._donor_sizes[seg.name] = seg.size // MIB
                self.combo_donor.addItem(
                    f"/dev/{seg.name} ({seg.size_human}, up to {spare_mb:,} MB spare)", seg.name
                )
        self.body.addWidget(self.combo_donor)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_donor = MetricCard("Donor New Size", "-")
        self.card_target = MetricCard(f"/dev/{target.name} New Size", "-")
        cards.addWidget(self.card_donor, 1)
        cards.addWidget(self.card_target, 1)
        self.body.addLayout(cards)

        s_row = QHBoxLayout()
        s_row.addWidget(QLabel("Amount to Allocate (MB):"), 1)
        self.spin_mb = QSpinBox()
        self.spin_mb.setSuffix(" MB")
        self.spin_mb.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spin_mb.setMinimumWidth(144)
        s_row.addWidget(self.spin_mb)
        self.body.addLayout(s_row)

        self.slider_mb = QSlider(Qt.Orientation.Horizontal)
        self.body.addWidget(self.slider_mb)
        self.spin_mb.valueChanged.connect(self.slider_mb.setValue)
        self.slider_mb.valueChanged.connect(self.spin_mb.setValue)
        self.spin_mb.valueChanged.connect(self._update_cards)

        note = QLabel(
            "Intermediate partitions between donor and target shift via sfdisk --move-data."
        )
        note.setWordWrap(True)
        note.setStyleSheet(
            f"background-color: {PALETTE['warning_soft']}; color: {PALETTE['warning']}; "
            "border-radius: 8px; padding: 8px 10px; font-size: 12px;"
        )
        self.body.addWidget(note)

        self.combo_donor.currentIndexChanged.connect(self._sync_bounds)
        self._sync_bounds()
        btn_ok = self.add_footer("OK", "Cancel")
        btn_ok.setEnabled(self.combo_donor.count() > 0)

    def _sync_bounds(self) -> None:
        donor = str(self.combo_donor.currentData() or "")
        hi = self._donor_max.get(donor, MIN_RESIZE_MB)
        top = max(MIN_RESIZE_MB, hi)
        self.spin_mb.setRange(MIN_RESIZE_MB, top)
        self.slider_mb.setRange(MIN_RESIZE_MB, top)
        self.spin_mb.setValue(min(hi, max(MIN_RESIZE_MB, hi // 2)))
        self._update_cards()

    def _update_cards(self) -> None:
        donor = str(self.combo_donor.currentData() or "")
        amt = self.spin_mb.value()
        d_sz = self._donor_sizes.get(donor, 0)
        self.card_donor.set_value(f"{max(0, d_sz - amt):,} MB" if donor else "-")
        self.card_target.set_value(f"{self._target_mb + amt:,} MB")

    def values(self) -> tuple[str, int]:
        """Return (donor_partition_name, alloc_mb)."""
        return str(self.combo_donor.currentData() or ""), self.spin_mb.value()
