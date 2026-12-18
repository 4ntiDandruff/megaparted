"""Real Linux kernel loopback E2E tests on disposable /tmp images (auto-cleanup)."""

from __future__ import annotations

import contextlib
import hashlib
import os
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from megaparted.core.errors import ERR_INVALID_PTTYPE, ERR_OUT_OF_BOUNDS, DiskEngineError
from megaparted.core.ops_partition import (
    change_label_task,
    create_partition_task,
    delete_partition_task,
    wipe_and_init_table,
)
from megaparted.core.ops_resize import resize_partition_task
from megaparted.core.safety import unmount_device
from megaparted.core.scanner import get_resize_bounds, scan_all_disks


@pytest.fixture
def loop_disk() -> Iterator[str]:
    """Create a 320 MiB sparse image in /tmp, attach as /dev/loopN, detach & delete after."""
    fd, img_path = tempfile.mkstemp(prefix="megaparted_e2e_", suffix=".img", dir="/tmp")
    os.close(fd)
    subprocess.run(["truncate", "-s", "320M", img_path], check=True)
    res = subprocess.run(
        ["sudo", "-n", "losetup", "-fP", "--show", img_path],
        capture_output=True,
        text=True,
        check=True,
    )
    loop_path = res.stdout.strip()
    loop_name = Path(loop_path).name
    try:
        yield loop_name
    finally:
        with contextlib.suppress(Exception):
            unmount_device(loop_name)
        subprocess.run(["sudo", "-n", "losetup", "-d", loop_path], capture_output=True)
        Path(img_path).unlink(missing_ok=True)


def _write_and_hash(part_name: str, payload: bytes) -> str:
    mnt = tempfile.mkdtemp(prefix="megaparted space mnt ", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", f"/dev/{part_name}", mnt], check=True)
        target = Path(mnt) / "verify.bin"
        subprocess.run(
            ["sudo", "-n", "tee", str(target)],
            input=payload,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        subprocess.run(["sync"], check=True)
        return hashlib.sha256(payload).hexdigest()
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt], capture_output=True)
        Path(mnt).rmdir()


def _read_hash(part_name: str) -> str:
    mnt = tempfile.mkdtemp(prefix="megaparted space mnt ", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", "-o", "ro", f"/dev/{part_name}", mnt], check=True)
        data = subprocess.run(
            ["sudo", "-n", "cat", str(Path(mnt) / "verify.bin")],
            capture_output=True,
            check=True,
        ).stdout
        return hashlib.sha256(data).hexdigest()
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt], capture_output=True)
        Path(mnt).rmdir()


def _lsblk_field(dev_name: str, col: str) -> str:
    r = subprocess.run(
        ["lsblk", "-dno", col, f"/dev/{dev_name}"], capture_output=True, text=True, check=True
    )
    return r.stdout.strip()


