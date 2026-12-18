"""GParted-grade safe partition & filesystem resize for EXT2/3/4 and NTFS."""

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


def _get_part_geometry_and_max_end(disk: str, part_num: str) -> tuple[int, int, int, int]:
    res = _run_sub(
        ["sudo", "-n", "parted", "-m", "-s", f"/dev/{disk}", "unit", "B", "print", "free"],
        f"Gagal membaca geometri /dev/{disk}",
    )
    if res.returncode != 0:
        raise DiskEngineError(
            ERR_TOOL_FAILED,
            f"Gagal membaca geometri /dev/{disk}: {(res.stderr or res.stdout).strip()}",
        )
    entries = parse_parted_free(res.stdout)
    for idx, entry in enumerate(entries):
        if entry["type"] != "free" and entry["num"] == str(part_num):
            max_end_b = entry["end_b"]
            if idx + 1 < len(entries) and entries[idx + 1]["type"] == "free":
                max_end_b = entries[idx + 1]["end_b"]
            return entry["start_b"], entry["end_b"], entry["size_b"], max_end_b
    raise DiskEngineError(
        ERR_PART_NOT_FOUND,
        f"Partisi #{part_num} tidak ditemukan di /dev/{disk}.",
    )


def _measure_min_used_bytes(part_path: str, fs: str) -> int:
    if fs in {"ext2", "ext3", "ext4"}:
        chk = _run_sub(["sudo", "-n", "e2fsck", "-f", "-p", part_path], "e2fsck gagal")
        if chk.returncode not in (0, 1):
            raise DiskEngineError(
                ERR_TOOL_FAILED,
                f"e2fsck gagal sebelum shrink: {(chk.stderr or chk.stdout).strip()}",
            )
        dump = _run_sub(["sudo", "-n", "dumpe2fs", "-h", part_path], "dumpe2fs gagal")
        if dump.returncode != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"dumpe2fs gagal: {dump.stderr.strip()}")
        bc, fb, block_size = parse_dumpe2fs_info(dump.stdout)
        used_by_blocks = max(0, (bc - fb) * block_size)

        min_p = _run_sub(["sudo", "-n", "resize2fs", "-P", part_path], "resize2fs -P gagal")
        if min_p.returncode != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"resize2fs -P gagal: {min_p.stderr.strip()}")
        min_blocks = parse_resize2fs_min_blocks(min_p.stdout + "\n" + min_p.stderr)
        return max(used_by_blocks, min_blocks * block_size)

    ntfs_chk = _run_sub(
        ["sudo", "-n", "ntfsresize", "--info", "-n", "-f", "-P", part_path],
        "Pemeriksaan NTFS gagal",
    )
    if ntfs_chk.returncode != 0:
        raise DiskEngineError(
            ERR_TOOL_FAILED,
            f"Pemeriksaan NTFS gagal: {(ntfs_chk.stderr or ntfs_chk.stdout).strip()}",
        )
    match = NTFSRESIZE_MIN_RE.search(ntfs_chk.stdout + "\n" + ntfs_chk.stderr)
    if not match:
        raise DiskEngineError(
            ERR_TOOL_FAILED,
            "Gagal membaca batas minimum shrink dari output ntfsresize --info.",
        )
    return int(match.group(1))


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


