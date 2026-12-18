"""Partition table initialization, creation, formatting, labeling, and deletion ops."""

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
    reload_kernel_partition_table,
    sanitize_label,
    split_part_name,
    unmount_device,
    validate_dev_name,
)

MIB = 1024 * 1024
VALID_WIPE_PTTYPES: frozenset[str] = frozenset({"gpt", "msdos", "none"})
VALID_CREATE_PTTYPES: frozenset[str] = frozenset({"gpt", "msdos", "dos"})
MIN_CREATE_MB = {
    "fat32": 36,
    "vfat": 36,
    "exfat": 20,
    "ntfs": 20,
    "ext4": 20,
    "ext3": 20,
    "ext2": 20,
}


def _run_checked(argv: list[str], fail_prefix: str) -> subprocess.CompletedProcess[str]:
    try:
        res = subprocess.run(argv, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_prefix}: {exc}") from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_prefix}: {detail}")
    return res


def _get_disk_pttype(disk: str) -> str | None:
    try:
        res = subprocess.run(
            ["lsblk", "-dno", "PTTYPE", f"/dev/{disk}"],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Gagal membaca tabel partisi: {exc}") from exc
    if res.returncode != 0:
        return None
    raw = res.stdout.strip().splitlines()
    return raw[0].strip().lower() if raw and raw[0].strip() else None


def _list_disk_partitions(disk: str) -> set[str]:
    res = _run_checked(["lsblk", "-J", "-o", "NAME,TYPE", f"/dev/{disk}"], "Gagal membaca partisi")
    try:
        blocks = json.loads(res.stdout).get("blockdevices", [])
    except json.JSONDecodeError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Output lsblk tidak valid: {exc}") from exc
    if not blocks:
        return set()
    return {
        c["name"] for c in blocks[0].get("children", []) if c.get("type") == "part"
    }


def format_partition_task(partition: str, fs_type: str, label: str = "") -> str:
    """Wipe old FS signatures and format a partition to fat32, exfat, ntfs, or ext2/3/4."""
    validate_dev_name(partition)
    check_sudo_ready()
    guard_not_system_device(partition)

    fs = (fs_type or "").lower()
    if fs not in MIN_CREATE_MB:
        raise DiskEngineError(ERR_UNSUPPORTED_FS, f"Sistem berkas {fs_type} tidak didukung.")

    unmount_device(partition)
    dev_path = f"/dev/{partition}"
    _run_checked(["sudo", "-n", "wipefs", "-a", dev_path], f"wipefs gagal pada /dev/{partition}")

    clean_label = sanitize_label(label, fs)
    if fs in {"fat32", "vfat"}:
        cmd = ["sudo", "-n", "mkfs.vfat", "-F", "32"]
        if clean_label:
            cmd.extend(["-n", clean_label])
    elif fs == "exfat":
        cmd = ["sudo", "-n", "mkfs.exfat"]
        if clean_label:
            cmd.extend(["-n", clean_label])
    elif fs == "ntfs":
        cmd = ["sudo", "-n", "mkfs.ntfs", "-f"]
        if clean_label:
            cmd.extend(["-L", clean_label])
    else:
        cmd = ["sudo", "-n", f"mkfs.{fs}", "-F"]
        if clean_label:
            cmd.extend(["-L", clean_label])
    cmd.append(dev_path)

    _run_checked(cmd, f"Format gagal ({fs.upper()})")
    disk, _ = split_part_name(partition)
    reload_kernel_partition_table(disk)
    return f"Sukses format /dev/{partition} ke {fs.upper()} (Label: {clean_label or '-'})"


def wipe_and_init_table(disk: str, pttype: str = "gpt", zero_fill: bool = False) -> str:
    """Wipe signatures on a disk and optionally initialize a fresh GPT or MBR table."""
    validate_dev_name(disk)
    pt = (pttype or "").lower()
    if pt not in VALID_WIPE_PTTYPES:
        raise DiskEngineError(
            ERR_INVALID_PTTYPE,
            f"Tipe tabel partisi tidak valid: {pttype} (harus gpt, msdos, atau none).",
        )
    check_sudo_ready()
    guard_not_system_device(disk)
    unmount_device(disk)

    dev_path = f"/dev/{disk}"
    _run_checked(["sudo", "-n", "wipefs", "-a", dev_path], f"wipefs gagal pada /dev/{disk}")
    if zero_fill:
        _run_checked(
            [
                "sudo", "-n", "dd", "if=/dev/zero", f"of={dev_path}",
                "bs=1M", "count=10", "status=none",
            ],
            f"Zero-fill gagal pada /dev/{disk}",
        )
    if pt != "none":
        _run_checked(
            ["sudo", "-n", "parted", "-s", dev_path, "mklabel", pt],
            f"Gagal membuat tabel partisi {pt.upper()}",
        )
    reload_kernel_partition_table(disk)
    if pt == "none":
        return f"Disk /dev/{disk} dibersihkan total (tanpa tabel partisi)"
    return f"Disk /dev/{disk} berhasil diinisialisasi ke {pt.upper()}"


def change_label_task(partition: str, fs_type: str, new_label: str) -> str:
    """Unmount partition, update volume label across FAT32/exFAT/NTFS/EXT, and refresh udev."""
    validate_dev_name(partition)
    check_sudo_ready()
    guard_not_system_device(partition)

    fs = (fs_type or "").lower()
    clean = sanitize_label(new_label, fs)
    dev_path = f"/dev/{partition}"
    if fs in {"fat32", "vfat"}:
        cmd = (
            ["sudo", "-n", "fatlabel", dev_path, clean]
            if clean
            else ["sudo", "-n", "fatlabel", "-r", dev_path]
        )
    elif fs == "exfat":
        cmd = ["sudo", "-n", "exfatlabel", dev_path, clean]
    elif fs == "ntfs":
        cmd = ["sudo", "-n", "ntfslabel", dev_path, clean]
    elif fs in {"ext2", "ext3", "ext4"}:
        cmd = ["sudo", "-n", "e2label", dev_path, clean]
    else:
        raise DiskEngineError(
            ERR_UNSUPPORTED_FS,
            f"Ganti label belum didukung untuk filesystem {fs_type}.",
        )

    unmount_device(partition)
    _run_checked(cmd, f"Gagal ganti label /dev/{partition}")
    disk, _ = split_part_name(partition)
    reload_kernel_partition_table(disk)
    return f"Label /dev/{partition} diubah ke '{clean or '-'}'"


def delete_partition_task(partition: str) -> str:
    """Unmount and remove a partition entry from its parent disk."""
    disk, part_num = split_part_name(partition)
    check_sudo_ready()
    guard_not_system_device(partition)
    unmount_device(partition)

    _run_checked(
        ["sudo", "-n", "parted", "-s", f"/dev/{disk}", "rm", part_num],
        f"Gagal menghapus partisi /dev/{partition}",
    )
    reload_kernel_partition_table(disk)
    return f"Partisi /dev/{partition} berhasil dihapus"


def create_partition_task(
    disk: str,
    start_b: int,
    size_mb: int,
    fs_type: str,
    label: str = "",
    max_end_b: int | None = None,
) -> str:
    """Create a byte-aligned partition and format only the newly created node via lsblk diff."""
    validate_dev_name(disk)
    check_sudo_ready()
    guard_not_system_device(disk)

    fs = (fs_type or "").lower()
    if fs not in MIN_CREATE_MB:
        raise DiskEngineError(ERR_UNSUPPORTED_FS, f"Sistem berkas {fs_type} tidak didukung.")

    pttype = _get_disk_pttype(disk)
    if pttype not in VALID_CREATE_PTTYPES:
        raise DiskEngineError(
            ERR_INVALID_PTTYPE,
            f"Disk /dev/{disk} belum memiliki tabel partisi GPT/MBR valid.",
        )

    start_int = int(start_b)
    if start_int < 0:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Offset awal partisi tidak boleh negatif.")

    size_int = int(size_mb)
    if size_int < MIN_CREATE_MB[fs]:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Ukuran minimum untuk {fs.upper()} adalah {MIN_CREATE_MB[fs]} MB.",
        )

    before_parts = _list_disk_partitions(disk)
    if pttype in {"msdos", "dos"} and len(before_parts) >= 4:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            "Tabel partisi MBR (msdos) mendukung maksimal 4 partisi primary.",
        )
    safe_start_b = max(MIB, start_int)
    target_end_b = safe_start_b + (size_int * MIB) - 1
    if max_end_b is not None:
        if target_end_b > int(max_end_b) + MIB:
            raise DiskEngineError(
                ERR_OUT_OF_BOUNDS,
                "Ukuran partisi baru melebihi batas ruang bebas tersedia.",
            )
        target_end_b = min(target_end_b, int(max_end_b))
    actual_bytes = target_end_b - safe_start_b + 1
    if actual_bytes < MIN_CREATE_MB[fs] * MIB:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Ruang efektif ({actual_bytes // MIB} MB) di bawah minimum "
            f"{fs.upper()} ({MIN_CREATE_MB[fs]} MB).",
        )

    parted_fs = "fat32" if fs in {"fat32", "vfat"} else ("ntfs" if fs == "exfat" else fs)
    clean_label = sanitize_label(label, fs)
    first_arg = "primary" if pttype in {"msdos", "dos"} else (clean_label or "data")

    cmd = [
        "sudo", "-n", "parted", "-s", f"/dev/{disk}", "mkpart",
        first_arg, parted_fs, f"{safe_start_b}B", f"{target_end_b}B",
    ]
    _run_checked(cmd, f"Gagal membuat partisi di /dev/{disk}")
    reload_kernel_partition_table(disk)

    diff_parts = sorted(_list_disk_partitions(disk) - before_parts)
    if len(diff_parts) != 1:
        raise DiskEngineError(
            ERR_PART_NOT_FOUND,
            f"Gagal mengidentifikasi partisi baru secara unik di /dev/{disk} (diff={diff_parts}).",
        )
    new_part = diff_parts[0]
    format_partition_task(new_part, fs, label)
    return f"Sukses membuat partisi /dev/{new_part} ({fs.upper()}) di /dev/{disk}"
