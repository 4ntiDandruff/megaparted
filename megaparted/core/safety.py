"""Device validation, OS-disk protection, recursive unmount, and sudo readiness checks."""

from __future__ import annotations

import json
import re
import subprocess
from typing import Any

from megaparted.core.errors import (
    ERR_DEVICE_BUSY,
    ERR_INVALID_DEVICE,
    ERR_PRIVILEGE_REQUIRED,
    ERR_SYSTEM_DISK_LOCKED,
    DiskEngineError,
)

SYSTEM_MOUNTPOINTS: frozenset[str] = frozenset({"/", "/boot", "/boot/efi", "[SWAP]"})
DEV_NAME_RE = re.compile(r"\A[a-zA-Z0-9_-]+\Z")
PART_DIGIT_RE = re.compile(r"\A(.+\d)p([1-9]\d*)\Z")
PART_ALPHA_RE = re.compile(r"\A((?:sd|vd|hd|xvd)[a-z]+)([1-9]\d*)\Z")


def validate_dev_name(name: str) -> None:
    """Ensure block device basename contains only safe characters and no path traversal."""
    if not isinstance(name, str) or not name or "/" in name or ".." in name:
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Nama perangkat tidak valid: {name!r}")
    if not DEV_NAME_RE.match(name):
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Nama perangkat tidak valid: {name!r}")


def format_part_name(disk_name: str, part_num: str) -> str:
    """Build partition basename from disk basename and partition number."""
    validate_dev_name(disk_name)
    if not str(part_num).isdigit():
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Nomor partisi tidak valid: {part_num!r}")
    if disk_name[-1].isdigit():
        return f"{disk_name}p{part_num}"
    return f"{disk_name}{part_num}"


def split_part_name(partition: str) -> tuple[str, str]:
    """Split partition basename into (disk_name, part_num); reject whole disks."""
    validate_dev_name(partition)
    match_digit = PART_DIGIT_RE.match(partition)
    if match_digit:
        return match_digit.group(1), match_digit.group(2)
    match_alpha = PART_ALPHA_RE.match(partition)
    if match_alpha:
        return match_alpha.group(1), match_alpha.group(2)
    raise DiskEngineError(
        ERR_INVALID_DEVICE,
        f"Format nama partisi tidak valid (bukan partisi): {partition}",
    )


def sanitize_label(label: str, fs_type: str) -> str:
    """Sanitize and truncate volume label according to target filesystem limits."""
    raw = re.sub(r"[^a-zA-Z0-9_-]", "", label or "")
    fs = (fs_type or "").lower()
    if fs in {"fat32", "vfat"}:
        return raw[:11].upper()
    if fs in {"ext2", "ext3", "ext4"}:
        return raw[:16]
    if fs in {"ntfs", "exfat"}:
        return raw[:32]
    return raw[:16]


def check_sudo_ready() -> None:
    """Verify non-interactive sudo works without blocking on a password prompt."""
    res = subprocess.run(["sudo", "-n", "true"], capture_output=True, text=True)
    if res.returncode != 0:
        raise DiskEngineError(
            ERR_PRIVILEGE_REQUIRED,
            "Akses sudo non-interaktif tidak tersedia. Pastikan sudoers NOPASSWD aktif.",
        )


def has_system_mount(item: dict[str, Any]) -> bool:
    """Return True if a block device node or any nested child hosts a critical OS mountpoint."""
    if any(mp in SYSTEM_MOUNTPOINTS for mp in (item.get("mountpoints") or [])):
        return True
    return any(has_system_mount(child) for child in (item.get("children") or []))


def is_system_device(dev_name: str) -> bool:
    """Return True if device or its parent physical disk hosts an active OS mountpoint."""
    validate_dev_name(dev_name)
    target = dev_name

    pk_res = subprocess.run(
        ["lsblk", "-dno", "PKNAME", f"/dev/{dev_name}"],
        capture_output=True,
        text=True,
    )
    if pk_res.returncode == 0 and pk_res.stdout.strip():
        parent_name = pk_res.stdout.strip().splitlines()[0].strip()
        if DEV_NAME_RE.match(parent_name):
            target = parent_name

    res = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,MOUNTPOINTS", f"/dev/{target}"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return False
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return False
    return any(has_system_mount(blk) for blk in data.get("blockdevices", []))


def guard_not_system_device(dev_name: str) -> None:
    """Raise ERR_SYSTEM_DISK_LOCKED if target belongs to the active OS disk."""
    validate_dev_name(dev_name)
    if is_system_device(dev_name):
        raise DiskEngineError(
            ERR_SYSTEM_DISK_LOCKED,
            f"DILARANG: Perangkat /dev/{dev_name} berada pada disk sistem OS aktif.",
        )


def unmount_device(dev_name: str) -> None:
    """Recursively unmount all mounted targets under dev_name, deepest mountpoint first."""
    validate_dev_name(dev_name)
    res = subprocess.run(
        ["lsblk", "-rn", "-o", "PATH,MOUNTPOINT", f"/dev/{dev_name}"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return

    mountpoints: list[str] = []
    for line in res.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) < 2:
            continue
        mp = parts[1].strip()
        if not mp:
            continue
        if mp in SYSTEM_MOUNTPOINTS:
            raise DiskEngineError(
                ERR_SYSTEM_DISK_LOCKED,
                f"DILARANG: Tidak boleh unmount mountpoint sistem {mp}.",
            )
        if mp not in mountpoints:
            mountpoints.append(mp)

    mountpoints.sort(key=lambda p: (p.count("/"), len(p)), reverse=True)
    for mp in mountpoints:
        umount_res = subprocess.run(["sudo", "-n", "umount", mp], capture_output=True, text=True)
        if umount_res.returncode != 0:
            err_msg = (umount_res.stderr or umount_res.stdout).strip()
            raise DiskEngineError(ERR_DEVICE_BUSY, f"Gagal unmount {mp}: {err_msg}")


def reload_kernel_partition_table(disk: str) -> None:
    """Notify kernel and wait for udev device nodes to settle after partition edits."""
    validate_dev_name(disk)
    dev_path = f"/dev/{disk}"
    subprocess.run(["sudo", "-n", "partprobe", dev_path], capture_output=True, text=True)
    subprocess.run(
        ["sudo", "-n", "udevadm", "settle", "--timeout=4"],
        capture_output=True,
        text=True,
    )