def resize_partition_task(disk: str, partition: str, new_size_mb: int) -> str:
    """Safely shrink or expand EXT2/3/4 or NTFS partition and its filesystem."""
    validate_dev_name(disk)
    part_disk, part_num = split_part_name(partition)
    if part_disk != disk:
        raise DiskEngineError(
            ERR_PART_NOT_FOUND,
            f"Partisi /dev/{partition} bukan bagian dari /dev/{disk}.",
        )
    check_sudo_ready()
    guard_not_system_device(disk)
    guard_not_system_device(partition)

    size_int = int(new_size_mb)
    if size_int < MIN_RESIZE_MB:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS, f"Ukuran resize minimum adalah {MIN_RESIZE_MB} MB."
        )

    dev_path = f"/dev/{disk}"
    part_path = f"/dev/{partition}"
    fs_res = _run_sub(["lsblk", "-dno", "FSTYPE", part_path], "Gagal memeriksa partisi")
    if fs_res.returncode != 0:
        raise DiskEngineError(
            ERR_PART_NOT_FOUND, f"Partisi /dev/{partition} tidak ditemukan pada sistem."
        )
    fs = (fs_res.stdout.strip().splitlines()[0].strip() if fs_res.stdout.strip() else "").lower()
    if fs not in SUPPORTED_RESIZE_FS:
        raise DiskEngineError(
            ERR_UNSUPPORTED_FS,
            f"Resize aman hanya mendukung EXT2/3/4 dan NTFS (bukan {fs.upper() or 'RAW'}).",
        )

    start_b, _curr_end_b, curr_size_b, max_end_b = _get_part_geometry_and_max_end(disk, part_num)
    new_size_b = size_int * MIB
    if abs(new_size_b - curr_size_b) < MIB:
        return f"Ukuran /dev/{partition} sudah berada pada {size_int} MB (tanpa perubahan)"

    new_end_b = start_b + new_size_b - 1
    if new_end_b > max_end_b:
        max_avail_mb = (max_end_b - start_b + 1) // MIB
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Target ukuran ({size_int} MB) melebihi ruang tersedia ({max_avail_mb} MB).",
        )

    unmount_device(partition)

    if new_size_b < curr_size_b:
        min_used_b = _measure_min_used_bytes(part_path, fs)
        min_safe_b = max(MIN_RESIZE_MB * MIB, min_used_b + RESIZE_HEADROOM_BYTES)
        if new_size_b < min_safe_b:
            raise DiskEngineError(
                ERR_INSUFFICIENT_FREE_DATA,
                f"Target shrink ({format_bytes(new_size_b)}) lebih kecil dari "
                f"batas aman data ({format_bytes(min_safe_b)}).",
            )
        fs_shrink_b = max(min_used_b, new_size_b - (4 * MIB))
        if fs in {"ext2", "ext3", "ext4"}:
            _run_fs_step(
                ["sudo", "-n", "resize2fs", part_path, f"{max(1024, fs_shrink_b // 1024)}K"],
                f"Gagal shrink filesystem {fs}",
            )
        else:
            _run_fs_step(
                ["sudo", "-n", "ntfsresize", "-f", "-P", "-s", str(fs_shrink_b), part_path],
                "Gagal shrink NTFS",
                stdin_text="y\n",
            )
        _run_fs_step(
            [
                "sudo", "-n", "parted", "---pretend-input-tty",
                dev_path, "resizepart", part_num, f"{new_end_b}B",
            ],
            "Gagal memperkecil batas partisi",
            stdin_text="Yes\n",
        )
        reload_kernel_partition_table(disk)
        if fs in {"ext2", "ext3", "ext4"}:
            _run_fs_step(["sudo", "-n", "resize2fs", part_path], f"Gagal fit akhir {fs}")
        else:
            _run_fs_step(
                ["sudo", "-n", "ntfsresize", "-f", "-P", part_path],
                "Gagal fit akhir NTFS",
                stdin_text="y\n",
            )
    else:
        _run_fs_step(
            ["sudo", "-n", "parted", "-s", dev_path, "resizepart", part_num, f"{new_end_b}B"],
            "Gagal memperbesar batas partisi",
        )
        reload_kernel_partition_table(disk)
        if fs in {"ext2", "ext3", "ext4"}:
            chk = subprocess.run(
                ["sudo", "-n", "e2fsck", "-f", "-p", part_path], capture_output=True, text=True
            )
            if chk.returncode not in (0, 1):
                raise DiskEngineError(
                    ERR_TOOL_FAILED,
                    f"e2fsck gagal saat expand: {(chk.stderr or chk.stdout).strip()}",
                )
            _run_fs_step(["sudo", "-n", "resize2fs", part_path], f"Gagal memperbesar {fs}")
        else:
            _run_fs_step(
                ["sudo", "-n", "ntfsresize", "-f", "-P", part_path],
                "Gagal memperbesar NTFS",
                stdin_text="y\n",
            )

    return (
        f"Partisi /dev/{partition} berhasil di-resize ke "
        f"{format_bytes(new_size_b)} ({size_int} MB)"
    )
