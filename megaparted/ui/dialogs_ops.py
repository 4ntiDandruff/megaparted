"""Operation dialogs: Wipe & Init, Format, Change Label, Change Flags, and Convert MBR<->GPT."""

from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QLabel, QLineEdit, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.ops_table import ALLOWED_FLAGS
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.theme import PALETTE

FORMAT_FS_CHOICES = [
    ("EXT4 (Linux Standard)", "ext4"),
    ("NTFS (Windows)", "ntfs"),
    ("FAT32 (Universal / UEFI)", "fat32"),
    ("exFAT (Large USB / Flash)", "exfat"),
    ("BTRFS (Copy-on-Write Linux)", "btrfs"),
    ("Linux Swap", "linux-swap"),
]


class WipeInitDialog(ThemedDialog):
    """Dialog to wipe all partitions and initialize GPT, MBR, or Raw uninitialized disk."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__("Wipe & Initialize Disk", width=460, parent=parent)
        self.add_header(
            f"Wipe & Initialize /dev/{disk.name}",
            f"{disk.model or 'Storage'} ({disk.size_human}). "
            "All existing partitions and data on this disk will be erased upon Apply.",
        )

        self.body.addWidget(QLabel("Target Partition Table"))
        self.combo_pt = QComboBox()
        self.combo_pt.addItem("GPT (Modern UEFI, >2 TB, up to 128 partitions)", "gpt")
        self.combo_pt.addItem("MBR / DOS (Legacy BIOS, max 2 TB, 4 primary)", "msdos")
        self.combo_pt.addItem("Raw Wipe Only (Clear table, leave uninitialized)", "none")
        self.body.addWidget(self.combo_pt)

        self.chk_zero = QCheckBox("Zero-fill first 10 MiB (clears residual bootloaders)")
        self.body.addWidget(self.chk_zero)
        self.add_footer("Stage Wipe", "Cancel", danger=True)

    def values(self) -> tuple[str, bool]:
        """Return (pttype, zero_fill)."""
        return str(self.combo_pt.currentData()), self.chk_zero.isChecked()


class FormatDialog(ThemedDialog):
    """Dialog to stage formatting a partition to EXT4/NTFS/FAT32/exFAT/BTRFS/swap."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Format Partition", width=460, parent=parent)
        self.add_header(
            f"Format /dev/{part.name}",
            f"Current: {(part.fstype or 'RAW').upper()} ({part.size_human}). "
            "All files on this partition will be erased when Apply is executed.",
        )

        self.body.addWidget(QLabel("File System"))
        self.combo_fs = QComboBox()
        for text, code in FORMAT_FS_CHOICES:
            self.combo_fs.addItem(text, code)
        self.body.addWidget(self.combo_fs)

        self.body.addWidget(QLabel("Volume Label (optional)"))
        self.edit_label = QLineEdit(part.label or "")
        self.edit_label.setPlaceholderText("e.g. DATA, BACKUP, EFI")
        self.body.addWidget(self.edit_label)

        self.body.addWidget(QLabel("Cluster Size"))
        self.combo_cluster = QComboBox()
        self.combo_cluster.addItems(["Default", "4 KB", "8 KB", "16 KB", "32 KB", "64 KB"])
        self.body.addWidget(self.combo_cluster)

        self.chk_wipe = QCheckBox("Wipe partition data before formatting")
        self.body.addWidget(self.chk_wipe)

        self.add_footer("OK", "Cancel")

    def values(self) -> tuple[str, str]:
        """Return (fs_type, label)."""
        return str(self.combo_fs.currentData()), self.edit_label.text().strip()

    def extra_options(self) -> tuple[str, bool]:
        """Return (cluster_size, wipe_before_format)."""
        return self.combo_cluster.currentText(), self.chk_wipe.isChecked()


class LabelDialog(ThemedDialog):
    """Dialog to stage changing or clearing a partition volume label."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Change Label", width=440, parent=parent)
        fs = (part.fstype or "").upper()
        self.add_header(
            f"Change Label for /dev/{part.name}",
            f"Filesystem: {fs}. Leave empty to clear the label.",
        )
        self.body.addWidget(QLabel("New Volume Label"))
        self.edit_label = QLineEdit(part.label or "")
        self.edit_label.setPlaceholderText("Enter new label (alphanumeric, _, -)")
        self.body.addWidget(self.edit_label)
        self.add_footer("OK", "Cancel")

    def new_label(self) -> str:
        """Return trimmed volume label input."""
        return self.edit_label.text().strip()


class FlagsDialog(ThemedDialog):
    """Dialog to manage allowlisted parted flags (boot, esp, hidden, msftdata, lba, swap)."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Change Partition Flags", width=440, parent=parent)
        self.add_header(
            f"Partition Flags for /dev/{part.name}",
            "Toggle standard GPT/MBR partition flags applied via parted.",
        )
        grid = QGridLayout()
        grid.setSpacing(10)
        self._checks: dict[str, QCheckBox] = {}
        active = set(part.flags)
        for idx, flag in enumerate(sorted(ALLOWED_FLAGS)):
            chk = QCheckBox(flag)
            chk.setChecked(flag in active)
            self._checks[flag] = chk
            grid.addWidget(chk, idx // 2, idx % 2)
        self.body.addLayout(grid)
        self.add_footer("OK", "Cancel")

    def selected_flags(self) -> list[str]:
        """Return sorted list of enabled flags."""
        return [f for f, chk in sorted(self._checks.items()) if chk.isChecked()]


class ConvertPtDialog(ThemedDialog):
    """Dialog to stage non-destructive MBR <-> GPT partition table conversion via sgdisk."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        cur_pt = (disk.pttype or "").lower()
        self._target = "msdos" if cur_pt == "gpt" else "gpt"
        tgt_label = "MBR" if self._target == "msdos" else "GPT"
        super().__init__(f"Convert to {tgt_label}", width=480, parent=parent)
        self.add_header(
            f"Convert /dev/{disk.name} to {tgt_label}",
            f"Non-destructive conversion via sgdisk preserves partition data. "
            f"Current table: {'GPT' if cur_pt == 'gpt' else 'MBR'} ({disk.size_human}).",
        )
        note = QLabel(
            "MBR supports up to 4 primary partitions and disks up to 2 TiB."
            if self._target == "msdos"
            else "GPT supports >2 TiB disks and up to 128 primary partitions (UEFI compatible)."
        )
        note.setWordWrap(True)
        note.setStyleSheet(
            f"background-color: {PALETTE['accent_soft']}; color: {PALETTE['accent']}; "
            "border-radius: 8px; padding: 10px;"
        )
        self.body.addWidget(note)
        self.add_footer(f"Stage Convert to {tgt_label}", "Cancel")

    def target_pttype(self) -> str:
        """Return 'gpt' or 'msdos'."""
        return self._target
