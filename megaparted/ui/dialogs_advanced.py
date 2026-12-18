"""Dialogs for AOMEI 12-item Advanced > submenu (Type ID, UUID, Mountpoint, Align)."""

from __future__ import annotations

import uuid

from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo, format_int_id
from megaparted.core.ops_advanced_extra import check_partition_alignment, rebuild_mbr_info
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE

_GPT_CODES = [
    ("8300 - Linux Filesystem", "8300"),
    ("0700 - Microsoft Basic Data (NTFS/FAT/exFAT)", "0700"),
    ("ef00 - EFI System Partition", "ef00"),
    ("8200 - Linux Swap", "8200"),
    ("2700 - Windows Recovery Environment", "2700"),
]
_MBR_CODES = [
    ("0x83 - Linux Native", "0x83"),
    ("0x07 - NTFS / exFAT", "0x07"),
    ("0x0c - FAT32 LBA", "0x0c"),
    ("0x82 - Linux Swap", "0x82"),
    ("0xef - EFI System", "0xef"),
]


class TypeIdDialog(ThemedDialog):
    """Change GPT partition type code or MBR hex Type ID."""

    def __init__(
        self, disk: DiskInfo, part: PartitionInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__("Change Partition Type ID", width=460, parent=parent)
        self._pt = (disk.pttype or "gpt").lower()
        mode = "MBR Hex ID" if self._pt in {"dos", "msdos"} else "GPT Type Code / GUID"
        self.add_header(
            f"Change Type ID - /dev/{part.name}",
            f"Table: {self._pt.upper()} · Select a preset or enter a custom {mode}.",
            icon_key="flags",
        )
        self.combo = QComboBox()
        choices = _MBR_CODES if self._pt in {"dos", "msdos"} else _GPT_CODES
        for lbl, code in choices:
            self.combo.addItem(lbl, code)
        self.body.addWidget(QLabel("Common Partition Types:"))
        self.body.addWidget(self.combo)

        self.edit_code = QLineEdit(choices[0][1])
        self.combo.currentIndexChanged.connect(
            lambda: self.edit_code.setText(str(self.combo.currentData()))
        )
        self.body.addWidget(QLabel(f"Custom {mode}:"))
        self.body.addWidget(self.edit_code)
        self.add_footer("Apply Type ID", "Cancel")

    def type_code(self) -> str:
        return self.edit_code.text().strip()


class SerialUuidDialog(ThemedDialog):
    """Change filesystem UUID (EXT/BTRFS/Swap) or 8-hex volume serial (NTFS/FAT32)."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Change Serial Number / UUID", width=460, parent=parent)
        self._fs = (part.fstype or "").lower()
        is_hex = self._fs in {"ntfs", "fat32", "vfat", "fat16"}
        self.add_header(
            f"Change Serial / UUID - /dev/{part.name}",
            f"Filesystem: {(part.fstype or 'RAW').upper()} · "
            + ("8-hex Volume Serial (e.g. 4A8F12C0)" if is_hex else "Standard UUID or 'random'"),
            icon_key="key",
        )
        row = QHBoxLayout()
        self.edit_id = QLineEdit("random")
        btn_gen = QPushButton("Generate")
        btn_gen.setMinimumHeight(36)
        btn_gen.clicked.connect(lambda: self._gen(is_hex))
        row.addWidget(self.edit_id, 1)
        row.addWidget(btn_gen)
        self.body.addLayout(row)
        self.add_footer("Apply ID", "Cancel")

    def _gen(self, is_hex: bool) -> None:
        val = uuid.uuid4().hex[:8].upper() if is_hex else str(uuid.uuid4())
        self.edit_id.setText(val)

    def new_id(self) -> str:
        return self.edit_id.text().strip()


class MountpointDialog(ThemedDialog):
    """Linux equivalent of Change Drive Letter: Mount to directory or Unmount."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Change Mountpoint / Drive Path", width=460, parent=parent)
        self._unmount = False
        cur = ", ".join(part.mountpoints) if part.mountpoints else "Unmounted"
        self.add_header(
            f"Mountpoint - /dev/{part.name}",
            f"Current mount: {cur}",
            icon_key="folder_move",
        )
        default_mp = part.mountpoints[0] if part.mountpoints else f"/mnt/{part.label or part.name}"
        self.edit_mp = QLineEdit(default_mp)
        self.body.addWidget(QLabel("Target Mount Directory:"))
        self.body.addWidget(self.edit_mp)
        if part.mountpoints:
            btn_um = QPushButton("Unmount Now")
            btn_um.setObjectName("dangerBtn")
            btn_um.setMinimumHeight(40)
            btn_um.clicked.connect(self._choose_unmount)
            self.body.addWidget(btn_um)
        self.add_footer("Mount", "Cancel")

    def _choose_unmount(self) -> None:
        self._unmount = True
        self.accept()

    def result_mountpoint(self) -> str | None:
        return None if self._unmount else self.edit_mp.text().strip()


class AlignCheckDialog(ThemedDialog):
    """4K (4096 B) & 1 MiB (2048 sectors) partition alignment diagnostic viewer."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Partition Alignment", width=460, parent=parent)
        rep = check_partition_alignment(part)
        ok = bool(rep["aligned_4k"])
        self.add_header(
            f"Partition Alignment - /dev/{part.name}",
            str(rep["status"]),
            icon_key="align",
        )
        col = PALETTE["success"] if ok else PALETTE["warning"]
        bg = PALETTE["success_soft"] if ok else PALETTE["warning_soft"]
        banner = QLabel(
            f"Start Sector: {format_int_id(int(rep['start_sector']))} "
            f"({format_int_id(int(rep['start_bytes']))} B)\n"
            f"4K Aligned (4096 B): {'Yes' if ok else 'No'}  |  "
            f"1 MiB Aligned (2048 sectors): {'Yes' if rep['aligned_1m'] else 'No'}"
        )
        banner.setWordWrap(True)
        banner.setStyleSheet(
            f"background-color: {bg}; color: {col}; border-radius: 8px;"
            "padding: 12px; font-weight: 600;"
        )
        self.body.addWidget(banner)
        self.add_footer("Close", "")


class RebuildMbrDialog(ThemedDialog):
    """Read-only MBR/GPT bootloader diagnostic report (safe against OS disk corruption)."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__("Rebuild MBR Info", width=460, parent=parent)
        info = rebuild_mbr_info(disk)
        self.add_header(
            f"Rebuild MBR - /dev/{disk.name}",
            f"Table: {info['table']} · OS Locked: {info['os_locked']}",
            icon_key="boot_repair",
        )
        txt = QLabel(
            f"ms-sys: {info['ms_sys']}\n"
            f"grub-install: {info['grub_install']}\n\n"
            f"{info['recommendation']}"
        )
        txt.setWordWrap(True)
        txt.setStyleSheet(
            f"background-color: {PALETTE['bg_subtle']}; border-radius: 8px; padding: 12px;"
        )
        self.body.addWidget(txt)
        self.add_footer("Close", "")
