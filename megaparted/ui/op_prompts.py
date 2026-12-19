"""Dialog-to-QueuedOp adapters converting AOMEI user interactions into staged operations."""

from __future__ import annotations

import uuid

from PyQt6.QtWidgets import QDialog, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.scanner import MIB, get_resize_bounds
from megaparted.core.tool_caps import ToolCapabilities
from megaparted.core.virtual_engine import next_virtual_id
from megaparted.ui.dialogs_base import PropertiesDialog
from megaparted.ui.dialogs_clone import CloneDiskDialog, ClonePartitionDialog
from megaparted.ui.dialogs_diag import (
    CheckPartitionDialog,
    SmartHealthDialog,
    SurfaceTestDialog,
)
from megaparted.ui.dialogs_merge import AllocateDialog, MergeDialog
from megaparted.ui.dialogs_ops import (
    ConvertPtDialog,
    FlagsDialog,
    FormatDialog,
    LabelDialog,
    WipeInitDialog,
)
from megaparted.ui.dialogs_recovery import PartitionRecoveryDialog
from megaparted.ui.dialogs_size import CreateDialog, ResizeMoveDialog, SplitDialog
from megaparted.ui.dialogs_windows import WindowsToolsDialog
from megaparted.ui.unit_controls import default_unit_for_mb, format_mb_unit


def _fmt_sz(mb: int) -> str:
    return format_mb_unit(mb, default_unit_for_mb(mb))


def _oid() -> str:
    return uuid.uuid4().hex[:8]


