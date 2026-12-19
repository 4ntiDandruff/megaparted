"""Native Linux engines for AOMEI 12-item Advanced > partition & disk maintenance actions."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from megaparted.core.errors import (
    ERR_OUT_OF_BOUNDS,
    ERR_TOOL_FAILED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.ops_wipe import CRITICAL_EXACT_ROOTS, CRITICAL_SYSTEM_PREFIXES
from megaparted.core.safety import (
    guard_not_system_device,
    priv_prefix,
    split_part_name,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.tool_caps import find_tool

_MBR_HEX_RE = re.compile(r"^(?:0x)?([0-9a-fA-F]{1,2})$")
_GPT_CODE_RE = re.compile(r"^[0-9a-fA-F]{4}$")
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_SERIAL8_RE = re.compile(r"^[0-9a-fA-F]{8}$")
_BLOCKED_MOUNT_ROOTS = frozenset(
    {"/", "/boot", "/boot/efi", "/etc", "/usr", "/bin", "/sbin", "/lib", "/proc", "/sys", "/dev"}
)


def _run_checked(cmd: list[str], err_prefix: str) -> str:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"{err_prefix}: {exc}") from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip()
        raise DiskEngineError(ERR_TOOL_FAILED, f"{err_prefix}: {detail}")
    return (res.stdout or "").strip()


def change_part_type_id(
    disk: str, part: str, type_code: str, pttype: str = "gpt"
) -> str:
    """Change GPT partition type code/GUID (sgdisk) or MBR hex type ID (sfdisk)."""
    validate_dev_name(disk)
    d_name, pnum = split_part_name(part)
    if d_name != disk:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Partition {part} does not belong to {disk}.")
    guard_not_system_device(disk)

    code = type_code.strip()
    pt = pttype.strip().lower()
    if pt in {"dos", "msdos", "mbr"}:
        m = _MBR_HEX_RE.match(code)
        if not m:
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Invalid MBR hex type ID: {type_code}")
        hex_code = m.group(1).zfill(2).lower()
        cmd = [*priv_prefix(), "sfdisk", "--part-type", f"/dev/{disk}", str(pnum), hex_code]
        _run_checked(cmd, "sfdisk --part-type failed")
        return f"Changed /dev/{part} MBR type ID to 0x{hex_code.upper()}."

    if not (_GPT_CODE_RE.match(code) or _UUID_RE.match(code)):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Invalid GPT type code or GUID: {type_code}")
    cmd = [*priv_prefix(), "sgdisk", "-t", f"{pnum}:{code}", f"/dev/{disk}"]
    _run_checked(cmd, "sgdisk -t failed")
    return f"Changed /dev/{part} GPT type code to {code}."


def change_part_serial_uuid(
    part: str, fstype: str, new_id: str | None = None
) -> str:
    """Change filesystem UUID (ext2-4/btrfs/swap) or 8-hex volume serial (ntfs/fat32)."""
    disk, _ = split_part_name(part)
    guard_not_system_device(disk)
    fs = (fstype or "").strip().lower()
    raw = (new_id or "random").strip()

    if fs in {"ext2", "ext3", "ext4"}:
        if raw.lower() != "random" and not _UUID_RE.match(raw):
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Invalid UUID format: {raw}")
        val = "random" if raw.lower() == "random" else raw
        _run_checked([*priv_prefix(), "tune2fs", "-U", val, f"/dev/{part}"], "tune2fs -U failed")
        return f"Updated {fs.upper()} UUID on /dev/{part}."

    if fs == "btrfs":
        if raw.lower() == "random":
            cmd = [*priv_prefix(), "btrfstune", "-u", f"/dev/{part}"]
        elif _UUID_RE.match(raw):
            cmd = [*priv_prefix(), "btrfstune", "-U", raw, f"/dev/{part}"]
        else:
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Invalid Btrfs UUID: {raw}")
        _run_checked(cmd, "btrfstune failed")
        return f"Updated BTRFS UUID on /dev/{part}."

    if fs == "ntfs":
        if raw.lower() == "random":
            cmd = [*priv_prefix(), "ntfslabel", "--new-serial", f"/dev/{part}"]
        elif _SERIAL8_RE.match(raw):
            cmd = [*priv_prefix(), "ntfslabel", f"--new-serial={raw.upper()}", f"/dev/{part}"]
        else:
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"NTFS serial must be 8 hex chars: {raw}")
        _run_checked(cmd, "ntfslabel --new-serial failed")
        return f"Updated NTFS serial number on /dev/{part}."

    if fs in {"fat32", "vfat", "fat16"}:
        if raw.lower() == "random":
            raw = os.urandom(4).hex().upper()
        if not _SERIAL8_RE.match(raw):
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"FAT serial must be 8 hex chars: {raw}")
        _run_checked(
            [*priv_prefix(), "mlabel", "-N", raw.upper(), "-i", f"/dev/{part}", "::"],
            "mlabel -N failed",
        )
        return f"Updated FAT volume serial on /dev/{part} to {raw.upper()}."

    if "swap" in fs:
        if raw.lower() != "random" and not _UUID_RE.match(raw):
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Invalid swap UUID: {raw}")
        if raw.lower() == "random":
            import uuid
            raw = str(uuid.uuid4())
        _run_checked([*priv_prefix(), "swaplabel", "-U", raw, f"/dev/{part}"], "swaplabel failed")
        return f"Updated Linux Swap UUID on /dev/{part}."

    raise DiskEngineError(
        ERR_UNSUPPORTED_FS, f"UUID/Serial change not supported for {fs or 'RAW'}."
    )


def set_part_hidden(disk: str, part: str, hidden: bool) -> str:
    """Hide or unhide a partition using parted's hidden flag."""
    validate_dev_name(disk)
    d_name, pnum = split_part_name(part)
    if d_name != disk:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Partition {part} does not belong to {disk}.")
    guard_not_system_device(disk)
    state = "on" if hidden else "off"
    _run_checked(
        [*priv_prefix(), "parted", "-s", f"/dev/{disk}", "set", str(pnum), "hidden", state],
        "parted set hidden failed",
    )
    return f"{'Hidden' if hidden else 'Unhidden'} /dev/{part}."


