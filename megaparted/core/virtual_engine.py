"""Pure-functional AOMEI-style Virtual Staging Engine for chained pending operations."""

from __future__ import annotations

import copy

from megaparted.core.errors import (
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_QUEUE_CONFLICT,
    ERR_SYSTEM_DISK_LOCKED,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp, format_bytes

MIB = 1024 * 1024
MBR_MAX_BYTES = 2 * (1024**4)


def is_virtual_part_name(name: str | None) -> bool:
    """Return True if a partition identifier represents an unapplied virtual partition."""
    return isinstance(name, str) and name.startswith("virt:")


def next_virtual_id(disk_name: str, ops: list[QueuedOp]) -> str:
    """Generate the next deterministic virtual partition ID for a disk."""
    used = {
        str(op.params.get("virtual_id", ""))
        for op in ops
        if op.disk == disk_name and op.params.get("virtual_id")
    }
    seq = 1
    while f"virt:{disk_name}:{seq}" in used:
        seq += 1
    return f"virt:{disk_name}:{seq}"


def _gap_seg(disk_name: str, start_b: int, end_b: int) -> PartitionInfo:
    size = end_b - start_b + 1
    return PartitionInfo(
        name="Unallocated",
        disk=disk_name,
        is_unallocated=True,
        start_b=start_b,
        end_b=end_b,
        size=size,
        size_human=format_bytes(size),
        label="Unallocated",
    )


def recompute_disk_layout(disk: DiskInfo) -> None:
    """Rebuild sorted layout with merged Unallocated gaps and updated left/right bounds."""
    if not disk.pttype or disk.pttype == "none":
        disk.layout = []
        return

    parts = sorted((p for p in disk.layout if not p.is_unallocated), key=lambda p: p.start_b)
    end_ceil = max(MIB, disk.size - MIB)
    rebuilt: list[PartitionInfo] = []
    cursor = MIB

    for part in parts:
        if part.start_b - cursor >= MIB:
            rebuilt.append(_gap_seg(disk.name, cursor, part.start_b - 1))
        part.size = max(0, part.end_b - part.start_b + 1)
        part.size_human = format_bytes(part.size)
        part.aligned_4k = (part.start_b % 4096) == 0
        rebuilt.append(part)
        cursor = part.end_b + 1

    if end_ceil - cursor + 1 >= MIB:
        rebuilt.append(_gap_seg(disk.name, cursor, end_ceil))

    for idx, seg in enumerate(rebuilt):
        if seg.is_unallocated:
            continue
        left = (
            rebuilt[idx - 1].start_b
            if idx > 0 and rebuilt[idx - 1].is_unallocated
            else seg.start_b
        )
        right = (
            rebuilt[idx + 1].end_b
            if idx + 1 < len(rebuilt) and rebuilt[idx + 1].is_unallocated
            else seg.end_b
        )
        seg.left_free_start_b = left
        seg.right_free_end_b = right
        seg.max_resize_bytes = max(seg.size, right - seg.start_b + 1)

    disk.layout = rebuilt


def _find_part(disk: DiskInfo, part_name: str | None) -> PartitionInfo:
    if not part_name:
        raise DiskEngineError(ERR_QUEUE_CONFLICT, "Missing target partition name.")
    for seg in disk.layout:
        if not seg.is_unallocated and seg.name == part_name:
            return seg
    raise DiskEngineError(
        ERR_QUEUE_CONFLICT,
        f"Partition {part_name} no longer exists in staged layout of /dev/{disk.name}.",
    )


def _check_no_overlap(
    disk: DiskInfo,
    start_b: int,
    end_b: int,
    ignore_name: str | None = None,
    ignore_names: set[str] | None = None,
) -> None:
    if start_b < MIB or end_b >= disk.size or end_b <= start_b:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Target range exceeds disk boundaries.")
    skip = set(ignore_names or ())
    if ignore_name:
        skip.add(ignore_name)
    for seg in disk.layout:
        if seg.is_unallocated or seg.name in skip:
            continue
        if not (end_b < seg.start_b or start_b > seg.end_b):
            raise DiskEngineError(
                ERR_OUT_OF_BOUNDS, f"Range overlaps existing partition {seg.name}."
            )


def _guard_mbr_slot(disk: DiskInfo, real_count: int) -> None:
    if disk.pttype in {"msdos", "dos"} and real_count >= 4:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS, "MBR partition table supports at most 4 primary partitions."
        )


