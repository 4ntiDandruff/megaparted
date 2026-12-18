"""Core planning logic for AOMEI Quick Partition (1-9) and 1-Click Adjust Space."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from megaparted.core.errors import (
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_SYSTEM_DISK_LOCKED,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp, format_int_id
from megaparted.core.safety import validate_dev_name
from megaparted.core.virtual_engine import next_virtual_id

MIB = 1024 * 1024
MIN_PART_MB = 32


@dataclass
class QuickPartitionItem:
    """Single target partition specification inside Quick Partition."""

    index: int
    size_mb: int
    fs_type: str = "ext4"
    label: str = ""
    locked: bool = False


@dataclass(frozen=True)
class QuickPartitionSpec:
    """Complete Quick Partition disk plan (1-9 partitions, GPT/MBR, 4K align)."""

    pttype: str
    align_4k: bool
    items: list[QuickPartitionItem]
    rebuild_mbr: bool = False


def distribute_quick_sizes(
    total_mb: int, items: list[QuickPartitionItem]
) -> list[QuickPartitionItem]:
    """Keep locked partition sizes fixed and split remaining space evenly across unlocked slots."""
    if not items:
        return []
    locked_sum = sum(max(MIN_PART_MB, it.size_mb) for it in items if it.locked)
    unlocked = [it for it in items if not it.locked]
    rem = max(0, total_mb - locked_sum)
    out: list[QuickPartitionItem] = []
    if unlocked:
        per = max(MIN_PART_MB, rem // len(unlocked))
        extra = max(0, rem - per * len(unlocked))
    else:
        per, extra = MIN_PART_MB, 0

    u_seen = 0
    for it in items:
        if it.locked:
            sz = max(MIN_PART_MB, it.size_mb)
        else:
            u_seen += 1
            sz = per + (extra if u_seen == len(unlocked) else 0)
        out.append(
            QuickPartitionItem(
                index=it.index,
                size_mb=sz,
                fs_type=it.fs_type,
                label=it.label,
                locked=it.locked,
            )
        )
    return out


def plan_quick_partition_ops(
    disk: DiskInfo,
    spec: QuickPartitionSpec,
    existing_ops: list[QueuedOp] | None = None,
) -> list[QueuedOp]:
    """Validate and compile Quick Partition into staged wipe_init + aligned create QueuedOps."""
    validate_dev_name(disk.name)
    if disk.is_system:
        raise DiskEngineError(
            ERR_SYSTEM_DISK_LOCKED,
            f"Quick Partition is blocked on OS disk /dev/{disk.name}.",
        )
    pt = spec.pttype.strip().lower()
    if pt not in {"gpt", "msdos"}:
        raise DiskEngineError(ERR_INVALID_PTTYPE, f"Unsupported partition table: {pt}")
    if not (1 <= len(spec.items) <= 9):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Quick Partition requires 1 to 9 partitions.")
    if pt == "msdos" and len(spec.items) > 4:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            "MBR supports at most 4 primary partitions. Switch to GPT for 5-9 partitions.",
        )

    usable_mb = max(0, (disk.size // MIB) - 2)
    total_req = sum(it.size_mb for it in spec.items)
    if any(it.size_mb < MIN_PART_MB for it in spec.items) or total_req > usable_mb:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Requested {format_int_id(total_req)} MB > usable {format_int_id(usable_mb)} MB.",
        )

    ops: list[QueuedOp] = list(existing_ops or [])
    planned: list[QueuedOp] = []
    wipe_op = QueuedOp(
        uuid.uuid4().hex[:8],
        "wipe_init",
        disk.name,
        None,
        f"Quick Partition: Initialize /dev/{disk.name} as {pt.upper()}",
        {"pttype": pt, "zero_fill": False},
    )
    planned.append(wipe_op)
    ops.append(wipe_op)

    cursor_b = 1 * MIB
    disk_end_b = max(cursor_b, disk.size - 1 * MIB - 1)
    for it in spec.items:
        vid = next_virtual_id(disk.name, ops)
        size_b = it.size_mb * MIB
        max_end_b = min(disk_end_b, cursor_b + size_b - 1)
        cr_op = QueuedOp(
            uuid.uuid4().hex[:8],
            "create",
            disk.name,
            None,
            f"Create {it.fs_type.upper()} ({format_int_id(it.size_mb)} MB)"
            + (f" '{it.label}'" if it.label else ""),
            {
                "virtual_id": vid,
                "start_b": cursor_b,
                "size_mb": it.size_mb,
                "fs_type": it.fs_type,
                "label": it.label,
                "max_end_b": max_end_b,
                "align_4k": spec.align_4k,
            },
        )
        planned.append(cr_op)
        ops.append(cr_op)
        cursor_b = max_end_b + 1
    return planned


def plan_one_click_adjust_ops(
    disk: DiskInfo,
    part: PartitionInfo,
    new_size_mb: int,
    neighbor_part: PartitionInfo | None = None,
) -> list[QueuedOp]:
    """Plan staged resize or neighbor-steal allocate op for AOMEI 1-Click Adjust Space."""
    validate_dev_name(disk.name)
    if disk.is_system or part.is_system:
        raise DiskEngineError(
            ERR_SYSTEM_DISK_LOCKED,
            f"1-Click Adjust Space is blocked on OS disk /dev/{disk.name}.",
        )
    if part.is_unallocated:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Select an existing partition to adjust.")

    curr_mb = max(1, part.size // MIB)
    used_mb = ((part.fs_used or 0) // MIB) + 16
    min_mb = max(MIN_PART_MB, used_mb)
    if new_size_mb < min_mb:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Target size {format_int_id(new_size_mb)} MB is below safe floor {min_mb} MB.",
        )

    delta_mb = new_size_mb - curr_mb
    if abs(delta_mb) < 1:
        return []

    if delta_mb < 0:
        return [
            QueuedOp(
                uuid.uuid4().hex[:8],
                "resize",
                disk.name,
                part.name,
                f"1-Click Adjust: Shrink {part.name} -> {format_int_id(new_size_mb)} MB",
                {"new_size_mb": new_size_mb},
            )
        ]

    # Expanding: use adjacent unallocated space first if enough, otherwise steal from neighbor
    max_unalloc_mb = max(curr_mb, part.max_resize_bytes // MIB)
    if new_size_mb <= max_unalloc_mb:
        return [
            QueuedOp(
                uuid.uuid4().hex[:8],
                "resize",
                disk.name,
                part.name,
                f"1-Click Adjust: Expand {part.name} -> {format_int_id(new_size_mb)} MB",
                {"new_size_mb": new_size_mb},
            )
        ]

    if neighbor_part is None or neighbor_part.is_unallocated:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            "No eligible adjacent donor partition has enough free space.",
        )
    nb_free_mb = max(0, (neighbor_part.size - (neighbor_part.fs_used or 0)) // MIB - 32)
    if delta_mb > nb_free_mb:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Neighbor /dev/{neighbor_part.name} only has {format_int_id(nb_free_mb)} MB free.",
        )
    return [
        QueuedOp(
            uuid.uuid4().hex[:8],
            "allocate",
            disk.name,
            part.name,
            f"1-Click Adjust: Allocate {format_int_id(delta_mb)} MB "
            f"from {neighbor_part.name} -> {part.name}",
            {"donor": neighbor_part.name, "alloc_mb": delta_mb},
        )
    ]
