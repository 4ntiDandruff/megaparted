"""Advanced multi-step partition ops: Split, Merge, and Allocate Free Space."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from megaparted.core.errors import (
    ERR_INSUFFICIENT_FREE_DATA,
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.ops_partition import (
    create_partition_and_identify,
    delete_partition_task,
)
from megaparted.core.ops_resize import (
    _get_part_geometry_bounds,
    move_and_resize_partition_task,
    resize_partition_task,
)
from megaparted.core.ops_table import (
    ALLOWED_FLAGS,
    convert_partition_table_task,
    run_checked,
    set_partition_flags_task,
)
from megaparted.core.safety import (
    check_sudo_ready,
    format_part_name,
    guard_not_system_device,
    priv_prefix,
    sanitize_label,
    split_part_name,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.scanner import (
    MIB,
    MIN_RESIZE_MB,
    SUPPORTED_RESIZE_FS,
    parse_parted_free,
    probe_fs_used_bytes,
)

__all__ = [
    "ALLOWED_FLAGS",
    "allocate_free_space_task",
    "convert_partition_table_task",
    "merge_partitions_task",
    "set_partition_flags_task",
    "split_partition_task",
]


def split_partition_task(
    disk: str, partition: str, keep_size_mb: int, new_fs: str, new_label: str = ""
) -> tuple[str, str]:
    """Shrink partition to keep_size_mb and create a new partition in the freed space."""
    validate_dev_name(disk)
    part_disk, part_num = split_part_name(partition)
    if part_disk != disk:
        raise DiskEngineError(ERR_PART_NOT_FOUND, f"/dev/{partition} not on /dev/{disk}.")
    check_sudo_ready()
    guard_not_system_device(disk)
    guard_not_system_device(partition)

    _start_b, old_end_b, _, _, _ = _get_part_geometry_bounds(disk, part_num)
    resize_partition_task(disk, partition, keep_size_mb)
    _, new_end_b, _, _, max_right = _get_part_geometry_bounds(disk, part_num)
    new_start_b = ((new_end_b + MIB) // MIB) * MIB
    new_avail_mb = (min(old_end_b, max_right) - new_start_b + 1) // MIB
    new_part, _ = create_partition_and_identify(
        disk, new_start_b, new_avail_mb, new_fs, new_label, max_end_b=max_right
    )
    return new_part, (
        f"Split /dev/{partition} ({keep_size_mb} MB) and "
        f"created /dev/{new_part} ({new_avail_mb} MB)"
    )


def merge_partitions_task(
    disk: str,
    target_part: str,
    donor: str,
    gap_start_b: int = 0,
    gap_end_b: int = 0,
    merge_folder: str = "",
) -> str:
    """Merge a partition with adjacent Unallocated space or copy-merge an adjacent partition."""
    validate_dev_name(disk)
    t_disk, t_num = split_part_name(target_part)
    if t_disk != disk:
        raise DiskEngineError(ERR_PART_NOT_FOUND, f"/dev/{target_part} not on /dev/{disk}.")
    check_sudo_ready()
    guard_not_system_device(disk)
    guard_not_system_device(target_part)

    t_start, t_end, _, _, _ = _get_part_geometry_bounds(disk, t_num)
    if donor == "Unallocated":
        new_start = min(t_start, int(gap_start_b or t_start))
        new_end = max(t_end, int(gap_end_b or t_end))
        new_mb = max(MIN_RESIZE_MB, (new_end - new_start + 1) // MIB)
        return move_and_resize_partition_task(disk, target_part, new_start, new_mb)

    d_disk, d_num = split_part_name(donor)
    if d_disk != disk or donor == target_part:
        raise DiskEngineError(ERR_PART_NOT_FOUND, "Donor partition must be on the same disk.")
    guard_not_system_device(donor)

    d_start, d_end, _, _, _ = _get_part_geometry_bounds(disk, d_num)
    fs_res = run_checked(["lsblk", "-dno", "FSTYPE", f"/dev/{target_part}"], "Check target FS")
    t_fs = fs_res.stdout.strip().lower()
    if t_fs not in SUPPORTED_RESIZE_FS:
        raise DiskEngineError(
            ERR_UNSUPPORTED_FS, f"Target merge filesystem {t_fs.upper()} does not support resize."
        )

    unmount_device(target_part)
    unmount_device(donor)

    t_used = probe_fs_used_bytes(target_part, t_fs) or 0
    d_fs_res = run_checked(["lsblk", "-dno", "FSTYPE", f"/dev/{donor}"], "Check donor FS")
    d_fs = d_fs_res.stdout.strip().lower()
    d_used = probe_fs_used_bytes(donor, d_fs) or 0
    t_size = t_end - t_start + 1
    if d_used > 0 and (t_size - t_used) < (d_used + 8 * MIB):
        raise DiskEngineError(
            ERR_INSUFFICIENT_FREE_DATA,
            "Target partition lacks free space to copy donor data before expanding.",
        )

    folder_clean = sanitize_label(merge_folder or f"merged_{donor}", "ext4") or f"merged_{donor}"
    pfx = priv_prefix()
    tmp_root = Path(tempfile.mkdtemp(prefix="megaparted_merge_", dir="/tmp"))
    mnt_t, mnt_d = tmp_root / "target", tmp_root / "donor"
    mnt_t.mkdir()
    mnt_d.mkdir()
    try:
        run_checked([*pfx, "mount", f"/dev/{target_part}", str(mnt_t)], "Mount target partition")
        run_checked([*pfx, "mount", "-o", "ro", f"/dev/{donor}", str(mnt_d)], "Mount donor")
        t_free = shutil.disk_usage(mnt_t).free
        d_actual = shutil.disk_usage(mnt_d).used
        if d_actual > 0 and t_free < (d_actual + 8 * MIB):
            raise DiskEngineError(
                ERR_INSUFFICIENT_FREE_DATA,
                "Target partition lacks free space for donor data before merging.",
            )
        dest_dir = mnt_t / folder_clean
        run_checked([*pfx, "mkdir", "-p", str(dest_dir)], "Create merge folder")
        run_checked([*pfx, "cp", "-a", f"{mnt_d}/.", str(dest_dir)], "Copy files from donor")
    finally:
        subprocess.run([*pfx, "umount", str(mnt_d)], capture_output=True)
        subprocess.run([*pfx, "umount", str(mnt_t)], capture_output=True)
        shutil.rmtree(tmp_root, ignore_errors=True)

    delete_partition_task(donor)
    new_start = min(t_start, d_start)
    new_end = max(t_end, d_end)
    new_mb = max(MIN_RESIZE_MB, (new_end - new_start + 1) // MIB)
    move_and_resize_partition_task(disk, target_part, new_start, new_mb)
    return f"Merged /dev/{donor} into /dev/{target_part}/{folder_clean} ({new_mb} MB)"


def allocate_free_space_task(disk: str, donor_part: str, target_part: str, alloc_mb: int) -> str:
    """Shrink donor partition by alloc_mb, shift intermediate partitions, and expand target."""
    validate_dev_name(disk)
    d_disk, d_num = split_part_name(donor_part)
    t_disk, t_num = split_part_name(target_part)
    if d_disk != disk or t_disk != disk or donor_part == target_part:
        raise DiskEngineError(ERR_PART_NOT_FOUND, "Donor and target must be distinct on same disk.")
    check_sudo_ready()
    guard_not_system_device(disk)
    guard_not_system_device(donor_part)
    guard_not_system_device(target_part)

    res = run_checked(
        [*priv_prefix(), "parted", "-m", "-s", f"/dev/{disk}", "unit", "B", "print", "free"],
        f"Read layout /dev/{disk}",
    )
    parts = [e for e in parse_parted_free(res.stdout) if e["type"] != "free"]
    nums = [str(e["num"]) for e in parts]
    if d_num not in nums or t_num not in nums:
        raise DiskEngineError(ERR_PART_NOT_FOUND, "Donor or target partition not found.")

    di, ti = nums.index(d_num), nums.index(t_num)
    alloc_b = int(alloc_mb) * MIB
    d_curr_mb = int(parts[di]["size_b"]) // MIB
    if alloc_mb < MIN_RESIZE_MB or d_curr_mb - alloc_mb < MIN_RESIZE_MB:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Allocation size exceeds safe donor bounds.")

    if di < ti:
        resize_partition_task(disk, donor_part, d_curr_mb - alloc_mb)
        for mid in parts[di + 1 : ti]:
            mp = format_part_name(disk, str(mid["num"]))
            move_and_resize_partition_task(
                disk, mp, int(mid["start_b"]) - alloc_b, int(mid["size_b"]) // MIB
            )
        t_start, _, t_size, _, _ = _get_part_geometry_bounds(disk, t_num)
        move_and_resize_partition_task(
            disk, target_part, t_start - alloc_b, (t_size // MIB) + alloc_mb
        )
    else:
        resize_partition_task(disk, donor_part, d_curr_mb - alloc_mb)
        d_start, _, d_size, _, _ = _get_part_geometry_bounds(disk, d_num)
        move_and_resize_partition_task(disk, donor_part, d_start + alloc_b, d_size // MIB)
        for mid in reversed(parts[ti + 1 : di]):
            mp = format_part_name(disk, str(mid["num"]))
            move_and_resize_partition_task(
                disk, mp, int(mid["start_b"]) + alloc_b, int(mid["size_b"]) // MIB
            )
        _, _, t_size, _, _ = _get_part_geometry_bounds(disk, t_num)
        resize_partition_task(disk, target_part, (t_size // MIB) + alloc_mb)

    return f"Allocated {alloc_mb} MB from /dev/{donor_part} to /dev/{target_part}"