def _apply_merge_or_allocate(disk: DiskInfo, op: QueuedOp) -> None:
    p = op.params
    target = _find_part(disk, op.partition)
    if op.op_type == "merge":
        donor = str(p.get("donor", ""))
        if donor == "Unallocated":
            ns = min(target.start_b, int(p.get("gap_start_b", target.start_b)))
            ne = max(target.end_b, int(p.get("gap_end_b", target.end_b)))
            _check_no_overlap(disk, ns, ne, ignore_name=target.name)
            target.start_b, target.end_b, target.pending_tag = ns, ne, "Merge"
        else:
            dp = _find_part(disk, donor)
            ns, ne = min(target.start_b, dp.start_b), max(target.end_b, dp.end_b)
            _check_no_overlap(disk, ns, ne, ignore_names={target.name, dp.name})
            target.start_b, target.end_b = ns, ne
            if target.fs_used is not None and dp.fs_used is not None:
                target.fs_used += dp.fs_used
            disk.layout = [s for s in disk.layout if s is not dp]
            target.pending_tag = "Merge"
        recompute_disk_layout(disk)
        return

    donor = _find_part(disk, str(p.get("donor", "")))
    alloc_b = int(p.get("alloc_mb", 0)) * MIB
    if alloc_b <= 0 or alloc_b >= donor.size:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Invalid allocation size.")
    parts = sorted((s for s in disk.layout if not s.is_unallocated), key=lambda s: s.start_b)
    di, ti = parts.index(donor), parts.index(target)
    if di < ti:
        donor.end_b -= alloc_b
        for mid in parts[di + 1 : ti]:
            mid.start_b -= alloc_b
            mid.end_b -= alloc_b
            mid.pending_tag = mid.pending_tag or "Moved"
        target.start_b -= alloc_b
    else:
        donor.start_b += alloc_b
        for mid in parts[ti + 1 : di]:
            mid.start_b += alloc_b
            mid.end_b += alloc_b
            mid.pending_tag = mid.pending_tag or "Moved"
        target.end_b += alloc_b
    donor.pending_tag = target.pending_tag = "Allocate"
    recompute_disk_layout(disk)


