"""Contextual action computation, 12-item Advanced > submenu & Disk/Partition/Unallocated menus."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.scanner import SUPPORTED_LABEL_FS, SUPPORTED_RESIZE_FS
from megaparted.core.tool_caps import ToolCapabilities, missing_tool_hint
from megaparted.ui.icons import make_icon
from megaparted.ui.palette import PALETTE


@dataclass(frozen=True)
class ActionSpec:
    """Definition of a contextual Disk, Partition, or Unallocated action."""

    key: str
    label: str
    icon: str
    enabled: bool
    color: str = PALETTE["text_secondary"]
    tooltip: str = ""


ADVANCED_PARTITION_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("merge", "Merge Partitions", "merge"),
    ("change_mount", "Change Mountpoint / Letter", "folder_move"),
    ("label", "Change Label", "label"),
    ("change_type_id", "Change Partition Type ID", "flags"),
    ("change_serial", "Change Serial Number / UUID", "key"),
    ("set_active", "Set Active Partition", "bolt"),
    ("convert_fs", "Convert to NTFS / FAT32", "convert"),
    ("convert_primary_logical", "Convert Primary / Logical", "split"),
    ("toggle_hidden", "Hide / Unhide Partition", "hide"),
    ("align_check", "Partition Alignment (4K)", "align"),
    ("check_fs", "Check Partition", "check"),
    ("defrag", "Defrag Partition", "defrag"),
)


def compute_advanced_actions(
    disk: DiskInfo, part: PartitionInfo, priv_ok: bool, busy: bool
) -> list[ActionSpec]:
    """Compute the 12 AOMEI Advanced > submenu actions for the selected partition."""
    writable = priv_ok and not busy and not disk.is_system and not part.is_virtual
    readable = priv_ok and not busy and not part.is_virtual
    fs = (part.fstype or "").lower()
    can_merge = (
        priv_ok and not busy and not disk.is_system
        and fs in SUPPORTED_RESIZE_FS and len(disk.layout) > 1
    )
    can_label = priv_ok and not busy and not disk.is_system and fs in SUPPORTED_LABEL_FS
    can_check = readable and fs in {
        "ext2", "ext3", "ext4", "fat32", "vfat", "exfat", "ntfs", "btrfs"
    }
    can_defrag = readable and fs in {"ext4", "btrfs"}
    is_mbr = (disk.pttype or "").lower() in {"dos", "msdos"}
    hidden = "hidden" in [f.lower() for f in part.flags]

    enable_map = {
        "merge": can_merge,
        "change_mount": readable and not disk.is_system,
        "label": can_label,
        "change_type_id": writable,
        "change_serial": writable and fs in {
            "ext2", "ext3", "ext4", "btrfs", "ntfs", "fat32", "vfat", "swap", "linux-swap"
        },
        "set_active": writable,
        "convert_fs": writable,
        "convert_primary_logical": writable and is_mbr,
        "toggle_hidden": writable,
        "align_check": not busy,
        "check_fs": can_check,
        "defrag": can_defrag,
    }
    specs: list[ActionSpec] = []
    for key, lbl, ic in ADVANCED_PARTITION_ITEMS:
        text = (
            ("Unhide Partition" if hidden else "Hide Partition")
            if key == "toggle_hidden" else lbl
        )
        specs.append(ActionSpec(key, text, ic, bool(enable_map.get(key, False))))
    return specs


def compute_actions(
    disk: DiskInfo | None,
    part: PartitionInfo | None,
    priv_ok: bool,
    busy: bool,
    caps: ToolCapabilities | None = None,
) -> tuple[str, list[ActionSpec]]:
    """Return (section_title, ordered list of ActionSpecs) for current selection."""
    if disk is None:
        return "OPERATIONS", []

    writable = priv_ok and not busy and not disk.is_system
    readable = priv_ok and not busy
    real_parts = [p for p in disk.layout if not p.is_unallocated]
    has_dd = caps.ddrescue if caps else True
    has_clone = caps.has_clone if caps else True
    has_td = caps.testdisk if caps else True

    if part is None:
        conv_label = "Convert to MBR" if (disk.pttype or "").lower() == "gpt" else "Convert to GPT"
        can_conv = writable and bool(disk.pttype)
        return "DISK OPERATIONS", [
            ActionSpec(
                "clone_disk", "Clone Disk", "clone", readable and has_dd, PALETTE["accent"],
                "" if has_dd else missing_tool_hint("ddrescue"),
            ),
            ActionSpec("quick_partition", "Quick Partition", "quick", writable),
            ActionSpec(
                "recover_part", "Partition Recovery", "recover", readable and has_td,
                tooltip="" if has_td else missing_tool_hint("testdisk"),
            ),
            ActionSpec("convert_pt", conv_label, "convert", can_conv),
            ActionSpec("rebuild_mbr", "Rebuild MBR", "boot_repair", not busy),
            ActionSpec("smart_health", "Disk Health (S.M.A.R.T.)", "health", readable),
            ActionSpec("surface_test", "Disk Surface Test", "surface", readable),
            ActionSpec("disk_speed", "Disk Speed Test", "speed", not busy),
            ActionSpec("wipe_init", "Wipe && Initialize Disk", "wipe", writable, PALETTE["danger"]),
            ActionSpec("properties", "Disk Properties", "info", not busy),
        ]

    if part.is_unallocated:
        can_create = writable and bool(disk.pttype) and (
            (disk.pttype or "").lower() == "gpt" or len(real_parts) < 4
        )
        return "UNALLOCATED SPACE", [
            ActionSpec("create", "Create Partition", "create", can_create, PALETTE["accent"]),
            ActionSpec("recover_part", "Partition Recovery", "recover", readable and has_td),
            ActionSpec("properties", "Space Properties", "info", not busy),
        ]

    fs = (part.fstype or "").lower()
    can_resize = writable and fs in SUPPORTED_RESIZE_FS
    can_label = writable and fs in SUPPORTED_LABEL_FS
    can_split = can_resize and part.size >= 60 * 1024 * 1024 and (
        (disk.pttype or "").lower() == "gpt" or len(real_parts) < 4
    )
    can_merge = writable and fs in SUPPORTED_RESIZE_FS and len(disk.layout) > 1
    can_alloc = writable and fs in SUPPORTED_RESIZE_FS and len(real_parts) >= 2
    can_check = readable and not part.is_virtual and fs in {
        "ext2", "ext3", "ext4", "fat32", "vfat", "exfat", "ntfs", "btrfs",
    }
    can_clone_p = readable and not part.is_virtual and has_clone

    return "PARTITION OPERATIONS", [
        ActionSpec("resize_move", "Resize/Move Partition", "resize", can_resize, PALETTE["accent"]),
        ActionSpec("one_click_adjust", "1-Click Adjust Space", "adjust", can_resize),
        ActionSpec("split", "Split Partition", "split", can_split),
        ActionSpec("merge", "Merge Partitions", "merge", can_merge),
        ActionSpec("allocate", "Allocate Free Space", "allocate", can_alloc),
        ActionSpec(
            "clone_part", "Clone Partition", "clone", can_clone_p,
            tooltip="" if has_clone else missing_tool_hint("ddrescue"),
        ),
        ActionSpec("format", "Format Partition", "format", writable),
        ActionSpec("label", "Change Label", "label", can_label),
        ActionSpec("flags", "Change Flags", "flags", writable),
        ActionSpec("wipe_part", "Wipe Partition", "wipe", writable, PALETTE["danger"]),
        ActionSpec("delete", "Delete Partition", "delete", writable, PALETTE["danger"]),
        ActionSpec("check_fs", "Check Partition", "check", can_check),
        ActionSpec("properties", "Properties", "info", not busy),
    ]


def build_context_menu(
    parent: QWidget,
    disk: DiskInfo | None,
    part: PartitionInfo | None,
    priv_ok: bool,
    busy: bool,
    on_action: Callable[[str], None],
    caps: ToolCapabilities | None = None,
) -> QMenu:
    """Create a borderless solid matte AOMEI QMenu with nested 12-item Advanced > submenu."""
    menu = QMenu(parent)
    _title, specs = compute_actions(disk, part, priv_ok, busy, caps)
    for spec in specs:
        act = QAction(spec.label.replace("&&", "&"), menu)
        color = spec.color if spec.enabled else PALETTE["text_disabled"]
        act.setIcon(make_icon(spec.icon, color, 16))
        act.setEnabled(spec.enabled)
        if spec.tooltip:
            act.setToolTip(spec.tooltip)
        act.triggered.connect(lambda _checked=False, k=spec.key: on_action(k))
        menu.addAction(act)

    if disk is not None and part is not None and not part.is_unallocated:
        menu.addSeparator()
        adv_menu = menu.addMenu("Advanced")
        assert adv_menu is not None
        adv_menu.setIcon(make_icon("settings", PALETTE["accent"], 16))
        for sp in compute_advanced_actions(disk, part, priv_ok, busy):
            a = QAction(sp.label, adv_menu)
            col = sp.color if sp.enabled else PALETTE["text_disabled"]
            a.setIcon(make_icon(sp.icon, col, 16))
            a.setEnabled(sp.enabled)
            a.triggered.connect(lambda _c=False, k=sp.key: on_action(k))
            adv_menu.addAction(a)
    return menu
