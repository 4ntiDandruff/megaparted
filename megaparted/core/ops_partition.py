"""Destructive partition-table and filesystem mutation tasks (strictly non-OS disks)."""

from __future__ import annotations

import json
import subprocess

from megaparted.core.errors import (
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_TOOL_FAILED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.safety import (
    check_sudo_ready,
    guard_not_system_device,
    priv_prefix,
    reload_kernel_partition_table,
    sanitize_label,
    split_part_name,
    unmount_device,
    validate_dev_name,
)

MIB = 1024 * 1024
MIN_CREATE_MB: dict[str, int] = {
    "fat32": 36, "vfat": 36, "exfat": 20, "ntfs": 20, "ext4": 20, "btrfs": 128, "linux-swap": 16,
}
VALID_INIT_PTTYPES: frozenset[str] = frozenset({"gpt", "msdos", "none"})
VALID_CREATE_PTTYPES: frozenset[str] = frozenset({"gpt", "msdos", "dos"})


def _run_checked(argv: list[str], fail_msg: str) -> subprocess.CompletedProcess[str]:
    try:
        res = subprocess.run(argv, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {exc}") from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {detail}")
    return res


def _list_disk_partitions(disk: str) -> set[str]:
    res = _run_checked(
        ["lsblk", "-J", "-o", "NAME,TYPE", f"/dev/{disk}"],
        f"Failed to read partition list for /dev/{disk}",
    )
    try:
        devs = json.loads(res.stdout).get("blockdevices", [])
    except json.JSONDecodeError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Invalid lsblk JSON: {exc}") from exc
    parts: set[str] = set()
    for dev in devs:
        for ch in dev.get("children") or []:
            if ch.get("type") == "part" and ch.get("name"):
                parts.add(str(ch["name"]))
    return parts


def _get_disk_pttype(disk: str) -> str:
    res = _run_checked(
        ["lsblk", "-dno", "PTTYPE", f"/dev/{disk}"],
        f"Failed to inspect partition table of /dev/{disk}",
    )
    return res.stdout.strip().lower()


def _build_format_cmd(dev_path: str, fs: str, clean_label: str) -> list[str]:
    pfx = priv_prefix()
    if fs in {"fat32", "vfat"}:
        cmd = [*pfx, "mkfs.vfat", "-F", "32"]
        if clean_label:
            cmd.extend(["-n", clean_label])
        return [*cmd, dev_path]
    if fs == "exfat":
        cmd = [*pfx, "mkfs.exfat"]
        if clean_label:
            cmd.extend(["-n", clean_label])
        return [*cmd, dev_path]
    if fs == "ntfs":
        cmd = [*pfx, "mkfs.ntfs", "-Q", "-F"]
        if clean_label:
            cmd.extend(["-L", clean_label])
        return [*cmd, dev_path]
    if fs in {"ext2", "ext3", "ext4"}:
        cmd = [*pfx, f"mkfs.{fs}", "-F"]
        if clean_label:
            cmd.extend(["-L", clean_label])
        return [*cmd, dev_path]
    if fs == "btrfs":
        cmd = [*pfx, "mkfs.btrfs", "-f"]
        if clean_label:
            cmd.extend(["-L", clean_label])
        return [*cmd, dev_path]
    if fs in {"linux-swap", "swap"}:
        cmd = [*pfx, "mkswap"]
        if clean_label:
            cmd.extend(["-L", clean_label])
        return [*cmd, dev_path]
    raise DiskEngineError(ERR_UNSUPPORTED_FS, f"Filesystem {fs} is not supported for format.")


def format_partition_task(partition: str, fs_type: str, label: str = "") -> str:
    """Unmount, wipe signatures, format a non-OS partition, and refresh kernel table."""
    validate_dev_name(partition)
    check_sudo_ready()
    guard_not_system_device(partition)

    fs = (fs_type or "").lower()
    clean_label = sanitize_label(label, fs)
    dev_path = f"/dev/{partition}"
    cmd = _build_format_cmd(dev_path, fs, clean_label)

    unmount_device(partition)
    _run_checked([*priv_prefix(), "wipefs", "-a", dev_path], f"Failed to wipe {dev_path}")
    _run_checked(cmd, f"Failed to format {dev_path} to {fs.upper()}")

    disk, _ = split_part_name(partition)
    reload_kernel_partition_table(disk)
    return f"Formatted /dev/{partition} as {fs.upper()} (Label: '{clean_label or '-'}')"


def wipe_and_init_table(disk: str, pttype: str, zero_fill: bool = False) -> str:
    """Wipe all signatures/partitions on a non-OS disk and initialize GPT, MBR, or Raw."""
    validate_dev_name(disk)
    check_sudo_ready()
    guard_not_system_device(disk)

    pt = (pttype or "").lower()
    if pt not in VALID_INIT_PTTYPES:
        raise DiskEngineError(
            ERR_INVALID_PTTYPE, f"Unsupported partition table type: {pttype!r}."
        )

    unmount_device(disk)
    dev_path = f"/dev/{disk}"
    pfx = priv_prefix()
    _run_checked([*pfx, "wipefs", "-a", dev_path], f"Failed to wipe signatures on {dev_path}")
    if zero_fill:
        _run_checked(
            [*pfx, "dd", "if=/dev/zero", f"of={dev_path}", "bs=1M", "count=10", "status=none"],
            f"Failed to zero-fill first 10 MiB on {dev_path}",
        )
    if pt != "none":
        _run_checked(
            [*pfx, "parted", "-s", dev_path, "mklabel", pt],
            f"Failed to initialize {pt.upper()} partition table on {dev_path}",
        )
    reload_kernel_partition_table(disk)
    if pt == "none":
        return f"Wiped /dev/{disk} completely (raw uninitialized disk)"
    return f"Initialized /dev/{disk} with {pt.upper()} partition table"


def change_label_task(partition: str, fs_type: str, new_label: str) -> str:
    """Unmount partition, update volume label across supported filesystems, and refresh udev."""
    validate_dev_name(partition)
    check_sudo_ready()
    guard_not_system_device(partition)

    fs = (fs_type or "").lower()
    clean = sanitize_label(new_label, fs)
    dev_path = f"/dev/{partition}"
    pfx = priv_prefix()
    if fs in {"fat32", "vfat"}:
        cmd = [*pfx, "fatlabel", dev_path, clean] if clean else [*pfx, "fatlabel", "-r", dev_path]
    elif fs == "exfat":
        cmd = [*pfx, "exfatlabel", dev_path, clean]
    elif fs == "ntfs":
        cmd = [*pfx, "ntfslabel", dev_path, clean]
    elif fs in {"ext2", "ext3", "ext4"}:
        cmd = [*pfx, "e2label", dev_path, clean]
    elif fs == "btrfs":
        cmd = [*pfx, "btrfs", "filesystem", "label", dev_path, clean]
    elif fs in {"linux-swap", "swap"}:
        cmd = [*pfx, "swaplabel", "-L", clean, dev_path]
    else:
        raise DiskEngineError(
            ERR_UNSUPPORTED_FS, f"Change label not supported for filesystem {fs_type}."
        )

    unmount_device(partition)
    _run_checked(cmd, f"Failed to change label on /dev/{partition}")
    disk, _ = split_part_name(partition)
    reload_kernel_partition_table(disk)
    return f"Changed label of /dev/{partition} to '{clean or '-'}'"


def delete_partition_task(partition: str) -> str:
    """Unmount and remove a partition entry from its parent disk."""
    disk, part_num = split_part_name(partition)
    check_sudo_ready()
    guard_not_system_device(partition)
    unmount_device(partition)

    _run_checked(
        [*priv_prefix(), "parted", "-s", f"/dev/{disk}", "rm", part_num],
        f"Failed to delete partition /dev/{partition}",
    )
    reload_kernel_partition_table(disk)
    return f"Deleted partition /dev/{partition}"


def create_partition_and_identify(
    disk: str, start_b: int, size_mb: int, fs_type: str,
    label: str = "", max_end_b: int | None = None,
) -> tuple[str, str]:
    """Create and format a byte-aligned partition, returning (new_part_name, message)."""
    validate_dev_name(disk)
    check_sudo_ready()
    guard_not_system_device(disk)

    fs = (fs_type or "").lower()
    if fs not in MIN_CREATE_MB:
        raise DiskEngineError(ERR_UNSUPPORTED_FS, f"Filesystem {fs_type} is not supported.")

    pttype = _get_disk_pttype(disk)
    if pttype not in VALID_CREATE_PTTYPES:
        raise DiskEngineError(
            ERR_INVALID_PTTYPE, f"Disk /dev/{disk} has no valid GPT/MBR partition table."
        )

    start_int = int(start_b)
    if start_int < 0:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Partition start offset cannot be negative.")

    size_int = int(size_mb)
    if size_int < MIN_CREATE_MB[fs]:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS, f"Minimum size for {fs.upper()} is {MIN_CREATE_MB[fs]} MB."
        )

    before_parts = _list_disk_partitions(disk)
    if pttype in {"msdos", "dos"} and len(before_parts) >= 4:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS, "MBR partition table supports at most 4 primary partitions."
        )
    safe_start_b = max(MIB, start_int)
    target_end_b = safe_start_b + (size_int * MIB) - 1
    if max_end_b is not None:
        if target_end_b > int(max_end_b) + MIB:
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Requested size exceeds available free space.")
        target_end_b = min(target_end_b, int(max_end_b))
    actual_bytes = target_end_b - safe_start_b + 1
    if actual_bytes < MIN_CREATE_MB[fs] * MIB:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Effective space ({actual_bytes // MIB} MB) below {fs.upper()} minimum.",
        )

    parted_fs = "fat32" if fs in {"fat32", "vfat"} else (
        "ntfs" if fs == "exfat" else ("linux-swap" if "swap" in fs else fs)
    )
    clean_label = sanitize_label(label, fs)
    first_arg = "primary" if pttype in {"msdos", "dos"} else (clean_label or "data")

    cmd = [
        *priv_prefix(), "parted", "-s", f"/dev/{disk}", "mkpart",
        first_arg, parted_fs, f"{safe_start_b}B", f"{target_end_b}B",
    ]
    _run_checked(cmd, f"Failed to create partition on /dev/{disk}")
    reload_kernel_partition_table(disk)

    diff_parts = sorted(_list_disk_partitions(disk) - before_parts)
    if len(diff_parts) != 1:
        raise DiskEngineError(
            ERR_PART_NOT_FOUND,
            f"Failed to uniquely identify new partition on /dev/{disk} (diff={diff_parts}).",
        )
    new_part = diff_parts[0]
    format_partition_task(new_part, fs, label)
    return new_part, f"Created /dev/{new_part} ({fs.upper()}) on /dev/{disk}"


def create_partition_task(
    disk: str, start_b: int, size_mb: int, fs_type: str,
    label: str = "", max_end_b: int | None = None,
) -> str:
    """Create and format a byte-aligned partition, returning summary message."""
    _, msg = create_partition_and_identify(disk, start_b, size_mb, fs_type, label, max_end_b)
    return msg
