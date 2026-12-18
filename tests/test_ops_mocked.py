"""TDD tests for mocked CLI arguments and guardrails in partition and resize ops."""

from __future__ import annotations

import json
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from megaparted.core.errors import (
    ERR_INSUFFICIENT_FREE_DATA,
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.ops_partition import (
    change_label_task,
    create_partition_task,
    format_partition_task,
    wipe_and_init_table,
)
from megaparted.core.ops_resize import resize_partition_task


@patch("megaparted.core.safety.is_system_device", return_value=True)
@patch("megaparted.core.ops_partition.check_sudo_ready")
def test_mutation_ops_block_system_disk(
    _sudo: MagicMock, _sys: MagicMock
) -> None:
    with pytest.raises(DiskEngineError) as exc1:
        format_partition_task("nvme0n1p2", "ext4", "ROOT")
    assert exc1.value.code == ERR_SYSTEM_DISK_LOCKED

    with pytest.raises(DiskEngineError) as exc2:
        wipe_and_init_table("nvme0n1", "gpt")
    assert exc2.value.code == ERR_SYSTEM_DISK_LOCKED


@patch("megaparted.core.safety.is_system_device", return_value=False)
@patch("megaparted.core.ops_partition.check_sudo_ready")
def test_wipe_rejects_invalid_pttype(_sudo: MagicMock, _sys: MagicMock) -> None:
    with pytest.raises(DiskEngineError) as exc:
        wipe_and_init_table("sdb", "mbr")
    assert exc.value.code == ERR_INVALID_PTTYPE


@patch("megaparted.core.ops_partition.reload_kernel_partition_table")
@patch("megaparted.core.ops_partition.unmount_device")
@patch("megaparted.core.safety.is_system_device", return_value=False)
@patch("megaparted.core.ops_partition.check_sudo_ready")
@patch("megaparted.core.ops_partition.subprocess.run")
def test_change_label_supports_exfat_and_unmounts(
    mock_run: MagicMock,
    _sudo: MagicMock,
    _sys: MagicMock,
    mock_unmount: MagicMock,
    mock_reload: MagicMock,
) -> None:
    mock_run.return_value = subprocess.CompletedProcess(["exfatlabel"], 0, "", "")
    msg = change_label_task("sdb1", "exfat", "BACKUP_DRIVE")
    mock_unmount.assert_called_once_with("sdb1")
    mock_run.assert_called_once_with(
        ["sudo", "-n", "exfatlabel", "/dev/sdb1", "BACKUP_DRIVE"],
        capture_output=True,
        text=True,
    )
    mock_reload.assert_called_once_with("sdb")
    assert "BACKUP_DRIVE" in msg


@patch("megaparted.core.safety.is_system_device", return_value=False)
@patch("megaparted.core.ops_partition.check_sudo_ready")
@patch("megaparted.core.ops_partition.subprocess.run")
def test_create_partition_enforces_pttype_and_fat32_min_size(
    mock_run: MagicMock, _sudo: MagicMock, _sys: MagicMock
) -> None:
    # Disk without partition table
    mock_run.return_value = subprocess.CompletedProcess(["lsblk"], 0, "\n", "")
    with pytest.raises(DiskEngineError) as exc_pt:
        create_partition_task("sdb", 1048576, 64, "ext4", "DATA", 100 * 1024 * 1024)
    assert exc_pt.value.code == ERR_INVALID_PTTYPE

    # FAT32 below 36 MiB rejected
    mock_run.return_value = subprocess.CompletedProcess(["lsblk"], 0, "gpt\n", "")
    with pytest.raises(DiskEngineError) as exc_sz:
        create_partition_task("sdb", 1048576, 20, "fat32", "BOOT", 100 * 1024 * 1024)
    assert exc_sz.value.code == ERR_OUT_OF_BOUNDS


@patch("megaparted.core.ops_partition.format_partition_task", return_value="formatted")
@patch("megaparted.core.ops_partition.reload_kernel_partition_table")
@patch("megaparted.core.safety.is_system_device", return_value=False)
@patch("megaparted.core.ops_partition.check_sudo_ready")
@patch("megaparted.core.ops_partition.subprocess.run")
def test_create_exfat_on_gpt_maps_to_ntfs_and_uses_label_name(
    mock_run: MagicMock,
    _sudo: MagicMock,
    _sys: MagicMock,
    _reload: MagicMock,
    mock_fmt: MagicMock,
) -> None:
    before = json.dumps({"blockdevices": [{"name": "sdb", "children": []}]})
    after = json.dumps(
        {"blockdevices": [{"name": "sdb", "children": [{"name": "sdb1", "type": "part"}]}]}
    )
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "gpt\n", ""),
        subprocess.CompletedProcess(["lsblk"], 0, before, ""),
        subprocess.CompletedProcess(["parted"], 0, "", ""),
        subprocess.CompletedProcess(["lsblk"], 0, after, ""),
    ]
    create_partition_task("sdb", 1048576, 64, "exfat", "", 100 * 1024 * 1024)
    parted_cmd = mock_run.call_args_list[2].args[0]
    assert parted_cmd[:6] == ["sudo", "-n", "parted", "-s", "/dev/sdb", "mkpart"]
    assert parted_cmd[6:8] == ["data", "ntfs"]
    mock_fmt.assert_called_once_with("sdb1", "exfat", "")


@patch("megaparted.core.ops_resize.unmount_device")
@patch("megaparted.core.ops_resize.guard_not_system_device")
@patch("megaparted.core.ops_resize.check_sudo_ready")
@patch("megaparted.core.ops_resize.subprocess.run")
def test_resize_rejects_unsupported_fs_and_insufficient_data(
    mock_run: MagicMock, _sudo: MagicMock, _guard: MagicMock, _unmount: MagicMock
) -> None:
    mock_run.return_value = subprocess.CompletedProcess(["lsblk"], 0, "vfat\n", "")
    with pytest.raises(DiskEngineError) as exc_fs:
        resize_partition_task("sdb", "sdb1", 64)
    assert exc_fs.value.code == ERR_UNSUPPORTED_FS

    parted_out = (
        "BYT;\n/dev/sdb:209715200B:scsi:512:512:gpt:Test:;\n"
        "1:1048576B:105906175B:104857600B:ext4:data:;\n"
    )
    dumpe2fs_out = "Block count: 25600\nFree blocks: 5600\nBlock size: 4096\n"
    r2fs_out = "resize2fs 1.47.2\nEstimated minimum size of the filesystem: 20000\n"
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "ext4\n", ""),
        subprocess.CompletedProcess(["parted"], 0, parted_out, ""),
        subprocess.CompletedProcess(["e2fsck"], 0, "", ""),
        subprocess.CompletedProcess(["dumpe2fs"], 0, dumpe2fs_out, ""),
        subprocess.CompletedProcess(["resize2fs"], 0, r2fs_out, ""),
    ]
    with pytest.raises(DiskEngineError) as exc_min:
        resize_partition_task("sdb", "sdb1", 50)
    assert exc_min.value.code == ERR_INSUFFICIENT_FREE_DATA
