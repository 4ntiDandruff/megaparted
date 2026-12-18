"""Real Linux kernel loopback E2E tests for v0.3.0: Move, Split, Merge, Convert, Flags, Diag."""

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

from megaparted.core.models import QueuedOp
from megaparted.core.ops_advanced import (
    convert_partition_table_task,
    merge_partitions_task,
    set_partition_flags_task,
    split_partition_task,
)
from megaparted.core.ops_diagnostics import check_filesystem_task, run_surface_test
from megaparted.core.ops_partition import create_partition_task, wipe_and_init_table
from megaparted.core.ops_resize import move_and_resize_partition_task
from megaparted.core.safety import unmount_device
from megaparted.core.scanner import MIB, scan_all_disks
from megaparted.workers.task_worker import execute_staged_op


@pytest.fixture
def loop_disk_big() -> Iterator[str]:
    """Create a 420 MiB sparse image in /tmp, attach as /dev/loopN, detach & delete after."""
    fd, img_path = tempfile.mkstemp(prefix="megaparted_v03_", suffix=".img", dir="/tmp")
    os.close(fd)
    subprocess.run(["truncate", "-s", "420M", img_path], check=True)
    res = subprocess.run(
        ["sudo", "-n", "losetup", "-fP", "--show", img_path],
        capture_output=True, text=True, check=True,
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


def _write_file(part_name: str, rel_name: str, payload: bytes) -> str:
    mnt = tempfile.mkdtemp(prefix="mp_v03_mnt_", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", f"/dev/{part_name}", mnt], check=True)
        subprocess.run(
            ["sudo", "-n", "tee", str(Path(mnt) / rel_name)],
            input=payload, stdout=subprocess.DEVNULL, check=True,
        )
        subprocess.run(["sync"], check=True)
        return hashlib.sha256(payload).hexdigest()
    finally:
        subprocess.run(["sudo", "-n", "umount", mnt], capture_output=True)
        Path(mnt).rmdir()


def _read_file_hash(part_name: str, rel_path: str) -> str:
    mnt = tempfile.mkdtemp(prefix="mp_v03_mnt_", dir="/tmp")
    try:
        subprocess.run(["sudo", "-n", "mount", "-o", "ro", f"/dev/{part_name}", mnt], check=True)
        data = subprocess.run(
            ["sudo", "-n", "cat", str(Path(mnt) / rel_path)],
            capture_output=True, check=True,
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
def test_v03_move_split_merge_convert_flags_and_diagnostics(loop_disk_big: str) -> None:
    disk = loop_disk_big
    wipe_and_init_table(disk, pttype="gpt")

    # 1. Create ext4 at 60 MiB..220 MiB (leaving 59 MiB unallocated on the left)
    create_partition_task(disk, 60 * MIB, 160, "ext4", "MAIN", 400 * MIB)
    p1 = f"{disk}p1"
    h_main = _write_file(p1, "main.bin", os.urandom(2 * 1024 * 1024))

    # 2. Move p1 left from 60 MiB to 10 MiB via sfdisk --move-data --move-use-fsync
    move_and_resize_partition_task(disk, p1, 10 * MIB, 160)
    assert _read_file_hash(p1, "main.bin") == h_main
    chk = check_filesystem_task(p1, "ext4", repair=False)
    assert chk.ok is True

    # 3. Split p1 (160 MiB) into 90 MiB + new ext4 partition
    p2, _ = split_partition_task(disk, p1, 90, "ext4", "SECOND")
    assert _read_file_hash(p1, "main.bin") == h_main
    h_sec = _write_file(p2, "donor.bin", os.urandom(1 * 1024 * 1024))

    # 4. Merge p2 into p1/merged_sub -> BOTH files must survive with identical SHA-256
    merge_partitions_task(disk, p1, p2, merge_folder="merged_sub")
    assert _read_file_hash(p1, "main.bin") == h_main
    assert _read_file_hash(p1, "merged_sub/donor.bin") == h_sec

    # 5. Convert GPT -> MBR -> GPT non-destructively + set partition flags
    convert_partition_table_task(disk, "msdos")
    assert _lsblk_field(disk, "PTTYPE") == "dos"
    assert _read_file_hash(p1, "main.bin") == h_main

    convert_partition_table_task(disk, "gpt")
    assert _lsblk_field(disk, "PTTYPE") == "gpt"
    set_partition_flags_task(disk, p1, ["boot", "esp"])
    d_flags = next(d for d in scan_all_disks({disk}) if d.name == disk)
    p1_seg = next(s for s in d_flags.layout if s.name == p1)
    assert "boot" in p1_seg.flags and "esp" in p1_seg.flags

    # 6. Surface test read-only on first 1024 blocks (4 MiB)
    snaps = []
    res_surf = run_surface_test(disk, snaps.append, threading.Event(), max_blocks=1024)
    assert res_surf.finished is True
    assert res_surf.bad_blocks == 0


@pytest.mark.loopback
def test_v03_chained_virtual_execution_btrfs_and_swap(loop_disk_big: str) -> None:
    disk = loop_disk_big
    virt_map: dict[str, str] = {}
    ops = [
        QueuedOp("1", "wipe_init", disk, None, "Init GPT", {"pttype": "gpt", "zero_fill": False}),
        QueuedOp(
            "2", "create", disk, None, "Create BTRFS",
            {
                "virtual_id": f"virt:{disk}:1", "start_b": 1 * MIB, "size_mb": 160,
                "fs_type": "btrfs", "label": "BTR1", "max_end_b": 410 * MIB,
            },
        ),
        QueuedOp(
            "3", "label", disk, f"virt:{disk}:1", "Rename BTRFS",
            {"fs_type": "btrfs", "new_label": "BTR_FINAL"},
        ),
        QueuedOp(
            "4", "create", disk, None, "Create Swap",
            {
                "virtual_id": f"virt:{disk}:2", "start_b": 162 * MIB, "size_mb": 40,
                "fs_type": "linux-swap", "label": "SWP1", "max_end_b": 410 * MIB,
            },
        ),
    ]
    for op in ops:
        execute_staged_op(op, virt_map)

    p1 = virt_map[f"virt:{disk}:1"]
    p2 = virt_map[f"virt:{disk}:2"]
    assert _lsblk_field(p1, "FSTYPE") == "btrfs"
    assert _lsblk_field(p1, "LABEL") == "BTR_FINAL"
    assert _lsblk_field(p2, "FSTYPE") == "swap"
    assert _lsblk_field(p2, "LABEL") == "SWP1"
    chk_btrfs = check_filesystem_task(p1, "btrfs", repair=False)
    assert chk_btrfs.ok is True
