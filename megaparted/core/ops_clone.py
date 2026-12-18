"""Disk Clone and Partition Clone engines backed by ddrescue and partclone (OS-target locked)."""

from __future__ import annotations

import subprocess
import threading
from collections.abc import Callable

from megaparted.core.clone_stream import (
    CloneProgress,
    parse_ddrescue_chunk,
    parse_partclone_line,
    stream_ddrescue,
    stream_partclone,
)
from megaparted.core.errors import (
    ERR_INVALID_DEVICE,
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_TOOL_FAILED,
    DiskEngineError,
)
from megaparted.core.ops_partition import _get_disk_pttype, _list_disk_partitions
from megaparted.core.safety import (
    check_sudo_ready,
    guard_not_system_device,
    priv_prefix,
    reload_kernel_partition_table,
    split_part_name,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.scanner import MIB
from megaparted.core.tool_caps import probe_capabilities

__all__ = [
    "CloneProgress",
    "clone_disk_task",
    "clone_partition_task",
    "parse_ddrescue_chunk",
    "parse_partclone_line",
]


def _get_block_size_bytes(dev_name: str) -> int:
    try:
        res = subprocess.run(
            ["lsblk", "-bdno", "SIZE", f"/dev/{dev_name}"], capture_output=True, text=True
        )
    except OSError as exc:
        raise DiskEngineError(
            ERR_TOOL_FAILED, f"Failed to read size of /dev/{dev_name}: {exc}"
        ) from exc
    if res.returncode != 0 or not res.stdout.strip().isdigit():
        raise DiskEngineError(ERR_TOOL_FAILED, f"Cannot determine byte size of /dev/{dev_name}.")
    return int(res.stdout.strip())


def clone_disk_task(
    src_disk: str,
    dst_disk: str,
    on_progress: Callable[[CloneProgress], None],
    cancel_event: threading.Event,
    retries: int = 2,
) -> CloneProgress:
    """Clone entire physical disk via ddrescue (OS disk allowed as source, locked as target)."""
    validate_dev_name(src_disk)
    validate_dev_name(dst_disk)
    check_sudo_ready()
    guard_not_system_device(dst_disk)
    if src_disk == dst_disk:
        raise DiskEngineError(ERR_INVALID_DEVICE, "Source and target disk cannot be identical.")

    src_size = _get_block_size_bytes(src_disk)
    dst_size = _get_block_size_bytes(dst_disk)
    if dst_size < src_size:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Target /dev/{dst_disk} is smaller than source /dev/{src_disk}.",
        )
    if cancel_event.is_set():
        snap = CloneProgress(
            0.0, 0.0, "0 B", 0, "Rescue (ddrescue)", True, True, "Clone cancelled."
        )
        on_progress(snap)
        return snap

    unmount_device(dst_disk)
    res = stream_ddrescue(
        src_disk, dst_disk, retries, on_progress, cancel_event, "Rescue (ddrescue)"
    )
    if not res.cancelled:
        if dst_size > src_size:
            subprocess.run(
                [*priv_prefix(), "sgdisk", "-e", f"/dev/{dst_disk}"], capture_output=True
            )
        reload_kernel_partition_table(dst_disk)
    return res


def _create_raw_target_part(dst_disk: str, start_b: int, size_b: int, max_end_b: int) -> str:
    pttype = _get_disk_pttype(dst_disk)
    safe_start = max(MIB, int(start_b))
    end_b = min(int(max_end_b), safe_start + int(size_b) - 1)
    if end_b - safe_start + 1 < int(size_b) - MIB:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Target unallocated gap is smaller than source.")
    before = _list_disk_partitions(dst_disk)
    first_arg = "primary" if pttype in {"msdos", "dos"} else "cloned"
    r = subprocess.run(
        [
            *priv_prefix(), "parted", "-s", f"/dev/{dst_disk}",
            "mkpart", first_arg, f"{safe_start}B", f"{end_b}B",
        ],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise DiskEngineError(
            ERR_TOOL_FAILED, f"Failed to allocate target partition: {r.stderr.strip()}"
        )
    reload_kernel_partition_table(dst_disk)
    diff = sorted(_list_disk_partitions(dst_disk) - before)
    if len(diff) != 1:
        raise DiskEngineError(
            ERR_PART_NOT_FOUND, f"Cannot identify created target partition: {diff}"
        )
    return diff[0]


def clone_partition_task(
    src_part: str,
    dst_disk: str,
    dst_target: str | tuple[int, int],
    mode: str,
    on_progress: Callable[[CloneProgress], None],
    cancel_event: threading.Event,
    regen_uuid: bool = True,
) -> CloneProgress:
    """Clone a partition into an existing non-OS partition or unallocated gap."""
    validate_dev_name(src_part)
    validate_dev_name(dst_disk)
    check_sudo_ready()
    guard_not_system_device(dst_disk)

    src_size = _get_block_size_bytes(src_part)
    fs_res = subprocess.run(
        ["lsblk", "-dno", "FSTYPE", f"/dev/{src_part}"], capture_output=True, text=True
    )
    src_fs = fs_res.stdout.strip().lower()

    if isinstance(dst_target, tuple):
        dst_part = _create_raw_target_part(dst_disk, dst_target[0], src_size, dst_target[1])
    else:
        validate_dev_name(dst_target)
        guard_not_system_device(dst_target)
        if dst_target == src_part:
            raise DiskEngineError(ERR_INVALID_DEVICE, "Source and target partition cannot match.")
        if _get_block_size_bytes(dst_target) < src_size:
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Target partition is smaller than source.")
        dst_part = dst_target

    unmount_device(dst_part)
    caps = probe_capabilities()
    pc_bin = caps.partclone_for(src_fs) if mode == "smart" else None
    if pc_bin:
        res = stream_partclone(pc_bin, src_part, dst_part, on_progress, cancel_event)
    else:
        res = stream_ddrescue(
            src_part, dst_part, 2, on_progress, cancel_event, "Rescue (ddrescue)"
        )

    if not res.cancelled:
        pfx = priv_prefix()
        if regen_uuid:
            if src_fs in {"ext2", "ext3", "ext4"}:
                subprocess.run(
                    [*pfx, "e2fsck", "-f", "-p", f"/dev/{dst_part}"], capture_output=True
                )
                subprocess.run(
                    [*pfx, "tune2fs", "-U", "random", f"/dev/{dst_part}"], capture_output=True
                )
            elif src_fs == "btrfs":
                subprocess.run(
                    [*pfx, "btrfstune", "-f", "-u", f"/dev/{dst_part}"], capture_output=True
                )
            elif src_fs == "ntfs":
                subprocess.run(
                    [*pfx, "ntfslabel", "--new-serial", f"/dev/{dst_part}"], capture_output=True
                )
        d_name, _ = split_part_name(dst_part)
        reload_kernel_partition_table(d_name)
    return res