def set_part_active(disk: str, part: str) -> str:
    """Mark a partition as active/bootable via parted boot flag."""
    validate_dev_name(disk)
    d_name, pnum = split_part_name(part)
    if d_name != disk:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Partition {part} does not belong to {disk}.")
    guard_not_system_device(disk)
    _run_checked(
        [*priv_prefix(), "parted", "-s", f"/dev/{disk}", "set", str(pnum), "boot", "on"],
        "parted set boot failed",
    )
    return f"Marked /dev/{part} as Active (boot)."


def defrag_partition(part: str, fstype: str, mountpoint: str = "") -> str:
    """Defragment ext4 (e4defrag) or btrfs (btrfs filesystem defragment) partition."""
    split_part_name(part)
    fs = (fstype or "").strip().lower()
    target = mountpoint.strip() or f"/dev/{part}"
    if fs == "ext4":
        out = _run_checked([*priv_prefix(), "e4defrag", target], "e4defrag failed")
        return out or f"Defragmented EXT4 target {target}."
    if fs == "btrfs":
        if not mountpoint.strip():
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, "BTRFS partition must be mounted to defrag.")
        out = _run_checked(
            [*priv_prefix(), "btrfs", "filesystem", "defragment", "-r", mountpoint.strip()],
            "btrfs defragment failed",
        )
        return out or f"Defragmented BTRFS mount {mountpoint}."
    raise DiskEngineError(
        ERR_UNSUPPORTED_FS, f"Online defragmentation is supported on EXT4 and BTRFS (not {fs})."
    )


def check_partition_alignment(part: PartitionInfo) -> dict[str, object]:
    """Return 4K (4096 B) and 1 MiB (2048 sectors) physical sector alignment report."""
    aligned_4k = (part.start_b % 4096) == 0
    aligned_1m = (part.start_b % (1024 * 1024)) == 0
    return {
        "partition": part.name,
        "start_bytes": part.start_b,
        "start_sector": part.start_b // 512,
        "aligned_4k": aligned_4k,
        "aligned_1m": aligned_1m,
        "offset_mod_4k": part.start_b % 4096,
        "status": "4K Aligned (Optimal)" if aligned_4k else "Unaligned (Performance Risk)",
    }


def mount_or_unmount_part(part: str, mountpoint: str | None) -> str:
    """Mount a partition to a safe directory or cleanly unmount it."""
    disk, _ = split_part_name(part)
    if mountpoint is None:
        guard_not_system_device(disk)
        unmount_device(part)
        return f"Unmounted /dev/{part}."

    raw_mp = mountpoint.strip()
    if not raw_mp or not raw_mp.startswith("/") or ".." in Path(raw_mp).parts:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Mountpoint must be an absolute path: {raw_mp!r}")
    mp = str(Path(raw_mp).resolve())
    if mp in _BLOCKED_MOUNT_ROOTS or mp in CRITICAL_EXACT_ROOTS or any(
        mp == pref or mp.startswith(pref + "/") for pref in CRITICAL_SYSTEM_PREFIXES
    ):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Refusing critical mountpoint path: {mp}")
    _run_checked([*priv_prefix(), "mkdir", "-p", mp], "mkdir mountpoint failed")
    _run_checked([*priv_prefix(), "mount", f"/dev/{part}", mp], "mount failed")
    return f"Mounted /dev/{part} at {mp}."


def rebuild_mbr_info(disk: DiskInfo) -> dict[str, str]:
    """Inspect disk MBR/GPT bootloader status and return safe rebuild diagnostics."""
    pt = (disk.pttype or "none").lower()
    has_ms_sys = bool(find_tool("ms-sys"))
    has_grub = bool(find_tool("grub-install"))
    return {
        "disk": disk.name,
        "table": pt.upper(),
        "os_locked": "Yes (Read-Only)" if disk.is_system else "No",
        "ms_sys": "Available" if has_ms_sys else "Not installed",
        "grub_install": "Available" if has_grub else "Not installed",
        "recommendation": (
            "GPT disk uses UEFI boot entries (use UEFI Boot Manager / Boot Repair)."
            if pt == "gpt"
            else "Use Boot Repair or grub-install to restore MBR boot code safely."
        ),
    }
