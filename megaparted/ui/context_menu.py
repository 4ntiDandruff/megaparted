"""Unified AOMEI right-click context menu & action availability rules."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.scanner import SUPPORTED_LABEL_FS, SUPPORTED_RESIZE_FS
from megaparted.core.tool_caps import ToolCapabilities, missing_tool_hint
from megaparted.ui.icons import make_icon
from megaparted.ui.theme import PALETTE


@dataclass(frozen=True)
class ActionSpec:
    """Definition of a contextual Disk, Partition, or Unallocated action."""

    key: str
    label: str
    icon: str
    enabled: bool
    color: str = PALETTE["text_primary"]
    tooltip: str = ""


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
        conv_label = (
            "Convert to MBR" if (disk.pttype or "").lower() == "gpt" else "Convert to GPT"
        )
        can_conv = writable and bool(disk.pttype)
        return "DISK OPERATIONS", [
            ActionSpec(
                "clone_disk", "Clone Disk", "clone", readable and has_dd, PALETTE["accent"],
                "" if has_dd else missing_tool_hint("ddrescue"),
            ),
            ActionSpec(
                "recover_part", "Partition Recovery", "recover", readable and has_td,
                PALETTE["warning"], "" if has_td else missing_tool_hint("testdisk"),
            ),
            ActionSpec("wipe_init", "Wipe && Initialize Disk", "wipe", writable, PALETTE["danger"]),
            ActionSpec("convert_pt", conv_label, "convert", can_conv),
            ActionSpec(
                "smart_health", "Disk Health (S.M.A.R.T.)",
                "health", readable, PALETTE["success"],
            ),
            ActionSpec(
                "surface_test", "Surface Test (Read-Only)",
                "surface", readable, PALETTE["accent"],
            ),
            ActionSpec("properties", "Disk Properties", "info", not busy),
        ]

    if part.is_unallocated:
        can_create = writable and bool(disk.pttype) and (
            (disk.pttype or "").lower() == "gpt" or len(real_parts) < 4
        )
        return "UNALLOCATED SPACE", [
            ActionSpec("create", "Create Partition", "create", can_create, PALETTE["accent"]),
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
        ActionSpec(
            "clone_part", "Clone Partition", "clone", can_clone_p, PALETTE["accent"],
            "" if has_clone else missing_tool_hint("ddrescue"),
        ),
        ActionSpec("split", "Split Partition", "split", can_split),
        ActionSpec("merge", "Merge Partitions", "merge", can_merge),
        ActionSpec("allocate", "Allocate Free Space", "allocate", can_alloc),
        ActionSpec("format", "Format Partition", "format", writable),
        ActionSpec("label", "Change Label", "label", can_label),
        ActionSpec("flags", "Change Flags", "flags", writable),
        ActionSpec("check_fs", "Check Partition", "check", can_check, PALETTE["success"]),
        ActionSpec("delete", "Delete Partition", "delete", writable, PALETTE["danger"]),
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
    """Create a borderless Light Matte QMenu matching the active sidebar actions."""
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
    return menu
