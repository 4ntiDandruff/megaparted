"""AOMEI v10.10-v11.0 9-category ribbon dropdown definitions, popovers, and tab buttons."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QHideEvent, QMouseEvent
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from megaparted.ui.icons import icon_size, make_icon, render_svg_pixmap
from megaparted.ui.palette import PALETTE


@dataclass(frozen=True)
class MenuItemSpec:
    """Single action row inside a category dropdown popover."""

    key: str
    title: str
    subtitle: str
    icon: str
    section: str = ""


CATEGORY_TABS: tuple[tuple[str, str, str], ...] = (
    ("clone", "Clone", "clone"),
    ("convert", "Convert", "convert"),
    ("free_up", "Free up", "free_up"),
    ("recover", "Recover", "recover"),
    ("wipe", "Wipe", "wipe"),
    ("test", "Test", "speed"),
    ("tools", "Tools", "tools"),
    ("virtual_disk", "Virtual Disk", "vhd"),
    ("backup", "Backup", "backup"),
)

_S = MenuItemSpec
CATEGORY_ITEMS: dict[str, tuple[MenuItemSpec, ...]] = {
    "clone": (
        _S("migrate_os", "Migrate OS", "Transfer OS & boot partitions to another disk", "windows"),
        _S("clone_disk", "Clone Disk", "Clone whole disk with layout & 4K alignment", "clone"),
        _S("clone_part", "Clone Partition", "Copy one partition to unallocated space", "split"),
    ),
    "convert": (
        _S("convert_pt", "Convert MBR/GPT", "Switch disk table without data loss",
           "convert", "DISK CONVERTER"),
        _S("dynamic_disk", "Dynamic Disk Info", "Inspect Linux LVM/MDADM layout", "disk"),
        _S("convert_fs", "Convert to NTFS/FAT32", "Safely reformat between NTFS & FAT32",
           "format", "PARTITION CONVERTER"),
        _S("convert_primary_logical", "Primary / Logical",
           "Toggle MBR primary or logical slot", "flags"),
    ),
    "free_up": (
        _S("pc_cleaner", "PC Cleaner", "Clean Linux cache, logs & temp junk", "free_up"),
        _S("app_mover", "App Mover", "Move folders/apps to another drive via symlink",
           "folder_move"),
        _S("delete_large", "Delete Large Files", "Find and remove oversized files", "large_files"),
        _S("duplicate_finder", "Duplicate Files Finder",
           "Find identical files by SHA-256", "duplicate"),
        _S("space_analyzer", "Disk Space Analyzer",
           "Inspect folder tree & % of parent", "analyzer"),
    ),
    "recover": (
        _S("recover_part", "Partition Recovery", "Scan lost partitions via TestDisk", "recover"),
        _S("recover_data", "Recover Data",
           "Carve deleted files from storage via PhotoRec", "large_files"),
        _S("boot_repair", "Boot Repair",
           "Diagnose and repair GRUB2, EFI & Windows boot", "boot_repair"),
    ),
    "wipe": (
        _S("wipe_disk", "Wipe Hard Drive", "Zero, Random, DoD 5520.22-M or Gutmann 35x", "wipe"),
        _S("wipe_part", "Wipe Partition", "Permanently overwrite partition data", "delete"),
        _S("shred_files", "Shred Files", "Destroy selected files & folders irreversibly", "shred"),
        _S("ssd_secure_erase", "SSD Secure Erase", "ATA Secure Erase / NVMe Format reset", "ssd"),
    ),
    "test": (
        _S("disk_speed", "Disk Speed Test", "Simple & Pro Seq/Rand 1MB/4KB benchmark", "speed"),
        _S("surface_test", "Disk Surface Test", "Scan block grid for damaged sectors", "surface"),
        _S("smart_health", "Disk Health (S.M.A.R.T.)",
           "Inspect live temperature, wear & status", "health"),
        _S("check_fs", "Check Partition", "Verify or repair filesystem consistency", "check"),
    ),
    "tools": (
        _S("bootable_media", "Make Bootable Media", "Write ISO image directly to USB drive", "usb"),
        _S("extend_wizard", "Extend Partition Wizard",
           "Guided expansion using free space", "expand"),
        _S("bitlocker", "BitLocker Encryption", "Unlock, mount or lock BitLocker drives", "lock"),
        _S("win_password", "Reset Windows Password", "Offline SAM account password reset", "key"),
        _S("uefi_boot", "UEFI BIOS Boot Manager",
           "Reorder, backup, restore & one-time EFI", "windows"),
        _S("hw_readiness", "Hardware & Win11 Checker",
           "Verify CPU, RAM, UEFI, SB & TPM 2.0", "checklist"),
        _S("users_groups", "Users and Groups",
           "Inspect and manage local accounts & groups", "users"),
    ),
    "virtual_disk": (
        _S("vhd_create", "Create VHD / IMG", "Create raw IMG, VHD, VHDX or QCOW2 image", "create"),
        _S("vhd_attach", "Attach VHD / IMG", "Mount virtual image as live block device", "vhd"),
        _S("vhd_detach", "Detach VHD / IMG", "Disconnect active loop/NBD virtual disks", "discard"),
    ),
    "backup": (
        _S("backup_disk", "Disk Backup", "Image whole disk compressed with zstd", "backup"),
        _S("backup_part", "Partition Backup", "Back up one partition with partclone/zstd", "disk"),
        _S("restore_image", "Restore Image",
           "Restore verified compressed image to target", "recover"),
    ),
}


class PopoverActionRow(QFrame):
    """Flat matte clickable item row inside a CategoryPopover."""

    clicked = pyqtSignal(str)

    def __init__(self, spec: MenuItemSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.setObjectName("popoverRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(46)

        hl = QHBoxLayout(self)
        hl.setContentsMargins(10, 7, 12, 7)
        hl.setSpacing(10)

        ic = QLabel()
        ic.setPixmap(render_svg_pixmap(spec.icon, PALETTE["accent"], 20))
        ic.setFixedSize(24, 24)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(ic)

        vl = QVBoxLayout()
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(1)
        t = QLabel(spec.title)
        t.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {PALETTE['text_primary']};")
        s = QLabel(spec.subtitle)
        s.setStyleSheet(f"font-size: 12px; color: {PALETTE['text_muted']};")
        vl.addWidget(t)
        vl.addWidget(s)
        hl.addLayout(vl, 1)

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:
        if event is not None and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.spec.key)
        super().mouseReleaseEvent(event)


class CategoryPopover(QFrame):
    """Borderless solid matte AOMEI dropdown popover attached beneath an active tab."""

    actionSelected = pyqtSignal(str)
    closed = pyqtSignal()

    def __init__(self, category_key: str, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.category_key = category_key
        self.setObjectName("aomeiPopover")
        self.setMinimumWidth(332)
        self._rows: dict[str, PopoverActionRow] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(2)

        for spec in CATEGORY_ITEMS.get(category_key, ()):
            if spec.section:
                sec = QLabel(spec.section)
                sec.setObjectName("sectionEyebrow")
                sec.setContentsMargins(10, 6, 8, 2)
                lay.addWidget(sec)
            row = PopoverActionRow(spec, self)
            row.clicked.connect(self.trigger_action)
            self._rows[spec.key] = row
            lay.addWidget(row)

    def trigger_action(self, action_key: str) -> None:
        """Emit actionSelected and dismiss the popover cleanly."""
        self.hide()
        self.actionSelected.emit(action_key)

    def hideEvent(self, event: QHideEvent | None) -> None:
        super().hideEvent(event)
        self.closed.emit()


class RibbonMenuButton(QToolButton):
    """Royal Blue AOMEI category tab that flips to solid white when its popover is active."""

    def __init__(self, key: str, label: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.category_key = key
        self._icon_name = icon_name
        self.setObjectName("ribbonCatBtn")
        self.setText(label)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(icon_size(20))
        self.set_active(False)

    def set_active(self, active: bool) -> None:
        """Toggle between idle white-on-royal-blue and active blue-on-white tab appearance."""
        self.setProperty("active", active)
        color = PALETTE["tab_active_text"] if active else "#FFFFFF"
        if not self.isEnabled():
            color = "#9DB7FF"
        self.setIcon(make_icon(self._icon_name, color, 20))
        if st := self.style():
            st.unpolish(self)
            st.polish(self)

    def setEnabled(self, enabled: bool) -> None:  # type: ignore[override]
        super().setEnabled(enabled)
        self.set_active(bool(self.property("active")) and enabled)
