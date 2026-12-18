"""Real Linux kernel loopback E2E tests for v0.4.0: Disk Clone, Smart PartClone, Recovery, UEFI."""

from __future__ import annotations

import contextlib
import hashlib
import os
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from megaparted.core.ops_clone import clone_disk_task, clone_partition_task
from megaparted.core.ops_partition import (
    create_partition_task,
    delete_partition_task,
    wipe_and_init_table,
)
from megaparted.core.ops_recovery import restore_lost_partition, scan_lost_partitions
from megaparted.core.ops_uefi import read_uefi_entries
from megaparted.core.safety import unmount_device
from megaparted.core.scanner import MIB, scan_all_disks


def _attach_loop(size_mb: int) -> tuple[str, str, str]:
    fd, img_path = tempfile.mkstemp(prefix="mp_v04_", suffix=".img", dir="/tmp")
    os.close(fd)
    subprocess.run(["truncate", "-s", f"{size_mb}M", img_path], check=True)
    res = subprocess.run(
        ["sudo", "-n", "losetup", "-fP", "--show", img_path],
        capture_output=True, text=True, check=True,
    )
    loop_path = res.stdout.strip()
    return Path(loop_path).name, loop_path, img_path


@pytest.fixture
def loop_pair() -> Iterator[tuple[str, str]]:
    """Create two disposable loopback disks (src=110 MiB, dst=140 MiB) in /tmp."""
    n1, p1, img1 = _attach_loop(110)
    n2, p2, img2 = _attach_loop(140)
    try:
        yield n1, n2
    finally:
        for name, lp, img in ((n1, p1, img1), (n2, p2, img2)):
            with contextlib.suppress(Exception):
                unmount_device(name)
            subprocess.run(["sudo", "-n", "losetup", "-d", lp], capture_output=True)
            Path(img).unlink(missing_ok=True)


def _write_and_hash(part_name: str, payload: bytes) -> str:
    mnt = tempfile.mkdtemp(prefix="mp_v04_mnt_", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", f"/dev/{part_name}", mnt], check=True)
        subprocess.run(
            ["sudo", "-n", "tee", str(Path(mnt) / "payload.bin")],
            input=payload, stdout=subprocess.DEVNULL, check=True,
        )
        subprocess.run(["sync"], check=True)
        return hashlib.sha256(payload).hexdigest()
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt], capture_output=True)
        Path(mnt).rmdir()


def _read_hash(part_name: str) -> str:
    mnt = tempfile.mkdtemp(prefix="mp_v04_mnt_", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", "-o", "ro", f"/dev/{part_name}", mnt], check=True)
        data = subprocess.run(
            ["sudo", "-n", "cat", str(Path(mnt) / "payload.bin")],
            capture_output=True, check=True,
        ).stdout
        return hashlib.sha256(data).hexdigest()
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt], capture_output=True)
        Path(mnt).rmdir()


def _lsblk_field(dev: str, col: str) -> str:
    r = subprocess.run(
        ["lsblk", "-dno", col, f"/dev/{dev}"], capture_output=True, text=True, check=True
    )
    return r.stdout.strip()


@pytest.mark.loopback
def test_v04_disk_clone_smart_partclone_and_partition_recovery(
    loop_pair: tuple[str, str],
) -> None:
    src, dst = loop_pair

    # 1. Build GPT + ext4 on src with verifiable random payload
    wipe_and_init_table(src, pttype="gpt")
    create_partition_task(src, 1 * MIB, 80, "ext4", "CLONE_SRC", 108 * MIB)
    src_p1 = f"{src}p1"
    digest = _write_and_hash(src_p1, os.urandom(2 * 1024 * 1024))
    src_uuid = _lsblk_field(src_p1, "UUID")

    # 2. Full Disk Clone (ddrescue) from src (110M) -> dst (140M) + sgdisk -e backup GPT fix
    snaps = []
    res_disk = clone_disk_task(src, dst, snaps.append, threading.Event(), retries=1)
    assert res_disk.finished is True and res_disk.cancelled is False
    dst_p1 = f"{dst}p1"
    assert _lsblk_field(dst_p1, "LABEL") == "CLONE_SRC"
    assert _read_hash(dst_p1) == digest

    # 3. Smart Partition Clone (partclone.ext4) into Unallocated space on freshly initialized dst
    wipe_and_init_table(dst, pttype="gpt")
    d_dst = next(d for d in scan_all_disks({dst}) if d.name == dst)
    gap = next(s for s in d_dst.layout if s.is_unallocated)
    snaps_p = []
    res_part = clone_partition_task(
        src_p1, dst, (gap.start_b, gap.end_b), "smart", snaps_p.append, threading.Event(), True
    )
    assert res_part.finished is True and res_part.cancelled is False
    assert _read_hash(dst_p1) == digest
    assert _lsblk_field(dst_p1, "UUID") != src_uuid

    # 4. Partition Recovery: delete src_p1 -> TestDisk scan -> restore -> SHA-256 intact!
    delete_partition_task(src_p1)
    cands = scan_lost_partitions(src)
    lost = [c for c in cands if not c.already_present and c.fstype == "ext4"]
    assert len(lost) >= 1
    restore_lost_partition(src, lost[0])
    assert _read_hash(src_p1) == digest

    # 5. Read-only UEFI NVRAM entries parse cleanly on UEFI host
    efi_state = read_uefi_entries()
    assert len(efi_state.entries) >= 1


