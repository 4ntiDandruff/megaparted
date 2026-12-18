"""TDD tests for TestDisk Partition Recovery parser, scanner, and safe restore."""

from __future__ import annotations

from subprocess import CompletedProcess
from unittest.mock import patch

import pytest

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_SYSTEM_DISK_LOCKED, DiskEngineError
from megaparted.core.ops_recovery import (
    RecoveredPartition,
    parse_testdisk_log,
    restore_lost_partition,
)


def test_parse_testdisk_log_extracts_ext4_ntfs_fat32_and_dedups() -> None:
    sample_log = """
Current partition structure:
 1 P EFI GPT                        1     245759     245759

search_part()
Disk /dev/loop0 - 125 MB / 120 MiB - 245760 sectors
Filesystem created: Fri Dec 18 19:08:31 2026
     Linux                       2048     165887     163840 [RECOVERME]
     ext4 blocksize=4096 Large_file Sparse_SB, 83 MB / 80 MiB
     MS Data                   165888     243711      77824 [WIN_DATA]
     NTFS, blocksize=4096, 39 MB / 38 MiB

interface_write()
 1 * Linux                       2048     165887     163840 [RECOVERME]

search_part()
     Linux                       2048     165887     163840 [RECOVERME]
     ext4 blocksize=4096 Large_file Sparse_SB, 83 MB / 80 MiB
"""
    found = parse_testdisk_log(sample_log, sector_size=512)
    assert len(found) == 2
    assert found[0].start_sector == 2048
    assert found[0].end_sector == 165887
    assert found[0].fstype == "ext4"
    assert found[0].label == "RECOVERME"
    assert found[0].start_b == 2048 * 512
    assert found[1].fstype == "ntfs"
    assert found[1].label == "WIN_DATA"


def test_restore_lost_partition_blocks_os_disk_and_overlap() -> None:
    cand = RecoveredPartition(
        start_sector=2048,
        end_sector=165887,
        size_sectors=163840,
        start_b=2048 * 512,
        end_b=165888 * 512 - 1,
        size_b=163840 * 512,
        size_human="80.0 MB",
        fstype="ext4",
        label="RECOVERME",
        already_present=False,
    )
    with (
        patch("megaparted.core.ops_recovery.check_sudo_ready"),
        patch(
            "megaparted.core.ops_recovery.guard_not_system_device",
            side_effect=DiskEngineError(ERR_SYSTEM_DISK_LOCKED, "locked"),
        ),
    ):
        with pytest.raises(DiskEngineError) as exc_os:
            restore_lost_partition("nvme0n1", cand)
        assert exc_os.value.code == ERR_SYSTEM_DISK_LOCKED

    overlap_out = (
        "BYT;\n/dev/sdb:200000000B:scsi:512:512:gpt:T:;\n"
        f"1:{2048 * 512}B:{165888 * 512 - 1}B:{163840 * 512}B:ext4::;\n"
    )
    with (
        patch("megaparted.core.ops_recovery.check_sudo_ready"),
        patch("megaparted.core.ops_recovery.guard_not_system_device"),
        patch("megaparted.core.ops_recovery._get_disk_pttype", return_value="gpt"),
        patch(
            "megaparted.core.ops_recovery.subprocess.run",
            return_value=CompletedProcess([], 0, overlap_out, ""),
        ),
    ):
        with pytest.raises(DiskEngineError) as exc_ov:
            restore_lost_partition("sdb", cand)
        assert exc_ov.value.code == ERR_OUT_OF_BOUNDS
