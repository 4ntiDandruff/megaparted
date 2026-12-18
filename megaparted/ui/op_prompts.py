"""Dialog prompt helpers that turn operator selections into typed QueuedOp items."""

from __future__ import annotations

import uuid

from PyQt6.QtWidgets import QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.scanner import get_resize_bounds
from megaparted.ui.dialogs_ops import FormatDialog, LabelDialog, WipeInitDialog
from megaparted.ui.dialogs_size import CreateDialog, ResizeDialog


def _op_id() -> str:
    return uuid.uuid4().hex[:8]


def prompt_format_op(
    disk: DiskInfo, part: PartitionInfo, parent: QWidget
) -> QueuedOp | None:
    dlg = FormatDialog(part, parent)
    if not dlg.exec():
        return None
    data = dlg.get_data()
    return QueuedOp(
        op_id=_op_id(),
        op_type="format",
        disk=disk.name,
        partition=part.name,
        desc=f"Format /dev/{part.name} ke {data['fs_type'].upper()}",
        params=data,
    )


def prompt_create_op(
    disk: DiskInfo, free_seg: PartitionInfo, parent: QWidget
) -> QueuedOp | None:
    dlg = CreateDialog(free_seg, parent)
    if not dlg.exec():
        return None
    data = dlg.get_data()
    return QueuedOp(
        op_id=_op_id(),
        op_type="create",
        disk=disk.name,
        partition=None,
        desc=(
            f"Buat partisi {data['size_mb']} MB ({str(data['fs_type']).upper()}) "
            f"di /dev/{disk.name}"
        ),
        params={
            "start_b": free_seg.start_b,
            "max_end_b": free_seg.end_b,
            "size_mb": data["size_mb"],
            "fs_type": data["fs_type"],
            "label": data["label"],
        },
    )


def prompt_resize_op(
    disk: DiskInfo, part: PartitionInfo, parent: QWidget
) -> QueuedOp | None:
    bounds = get_resize_bounds(part, probe_used=True)
    dlg = ResizeDialog(part, bounds, parent)
    if not dlg.exec():
        return None
    new_mb = dlg.get_size_mb()
    if new_mb == bounds.curr_mb:
        return None
    return QueuedOp(
        op_id=_op_id(),
        op_type="resize",
        disk=disk.name,
        partition=part.name,
        desc=f"Resize /dev/{part.name} ke {new_mb} MB",
        params={"new_size_mb": new_mb},
    )


def prompt_label_op(
    disk: DiskInfo, part: PartitionInfo, parent: QWidget
) -> QueuedOp | None:
    dlg = LabelDialog(part, parent)
    if not dlg.exec():
        return None
    new_lbl = dlg.get_label()
    return QueuedOp(
        op_id=_op_id(),
        op_type="label",
        disk=disk.name,
        partition=part.name,
        desc=f"Ganti label /dev/{part.name} ke '{new_lbl or '-'}'",
        params={"fs_type": part.fstype or "fat32", "new_label": new_lbl},
    )


def build_delete_op(disk: DiskInfo, part: PartitionInfo) -> QueuedOp:
    return QueuedOp(
        op_id=_op_id(),
        op_type="delete",
        disk=disk.name,
        partition=part.name,
        desc=f"Hapus partisi /dev/{part.name}",
        params={},
    )


def prompt_wipe_init_op(disk: DiskInfo, parent: QWidget) -> QueuedOp | None:
    dlg = WipeInitDialog(disk, parent)
    if not dlg.exec():
        return None
    data = dlg.get_data()
    pt = str(data["pttype"]).upper()
    return QueuedOp(
        op_id=_op_id(),
        op_type="wipe_init",
        disk=disk.name,
        partition=None,
        desc=f"Wipe & inisialisasi /dev/{disk.name} ({pt})",
        params=data,
    )
