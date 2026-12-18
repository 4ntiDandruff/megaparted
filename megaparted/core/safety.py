"""Device validation, OS-disk protection, recursive unmount, and privilege checks."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any

from megaparted.core.errors import (
    ERR_DEVICE_BUSY,
    ERR_INVALID_DEVICE,
    ERR_PRIVILEGE_REQUIRED,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_TOOL_FAILED,
    DiskEngineError,
)

SYSTEM_MOUNTPOINTS: frozenset[str] = frozenset({"/", "/boot", "/boot/efi", "[SWAP]"})
DEV_NAME_RE = re.compile(r"\A[a-zA-Z0-9_-]+\Z")
PART_DIGIT_RE = re.compile(r"\A(.+\d)p([1-9]\d*)\Z")
PART_ALPHA_RE = re.compile(r"\A((?:sd|vd|hd|xvd)[a-z]+)([1-9]\d*)\Z")


def is_root() -> bool:
    """Return True when the current process already runs with effective UID 0."""
    return os.geteuid() == 0


def priv_prefix() -> list[str]:
    """Return command elevation prefix: empty if already root, else non-interactive sudo."""
    return [] if is_root() else ["sudo", "-n"]


def build_pkexec_relaunch_argv() -> list[str]:
    """Build pkexec command preserving X11/Wayland display vars to relaunch MegaParted as root."""
    argv = ["pkexec", "env"]
    for key in (
        "DISPLAY",
        "XAUTHORITY",
        "WAYLAND_DISPLAY",
        "XDG_RUNTIME_DIR",
        "QT_QPA_PLATFORM",
        "DBUS_SESSION_BUS_ADDRESS",
    ):
        val = os.environ.get(key)
        if val:
            argv.append(f"{key}={val}")
    argv.extend([sys.executable, "-m", "megaparted"])
    return argv


def _safe_run(argv: list[str], tool_desc: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(argv, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(
            ERR_TOOL_FAILED, f"Failed to execute {tool_desc}: {exc}"
        ) from exc


def validate_dev_name(name: str) -> None:
    """Ensure block device basename contains only safe characters and no path traversal."""
    if not isinstance(name, str) or not name or "/" in name or ".." in name:
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Invalid device name: {name!r}")
    if not DEV_NAME_RE.match(name):
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Invalid device name: {name!r}")


def format_part_name(disk_name: str, part_num: str) -> str:
    """Build partition basename from disk basename and partition number."""
    validate_dev_name(disk_name)
    if not str(part_num).isdigit():
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Invalid partition number: {part_num!r}")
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
        f"Invalid partition name (not a partition): {partition}",
    )


def sanitize_label(label: str, fs_type: str) -> str:
    """Sanitize and truncate volume label according to target filesystem limits."""
    raw = re.sub(r"[^a-zA-Z0-9_-]", "", label or "")
    fs = (fs_type or "").lower()
    if fs in {"fat32", "vfat"}:
        return raw[:11].upper()
    if fs in {"ext2", "ext3", "ext4", "linux-swap", "swap"}:
        return raw[:15 if "swap" in fs else 16]
    if fs in {"ntfs", "exfat"}:
        return raw[:32]
    if fs == "btrfs":
        return raw[:64]
    return raw[:16]


def check_sudo_ready() -> None:
    """Verify root or non-interactive sudo works without blocking on a password prompt."""
    if is_root():
        return
    res = _safe_run(["sudo", "-n", "true"], "sudo")
    if res.returncode != 0:
        raise DiskEngineError(
            ERR_PRIVILEGE_REQUIRED,
            "Root privilege required (NOPASSWD sudo unavailable). Use Relaunch as Root (pkexec).",
        )


def has_system_mount(item: dict[str, Any]) -> bool:
    """Return True if a block device node or any nested child hosts a critical OS mountpoint."""
    if any(mp in SYSTEM_MOUNTPOINTS for mp in (item.get("mountpoints") or [])):
        return True
    return any(has_system_mount(child) for child in (item.get("children") or []))


def _collect_mountpoints(item: dict[str, Any], out: list[str]) -> None:
    for mp in item.get("mountpoints") or []:
        if isinstance(mp, str) and mp and mp not in out:
            out.append(mp)
    for child in item.get("children") or []:
        _collect_mountpoints(child, out)


def is_system_device(dev_name: str) -> bool:
    """Return True if device or its parent physical disk hosts an active OS mountpoint.

    Fails closed (raises ERR_TOOL_FAILED) if lsblk cannot verify device mountpoints.
    """
    validate_dev_name(dev_name)
    target = dev_name

    pk_res = _safe_run(["lsblk", "-dno", "PKNAME", f"/dev/{dev_name}"], "lsblk")
    if pk_res.returncode == 0 and pk_res.stdout.strip():
        parent_name = pk_res.stdout.strip().splitlines()[0].strip()
        if DEV_NAME_RE.match(parent_name):
            target = parent_name

    res = _safe_run(["lsblk", "-J", "-o", "NAME,MOUNTPOINTS", f"/dev/{target}"], "lsblk")
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise DiskEngineError(
            ERR_TOOL_FAILED,
            f"Failed to verify OS status for /dev/{target}: {detail}",
        )
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError as exc:
        raise DiskEngineError(
            ERR_TOOL_FAILED,
            f"Invalid lsblk JSON output for /dev/{target}.",
        ) from exc
    return any(has_system_mount(dev) for dev in data.get("blockdevices", []))


def guard_not_system_device(dev_name: str) -> None:
    """Block any write operation targeting an active OS disk or its partitions."""
    if is_system_device(dev_name):
        raise DiskEngineError(
            ERR_SYSTEM_DISK_LOCKED,
            f"Device /dev/{dev_name} belongs to the active OS disk and is write-locked.",
        )


def _list_device_mounts(dev_name: str) -> list[str]:
    res = _safe_run(["lsblk", "-J", "-o", "PATH,MOUNTPOINTS", f"/dev/{dev_name}"], "lsblk")
    if res.returncode != 0:
        return []
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return []
    mounts: list[str] = []
    for dev in data.get("blockdevices", []):
        _collect_mountpoints(dev, mounts)
    return mounts


def unmount_device(dev_name: str) -> None:
    """Safely unmount every active mountpoint/swap on a device or its children."""
    validate_dev_name(dev_name)
    guard_not_system_device(dev_name)

    mounts = _list_device_mounts(dev_name)
    pfx = priv_prefix()
    for mp in sorted(mounts, key=len, reverse=True):
        if mp == "[SWAP]":
            sw = _safe_run([*pfx, "swapoff", f"/dev/{dev_name}"], "swapoff")
            if sw.returncode != 0:
                detail = (sw.stderr or sw.stdout).strip()
                raise DiskEngineError(
                    ERR_DEVICE_BUSY, f"Failed to disable swap /dev/{dev_name}: {detail}"
                )
            continue
        um = _safe_run([*pfx, "umount", mp], "umount")
        if um.returncode != 0:
            detail = (um.stderr or um.stdout).strip()
            raise DiskEngineError(ERR_DEVICE_BUSY, f"Failed to unmount {mp}: {detail}")

    still_mounted = _list_device_mounts(dev_name)
    if still_mounted:
        raise DiskEngineError(
            ERR_DEVICE_BUSY,
            f"Device /dev/{dev_name} is still mounted at {', '.join(still_mounted)}.",
        )


def reload_kernel_partition_table(disk_name: str) -> None:
    """Trigger kernel partition table re-read and wait for udev device nodes to settle."""
    validate_dev_name(disk_name)
    pfx = priv_prefix()
    _safe_run([*pfx, "partprobe", f"/dev/{disk_name}"], "partprobe")
    _safe_run([*pfx, "partx", "-u", f"/dev/{disk_name}"], "partx")
    _safe_run([*pfx, "udevadm", "settle"], "udevadm")