def prompt_staged_action(
    parent: QWidget,
    action_key: str,
    disk: DiskInfo,
    part: PartitionInfo | None,
    existing_ops: list[QueuedOp],
) -> tuple[QueuedOp | None, str]:
    """Show dialog for action_key and return (QueuedOp | None, info_or_error_msg)."""
    if action_key == "wipe_init":
        dlg = WipeInitDialog(disk, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        pt, zf = dlg.values()
        pt_lbl = "Raw Wipe" if pt == "none" else pt.upper()
        desc = f"Wipe & Init /dev/{disk.name} -> {pt_lbl}" + (" (Zero-Fill)" if zf else "")
        return (
            QueuedOp(_oid(), "wipe_init", disk.name, None, desc, {"pttype": pt, "zero_fill": zf}),
            "",
        )

    if action_key == "convert_pt":
        dlg = ConvertPtDialog(disk, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        target = dlg.target_pttype()
        lbl = "MBR" if target == "msdos" else "GPT"
        return (
            QueuedOp(
                _oid(), "convert_pt", disk.name, None,
                f"Convert /dev/{disk.name} -> {lbl} (Non-Destructive)",
                {"target_pttype": target},
            ),
            "",
        )

    if part is None:
        return None, ""

    if action_key == "create" and part.is_unallocated:
        dlg = CreateDialog(part, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        sz_mb, fs, label = dlg.values()
        vid = next_virtual_id(disk.name, existing_ops)
        desc = f"Create {fs.upper()} ({_fmt_sz(sz_mb)}) on /dev/{disk.name}"
        if label:
            desc += f" [{label}]"
        return (
            QueuedOp(
                _oid(), "create", disk.name, None, desc,
                {
                    "virtual_id": vid,
                    "start_b": max(MIB, part.start_b),
                    "size_mb": sz_mb,
                    "fs_type": fs,
                    "label": label,
                    "max_end_b": part.end_b,
                },
            ),
            "",
        )

    if part.is_unallocated:
        return None, ""

    if action_key == "format":
        dlg = FormatDialog(part, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        fs, label = dlg.values()
        _cluster, wipe_first = dlg.extra_options()
        tag = " (Wipe First)" if wipe_first else ""
        return (
            QueuedOp(
                _oid(), "format", disk.name, part.name,
                f"Format {part.name} -> {fs.upper()}" + (f" [{label}]" if label else "") + tag,
                {"fs_type": fs, "label": label, "wipe_before": wipe_first},
            ),
            "",
        )

    if action_key == "label":
        dlg = LabelDialog(part, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        new_lbl = dlg.new_label()
        return (
            QueuedOp(
                _oid(), "label", disk.name, part.name,
                f"Change Label {part.name} -> '{new_lbl or '-'}'",
                {"fs_type": part.fstype or "", "new_label": new_lbl},
            ),
            "",
        )

    if action_key == "flags":
        dlg = FlagsDialog(part, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        flags = dlg.selected_flags()
        return (
            QueuedOp(
                _oid(), "flags", disk.name, part.name,
                f"Set Flags {part.name}: {', '.join(flags) or 'none'}",
                {"flags": flags},
            ),
            "",
        )

    if action_key == "delete":
        return (
            QueuedOp(_oid(), "delete", disk.name, part.name, f"Delete Partition {part.name}", {}),
            "",
        )

    if action_key == "resize_move":
        bounds = get_resize_bounds(part, probe_used=not part.is_virtual)
        if not bounds.supported:
            return None, bounds.reason
        dlg = ResizeMoveDialog(part, bounds, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        new_start_b, new_size_mb = dlg.values()
        moved = abs(new_start_b - part.start_b) >= MIB
        if not moved and abs(new_size_mb - bounds.curr_mb) < 1:
            return None, ""
        op_type = "move" if moved else "resize"
        desc = (
            f"Move & Resize {part.name} -> {_fmt_sz(new_size_mb)}"
            if moved
            else f"Resize {part.name} -> {_fmt_sz(new_size_mb)}"
        )
        params = (
            {"new_start_b": new_start_b, "new_size_mb": new_size_mb}
            if moved
            else {"new_size_mb": new_size_mb}
        )
        return QueuedOp(_oid(), op_type, disk.name, part.name, desc, params), ""

    if action_key == "split":
        bounds = get_resize_bounds(part, probe_used=not part.is_virtual)
        if not bounds.supported or not bounds.can_shrink:
            return None, bounds.reason or "Partition cannot be shrunk enough to split."
        dlg = SplitDialog(part, bounds, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        keep_mb, new_fs, new_lbl = dlg.values()
        vid = next_virtual_id(disk.name, existing_ops)
        desc = f"Split {part.name} ({_fmt_sz(keep_mb)} + new {new_fs.upper()})"
        return (
            QueuedOp(
                _oid(), "split", disk.name, part.name, desc,
                {
                    "keep_size_mb": keep_mb,
                    "new_fs": new_fs,
                    "new_label": new_lbl,
                    "virtual_id": vid,
                },
            ),
            "",
        )

    if action_key == "merge":
        dlg = MergeDialog(disk, part, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        nb, folder = dlg.values()
        if nb is None:
            return None, "No adjacent region available to merge."
        if nb.is_unallocated:
            return (
                QueuedOp(
                    _oid(), "merge", disk.name, part.name,
                    f"Merge {part.name} + Unallocated ({nb.size_human})",
                    {"donor": "Unallocated", "gap_start_b": nb.start_b, "gap_end_b": nb.end_b},
                ),
                "",
            )
        return (
            QueuedOp(
                _oid(), "merge", disk.name, part.name,
                f"Merge {nb.name} into {part.name}/{folder or 'merged_data'}",
                {"donor": nb.name, "merge_folder": folder or "merged_data"},
            ),
            "",
        )

    if action_key == "allocate":
        dlg = AllocateDialog(disk, part, parent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        donor, alloc_mb = dlg.values()
        if not donor:
            return None, "No eligible donor partition on this disk."
        return (
            QueuedOp(
                _oid(), "allocate", disk.name, part.name,
                f"Allocate {_fmt_sz(alloc_mb)} from {donor} -> {part.name}",
                {"donor": donor, "alloc_mb": alloc_mb},
            ),
            "",
        )

    return None, ""


def run_immediate_action(
    parent: QWidget,
    action_key: str,
    disk: DiskInfo | None,
    part: PartitionInfo | None,
    all_disks: list[DiskInfo],
    caps: ToolCapabilities,
) -> tuple[bool, bool]:
    """Execute immediate dialog/wizard actions; return (handled, needs_rescan)."""
    win_tabs = {"win_tools": 0, "uefi_boot": 0, "win_password": 1, "bitlocker": 2}
    if action_key in win_tabs:
        WindowsToolsDialog(all_disks, caps, parent, initial_tab=win_tabs[action_key]).exec()
        return True, False
    if disk is None:
        return False, False
    if action_key == "properties":
        PropertiesDialog(disk, part, parent).exec()
        return True, False
    if action_key == "smart_health":
        SmartHealthDialog(disk, parent).exec()
        return True, False
    if action_key == "surface_test":
        SurfaceTestDialog(disk, parent).exec()
        return True, False
    if action_key == "check_fs" and part is not None and not part.is_unallocated:
        dlg_c = CheckPartitionDialog(disk, part, parent)
        dlg_c.exec()
        return True, dlg_c.did_mutate
    if action_key == "clone_disk":
        dlg = CloneDiskDialog(disk, all_disks, parent)
        dlg.exec()
        return True, dlg.did_mutate
    if action_key == "clone_part" and part is not None and not part.is_unallocated:
        dlg_p = ClonePartitionDialog(part, all_disks, caps, parent)
        dlg_p.exec()
        return True, dlg_p.did_mutate
    if action_key == "recover_part":
        dlg_r = PartitionRecoveryDialog(disk, parent)
        dlg_r.exec()
        return True, dlg_r.did_mutate
    return False, False