def _apply_single_op(disk: DiskInfo, op: QueuedOp) -> None:
    if disk.is_system:
        raise DiskEngineError(ERR_SYSTEM_DISK_LOCKED, f"OS disk /dev/{disk.name} is write-locked.")
    p = op.params
    real_parts = [s for s in disk.layout if not s.is_unallocated]

    if op.op_type == "wipe_init":
        pt = str(p.get("pttype", "gpt")).lower()
        disk.pttype = None if pt == "none" else ("dos" if pt == "msdos" else pt)
        disk.layout = []
        disk.pending_tag = "Wipe Raw" if pt == "none" else f"Init {pt.upper()}"
        recompute_disk_layout(disk)
    elif op.op_type == "convert_pt":
        target = str(p.get("target_pttype", "")).lower()
        if target not in {"gpt", "msdos", "dos"} or not disk.pttype:
            raise DiskEngineError(ERR_INVALID_PTTYPE, f"Cannot convert table to {target!r}.")
        if target in {"msdos", "dos"} and len(real_parts) > 4:
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, "MBR supports at most 4 primary partitions.")
        if target in {"msdos", "dos"} and any(x.end_b >= MBR_MAX_BYTES for x in real_parts):
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, "MBR cannot address partitions beyond 2 TiB.")
        disk.pttype = "msdos" if target in {"msdos", "dos"} else "gpt"
        disk.pending_tag = f"Convert -> {'MBR' if disk.pttype == 'msdos' else 'GPT'}"
    elif op.op_type == "delete":
        target = _find_part(disk, op.partition)
        disk.layout = [s for s in disk.layout if s is not target]
        recompute_disk_layout(disk)
    elif op.op_type == "create":
        if not disk.pttype or disk.pttype == "none":
            raise DiskEngineError(ERR_INVALID_PTTYPE, "Initialize disk (GPT/MBR) first.")
        _guard_mbr_slot(disk, len(real_parts))
        sb = max(MIB, int(p.get("start_b", MIB)))
        eb = sb + int(p.get("size_mb", 0)) * MIB - 1
        if p.get("max_end_b") is not None:
            eb = min(eb, int(p["max_end_b"]))
        _check_no_overlap(disk, sb, eb)
        vid = str(p.get("virtual_id") or f"virt:{disk.name}:{len(real_parts) + 1}")
        disk.layout.append(
            PartitionInfo(
                name=vid, disk=disk.name, is_unallocated=False, start_b=sb, end_b=eb,
                size=eb - sb + 1, size_human=format_bytes(eb - sb + 1),
                fstype=str(p.get("fs_type", "ext4")).lower(),
                label=str(p.get("label", "")) or None, fs_used=0,
                is_virtual=True, pending_tag="New",
            )
        )
        recompute_disk_layout(disk)
    elif op.op_type == "format":
        t = _find_part(disk, op.partition)
        t.fstype = str(p.get("fs_type", "ext4")).lower()
        t.label = str(p.get("label", "")) or None
        t.fs_used, t.pending_tag = 0, "Format"
    elif op.op_type == "label":
        t = _find_part(disk, op.partition)
        t.label = str(p.get("new_label", "")) or None
        t.pending_tag = "Label"
    elif op.op_type == "flags":
        t = _find_part(disk, op.partition)
        t.flags = [str(f) for f in (p.get("flags") or [])]
        t.pending_tag = "Flags"
    elif op.op_type in {"resize", "move"}:
        t = _find_part(disk, op.partition)
        ns = int(p.get("new_start_b", t.start_b))
        nsz = int(p.get("new_size_mb", t.size // MIB)) * MIB
        _check_no_overlap(disk, ns, ns + nsz - 1, ignore_name=t.name)
        t.start_b, t.end_b, t.pending_tag = ns, ns + nsz - 1, "Resize/Move"
        recompute_disk_layout(disk)
    elif op.op_type == "split":
        _guard_mbr_slot(disk, len(real_parts))
        t = _find_part(disk, op.partition)
        kb = int(p.get("keep_size_mb", 0)) * MIB
        if kb <= 0 or kb >= t.size:
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Split size must be inside partition range.")
        old_end = t.end_b
        t.end_b, t.pending_tag = t.start_b + kb - 1, "Split"
        ns = t.end_b + 1
        vid = str(p.get("virtual_id") or f"virt:{disk.name}:{len(real_parts) + 1}")
        disk.layout.append(
            PartitionInfo(
                name=vid, disk=disk.name, is_unallocated=False, start_b=ns, end_b=old_end,
                size=old_end - ns + 1, size_human=format_bytes(old_end - ns + 1),
                fstype=str(p.get("new_fs", t.fstype or "ext4")).lower(),
                label=str(p.get("new_label", "")) or None, fs_used=0,
                is_virtual=True, pending_tag="Split New",
            )
        )
        recompute_disk_layout(disk)
    elif op.op_type in {"merge", "allocate"}:
        _apply_merge_or_allocate(disk, op)


def simulate_layout(real_disks: list[DiskInfo], ops: list[QueuedOp]) -> list[DiskInfo]:
    """Return a simulated copy of real_disks after applying all queued ops in order."""
    sim = copy.deepcopy(real_disks)
    disk_map = {d.name: d for d in sim}
    for op in ops:
        disk = disk_map.get(op.disk)
        if disk is None:
            raise DiskEngineError(ERR_QUEUE_CONFLICT, f"Disk /dev/{op.disk} not found.")
        _apply_single_op(disk, op)
    return sim


def validate_staged_op(
    real_disks: list[DiskInfo], existing_ops: list[QueuedOp], new_op: QueuedOp
) -> list[DiskInfo]:
    """Validate new_op on top of existing_ops and return the resulting simulated disks."""
    return simulate_layout(real_disks, [*existing_ops, new_op])
