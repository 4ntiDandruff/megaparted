"""Safe resize and overlap-aware partition move operations (EXT2/3/4, NTFS, and raw offset)."""

from __future__ import annotations

import subprocess

from megaparted.core.errors import (
    ERR_INSUFFICIENT_FREE_DATA,
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_TOOL_FAILED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.models import format_bytes
from megaparted.core.safety import (
    check_sudo_ready,
    guard_not_system_device,
    priv_prefix,
    reload_kernel_partition_table,
    split_part_name,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.scanner import (
    MIB,
    MIN_RESIZE_MB,
    NTFSRESIZE_MIN_RE,
    RESIZE_HEADROOM_BYTES,
    SUPPORTED_RESIZE_FS,
    parse_dumpe2fs_info,
    parse_parted_free,
    parse_resize2fs_min_blocks,
)


def _run_sub(
    argv: list[str], fail_msg: str, stdin_text: str | None = None
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(argv, input=stdin_text, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {exc}") from exc


def _run_fs_step(argv: list[str], fail_msg: str, stdin_text: str | None = None) -> None:
    res = _run_sub(argv, fail_msg, stdin_text=stdin_text)
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {detail}")


def _get_part_geometry_bounds(disk: str, part_num: str) -> tuple[int, int, int, int, int]:
    """Return (start_b, end_b, size_b, min_left_start_b, max_right_end_b)."""
    res = _run_sub(
        [*priv_prefix(), "parted", "-m", "-s", f"/dev/{disk}", "unit", "B", "print", "free"],
        f"Failed to read partition layout of /dev/{disk}",
    )
    if res.returncode != 0:
        raise DiskEngineError(
            ERR_TOOL_FAILED, f"Failed to read partition geometry: {res.stderr.strip()}"
        )
    entries = parse_parted_free(res.stdout)
    for idx, entry in enumerate(entries):
        if entry["type"] != "free" and entry["num"] == part_num:
            start_b = int(entry["start_b"])
            end_b = int(entry["end_b"])
            size_b = int(entry["size_b"])
            min_left = (
                max(MIB, int(entries[idx - 1]["start_b"]))
                if idx > 0 and entries[idx - 1]["type"] == "free"
                else start_b
            )
            max_right = (
                int(entries[idx + 1]["end_b"])
                if idx + 1 < len(entries) and entries[idx + 1]["type"] == "free"
                else end_b
            )
            return start_b, end_b, size_b, min_left, max_right
    raise DiskEngineError(
        ERR_PART_NOT_FOUND, f"Partition number {part_num} not found on /dev/{disk}."
    )


def _measure_min_used_bytes(part_path: str, fs: str) -> int:
    pfx = priv_prefix()
    if fs in {"ext2", "ext3", "ext4"}:
        chk = _run_sub([*pfx, "e2fsck", "-f", "-p", part_path], f"e2fsck failed on {part_path}")
        if chk.returncode not in (0, 1):
            raise DiskEngineError(
                ERR_TOOL_FAILED, f"e2fsck failed: {(chk.stderr or chk.stdout).strip()}"
            )
        dump = _run_sub([*pfx, "dumpe2fs", "-h", part_path], "dumpe2fs failed")
        if dump.returncode != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"dumpe2fs failed: {dump.stderr.strip()}")
        _, _, block_size = parse_dumpe2fs_info(dump.stdout)
        est = _run_sub([*pfx, "resize2fs", "-P", part_path], "resize2fs -P failed")
        if est.returncode != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"resize2fs -P failed: {est.stderr.strip()}")
        return parse_resize2fs_min_blocks(est.stdout) * block_size

    if fs == "ntfs":
        info = _run_sub([*pfx, "ntfsresize", "--info", "-f", part_path], "ntfsresize --info failed")
        if info.returncode != 0:
            raise DiskEngineError(
                ERR_TOOL_FAILED, f"ntfsresize --info failed: {(info.stderr or info.stdout).strip()}"
            )
        match = NTFSRESIZE_MIN_RE.search(info.stdout)
        if not match:
            raise DiskEngineError(
                ERR_TOOL_FAILED, "Failed to parse minimum NTFS size from ntfsresize --info."
            )
        return int(match.group(1))

    raise DiskEngineError(ERR_UNSUPPORTED_FS, f"Filesystem {fs} does not support safe shrink.")


def _get_logical_sector_size(disk: str) -> int:
    res = _run_sub(["lsblk", "-dno", "LOG-SEC", f"/dev/{disk}"], "Failed to read sector size")
    if res.returncode == 0 and res.stdout.strip().isdigit():
        sec = int(res.stdout.strip())
        if sec > 0:
            return sec
    return 512


def resize_partition_task(disk: str, partition: str, new_size_mb: int) -> str:
    """Safely shrink or expand EXT2/3/4 or NTFS partition and its filesystem."""
    validate_dev_name(disk)
    part_disk, part_num = split_part_name(partition)
    if part_disk != disk:
        raise DiskEngineError(
            ERR_PART_NOT_FOUND, f"/dev/{partition} does not belong to /dev/{disk}."
        )
    check_sudo_ready()
    guard_not_system_device(disk)
    guard_not_system_device(partition)

    size_int = int(new_size_mb)
    if size_int < MIN_RESIZE_MB:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Minimum resize size is {MIN_RESIZE_MB} MB.")

    dev_path, part_path = f"/dev/{disk}", f"/dev/{partition}"
    fs_res = _run_sub(["lsblk", "-dno", "FSTYPE", part_path], "Failed to check partition")
    if fs_res.returncode != 0:
        raise DiskEngineError(ERR_PART_NOT_FOUND, f"Partition /dev/{partition} not found.")
    fs = (fs_res.stdout.strip().splitlines()[0].strip() if fs_res.stdout.strip() else "").lower()
    if fs not in SUPPORTED_RESIZE_FS:
        raise DiskEngineError(
            ERR_UNSUPPORTED_FS,
            f"Safe resize supports EXT2/3/4 and NTFS only (not {fs.upper() or 'RAW'}).",
        )

    start_b, _, curr_size_b, _, max_end_b = _get_part_geometry_bounds(disk, part_num)
    new_size_b = size_int * MIB
    if abs(new_size_b - curr_size_b) < MIB:
        return f"Partition /dev/{partition} already at {size_int} MB (no change)"

    new_end_b = start_b + new_size_b - 1
    if new_end_b > max_end_b:
        max_avail_mb = (max_end_b - start_b + 1) // MIB
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Target size ({size_int} MB) exceeds free space ({max_avail_mb} MB).",
        )

    unmount_device(partition)
    pfx = priv_prefix()

    if new_size_b < curr_size_b:
        min_used_b = _measure_min_used_bytes(part_path, fs)
        min_safe_b = max(MIN_RESIZE_MB * MIB, min_used_b + RESIZE_HEADROOM_BYTES)
        if new_size_b < min_safe_b:
            raise DiskEngineError(
                ERR_INSUFFICIENT_FREE_DATA,
                f"Target shrink ({format_bytes(new_size_b)}) below "
                f"safe limit ({format_bytes(min_safe_b)}).",
            )
        fs_shrink_b = max(min_used_b, new_size_b - (4 * MIB))
        if fs in {"ext2", "ext3", "ext4"}:
            _run_fs_step(
                [*pfx, "resize2fs", part_path, f"{max(1024, fs_shrink_b // 1024)}K"],
                f"Failed to shrink {fs}",
            )
        else:
            _run_fs_step(
                [*pfx, "ntfsresize", "-f", "-P", "-s", str(fs_shrink_b), part_path],
                "Failed to shrink NTFS",
                stdin_text="y\n",
            )
        _run_fs_step(
            [
                *pfx, "parted", "---pretend-input-tty", dev_path,
                "resizepart", part_num, f"{new_end_b}B",
            ],
            "Failed to shrink partition entry",
            stdin_text="Yes\n",
        )
        reload_kernel_partition_table(disk)
        if fs in {"ext2", "ext3", "ext4"}:
            _run_fs_step([*pfx, "resize2fs", part_path], f"Failed final fit {fs}")
        else:
            _run_fs_step(
                [*pfx, "ntfsresize", "-f", "-P", part_path],
                "Failed final fit NTFS",
                stdin_text="y\n",
            )
    else:
        _run_fs_step(
            [*pfx, "parted", "-s", dev_path, "resizepart", part_num, f"{new_end_b}B"],
            "Failed to expand partition entry",
        )
        reload_kernel_partition_table(disk)
        if fs in {"ext2", "ext3", "ext4"}:
            chk = _run_sub([*pfx, "e2fsck", "-f", "-p", part_path], "e2fsck failed on expand")
            if chk.returncode not in (0, 1):
                raise DiskEngineError(
                    ERR_TOOL_FAILED,
                    f"e2fsck failed on expand: {(chk.stderr or chk.stdout).strip()}",
                )
            _run_fs_step([*pfx, "resize2fs", part_path], f"Failed to expand {fs}")
        else:
            _run_fs_step(
                [*pfx, "ntfsresize", "-f", "-P", part_path],
                "Failed to expand NTFS",
                stdin_text="y\n",
            )

    return f"Resized /dev/{partition} to {format_bytes(new_size_b)} ({size_int} MB)"


def move_and_resize_partition_task(
    disk: str, partition: str, new_start_b: int, new_size_mb: int
) -> str:
    """Safely relocate partition start offset via sfdisk --move-data and optionally resize."""
    validate_dev_name(disk)
    part_disk, part_num = split_part_name(partition)
    if part_disk != disk:
        raise DiskEngineError(
            ERR_PART_NOT_FOUND, f"/dev/{partition} does not belong to /dev/{disk}."
        )
    check_sudo_ready()
    guard_not_system_device(disk)
    guard_not_system_device(partition)

    start_b, _, curr_size_b, min_left, max_right = _get_part_geometry_bounds(disk, part_num)
    aligned_start = max(MIB, (int(new_start_b) // MIB) * MIB)
    target_size_b = int(new_size_mb) * MIB

    if abs(aligned_start - start_b) < MIB:
        return resize_partition_task(disk, partition, new_size_mb)

    if aligned_start < min_left:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Move target overlaps left neighbor partition.")
    if aligned_start + target_size_b - 1 > max_right:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Move/resize target exceeds right free space.")

    # If shrinking, shrink before moving so fewer blocks are shifted and right-moves fit.
    if target_size_b < curr_size_b - MIB:
        resize_partition_task(disk, partition, new_size_mb)

    unmount_device(partition)
    sec_size = _get_logical_sector_size(disk)
    target_sector = aligned_start // sec_size
    _run_fs_step(
        [
            *priv_prefix(), "sfdisk", "--move-data", "--move-use-fsync",
            "-N", part_num, f"/dev/{disk}",
        ],
        f"Failed to move partition /dev/{partition}",
        stdin_text=f"{target_sector},\n",
    )
    reload_kernel_partition_table(disk)

    # If growing, expand after relocation into newly available trailing space.
    if target_size_b > curr_size_b + MIB:
        resize_partition_task(disk, partition, new_size_mb)

    return (
        f"Moved /dev/{partition} to {format_bytes(aligned_start)} "
        f"(Size: {format_bytes(target_size_b)})"
    )