@pytest.mark.loopback
def test_v04_audit_mounted_btrfs_ntfs_uuid_and_allocate(loop_pair: tuple[str, str]) -> None:
    from megaparted.core.errors import DiskEngineError
    from megaparted.core.ops_advanced import allocate_free_space_task
    from megaparted.core.ops_diagnostics import check_filesystem_task
    from megaparted.core.ops_windows import list_windows_sam_users

    src, dst = loop_pair

    # 1. NTFS Smart PartClone regenerates NTFS volume UUID + mounted ntfs-3g SAM scan reuses mount
    wipe_and_init_table(src, pttype="gpt")
    wipe_and_init_table(dst, pttype="gpt")
    create_partition_task(src, 1 * MIB, 60, "ntfs", "WINSRC", 108 * MIB)
    src_p1 = f"{src}p1"
    h_nt = _write_and_hash(src_p1, os.urandom(512 * 1024))
    src_nt_uuid = _lsblk_field(src_p1, "UUID")

    d_dst = next(d for d in scan_all_disks({dst}) if d.name == dst)
    gap = next(s for s in d_dst.layout if s.is_unallocated)
    res_nt = clone_partition_task(
        src_p1, dst, (gap.start_b, gap.end_b), "smart", lambda _s: None, threading.Event(), True
    )
    assert res_nt.finished and not res_nt.cancelled
    dst_p1 = f"{dst}p1"
    assert _read_hash(dst_p1) == h_nt
    assert _lsblk_field(dst_p1, "UUID") != src_nt_uuid

    mnt_nt = tempfile.mkdtemp(prefix="mp_v04_nt_", dir="/tmp")
    try:
        subprocess.run(
            ["sudo", "-n", "mount", "-t", "ntfs-3g", f"/dev/{src_p1}", mnt_nt], check=True
        )
        with pytest.raises(DiskEngineError) as exc_sam:
            list_windows_sam_users(src_p1)
        assert "No Windows/System32/config/SAM" in exc_sam.value.message
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt_nt], capture_output=True)
        Path(mnt_nt).rmdir()

    # 2. Mounted BTRFS read-only check passes cleanly via --readonly --force
    wipe_and_init_table(dst, pttype="gpt")
    create_partition_task(dst, 1 * MIB, 134, "btrfs", "BTRCHK", 138 * MIB)
    mnt_bt = tempfile.mkdtemp(prefix="mp_v04_bt_", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", f"/dev/{dst_p1}", mnt_bt], check=True)
        chk = check_filesystem_task(dst_p1, "btrfs", repair=False)
        assert chk.ok is True
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt_bt], capture_output=True)
        Path(mnt_bt).rmdir()

    # 3. Allocate Free Space on adjacent partitions preserves SHA-256 on both
    wipe_and_init_table(dst, pttype="gpt")
    create_partition_task(dst, 1 * MIB, 75, "ext4", "AL1", 138 * MIB)
    create_partition_task(dst, 76 * MIB, 50, "ext4", "AL2", 138 * MIB)
    dp1, dp2 = f"{dst}p1", f"{dst}p2"
    ha1 = _write_and_hash(dp1, os.urandom(512 * 1024))
    ha2 = _write_and_hash(dp2, os.urandom(512 * 1024))
    allocate_free_space_task(dst, dp1, dp2, 25)
    assert _read_hash(dp1) == ha1
    assert _read_hash(dp2) == ha2