@pytest.mark.loopback
def test_full_gpt_ext4_ntfs_fat32_exfat_lifecycle(loop_disk: str) -> None:
    # 1. Raw wipe -> uninitialized
    wipe_and_init_table(loop_disk, pttype="none")
    disks = scan_all_disks(loop_devices={loop_disk})
    assert len(disks) >= 1
    d0 = next(d for d in disks if d.name == loop_disk)
    assert d0.pttype is None
    assert d0.layout == []
    with pytest.raises(DiskEngineError) as exc_uninit:
        create_partition_task(loop_disk, 1048576, 64, "ext4", "FAIL")
    assert exc_uninit.value.code == ERR_INVALID_PTTYPE

    # 2. Initialize GPT and create ext4 (120 MiB) + shrink + grow + data integrity
    wipe_and_init_table(loop_disk, pttype="gpt")
    d_gpt = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    assert d_gpt.pttype == "gpt"
    free0 = d_gpt.layout[0]
    assert free0.is_unallocated is True

    create_partition_task(loop_disk, free0.start_b, 120, "ext4", "EXTDATA", free0.end_b)
    p1 = f"{loop_disk}p1"
    assert _lsblk_field(p1, "FSTYPE") == "ext4"
    assert _lsblk_field(p1, "LABEL") == "EXTDATA"

    payload_ext = os.urandom(3 * 1024 * 1024)
    digest_ext = _write_and_hash(p1, payload_ext)
    change_label_task(p1, "ext4", "EXT_RENAMED")
    assert _lsblk_field(p1, "LABEL") == "EXT_RENAMED"

    # Verify resize bounds + shrink 120 -> 70 MiB -> grow 70 -> 100 MiB
    d_now = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    p1_info = next(p for p in d_now.layout if p.name == p1)
    bounds = get_resize_bounds(p1_info, probe_used=True)
    assert bounds.supported is True and bounds.can_shrink is True

    resize_partition_task(loop_disk, p1, 70)
    assert _read_hash(p1) == digest_ext
    resize_partition_task(loop_disk, p1, 100)
    assert _read_hash(p1) == digest_ext
    chk = subprocess.run(["sudo", "-n", "e2fsck", "-fn", f"/dev/{p1}"], capture_output=True)
    assert chk.returncode == 0

    # 3. Create NTFS (110 MiB) in remaining free space -> shrink -> grow -> verify hash
    d_now = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    free_tail = next(seg for seg in d_now.layout if seg.is_unallocated)
    create_partition_task(loop_disk, free_tail.start_b, 110, "ntfs", "WINVOL", free_tail.end_b)
    p2 = f"{loop_disk}p2"
    assert _lsblk_field(p2, "FSTYPE") == "ntfs"
    payload_ntfs = os.urandom(2 * 1024 * 1024)
    digest_ntfs = _write_and_hash(p2, payload_ntfs)
    change_label_task(p2, "ntfs", "WIN_NEW")
    assert _lsblk_field(p2, "LABEL") == "WIN_NEW"

    resize_partition_task(loop_disk, p2, 70)
    assert _read_hash(p2) == digest_ntfs
    resize_partition_task(loop_disk, p2, 100)
    assert _read_hash(p2) == digest_ntfs

    # 4. Create FAT32 (48 MiB) & exFAT (48 MiB) + labels
    d_now = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    free_tail = next(seg for seg in d_now.layout if seg.is_unallocated)
    create_partition_task(loop_disk, free_tail.start_b, 48, "fat32", "BOOTFAT", free_tail.end_b)
    p3 = f"{loop_disk}p3"
    assert _lsblk_field(p3, "FSTYPE") == "vfat"
    change_label_task(p3, "fat32", "EFI_USB_12345")
    assert _lsblk_field(p3, "LABEL") == "EFI_USB_123"
    change_label_task(p3, "fat32", "")
    assert _lsblk_field(p3, "LABEL") == ""

    d_now = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    free_tail = next(seg for seg in d_now.layout if seg.is_unallocated)
    create_partition_task(loop_disk, free_tail.start_b, 48, "exfat", "EXVOL", free_tail.end_b)
    p4 = f"{loop_disk}p4"
    assert _lsblk_field(p4, "FSTYPE") == "exfat"
    change_label_task(p4, "exfat", "EXFAT_OK")
    assert _lsblk_field(p4, "LABEL") == "EXFAT_OK"

    # 5. Delete partition
    delete_partition_task(p4)
    d_after_del = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    assert all(p.name != p4 for p in d_after_del.layout)


@pytest.mark.loopback
def test_mbr_init_recursive_unmount_and_4_primary_limit(loop_disk: str) -> None:
    wipe_and_init_table(loop_disk, pttype="msdos", zero_fill=True)
    d_mbr = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    assert d_mbr.pttype == "dos"

    for idx in range(4):
        d_cur = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
        free_seg = next(seg for seg in d_cur.layout if seg.is_unallocated)
        create_partition_task(
            loop_disk, free_seg.start_b, 48, "ext4", f"P{idx + 1}", free_seg.end_b
        )

    # 5th primary on MBR must fail with ERR_OUT_OF_BOUNDS
    d_full = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
    free_seg = next(seg for seg in d_full.layout if seg.is_unallocated)
    with pytest.raises(DiskEngineError) as exc_lim:
        create_partition_task(loop_disk, free_seg.start_b, 48, "ext4", "P5", free_seg.end_b)
    assert exc_lim.value.code == ERR_OUT_OF_BOUNDS

    # Mount child partition and verify wipe_and_init_table recursively unmounts it cleanly
    mnt = tempfile.mkdtemp(prefix="megaparted space mnt ", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", f"/dev/{loop_disk}p1", mnt], check=True)
        wipe_and_init_table(loop_disk, pttype="gpt")
        d_clean = next(d for d in scan_all_disks({loop_disk}) if d.name == loop_disk)
        assert d_clean.pttype == "gpt"
        assert all(seg.is_unallocated for seg in d_clean.layout)
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt], capture_output=True)
        Path(mnt).rmdir()
