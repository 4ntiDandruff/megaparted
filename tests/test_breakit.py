"""Adversarial Break-It Pass testing blueprint contracts, boundaries, and failure paths."""

from __future__ import annotations

import json
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from megaparted.core.errors import (
    ERR_INVALID_DEVICE,
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_QUEUE_CONFLICT,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_TOOL_FAILED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.models import QueuedOp
from megaparted.core.ops_partition import (
    change_label_task,
    create_partition_task,
    delete_partition_task,
    format_partition_task,
    wipe_and_init_table,
)
from megaparted.core.ops_resize import resize_partition_task
from megaparted.core.queue_validator import validate_enqueue
from megaparted.core.safety import is_system_device, unmount_device
from megaparted.core.scanner import (
    parse_dumpe2fs_info,
    parse_ntfsinfo_used,
    parse_resize2fs_min_blocks,
    scan_all_disks,
)
from megaparted.workers.task_worker import execute_queued_op


@pytest.mark.parametrize(
    "payload",
    ["", "   ", "../nvme0n1", "sdb;touch /tmp/pwn", "sdb$(id)", "sdb\n", "/dev/sdb1", "sdb|cat"],
)
@patch("megaparted.core.safety.subprocess.run")
@patch("megaparted.core.ops_partition.subprocess.run")
@patch("megaparted.core.ops_resize.subprocess.run")
def test_adversarial_dev_names_never_invoke_subprocess(
    m_res: MagicMock, m_ops: MagicMock, m_saf: MagicMock, payload: str
) -> None:
    for fn in (
        lambda: format_partition_task(payload, "ext4", "X"),
        lambda: wipe_and_init_table(payload, "gpt"),
        lambda: change_label_task(payload, "ext4", "X"),
        lambda: delete_partition_task(payload),
        lambda: create_partition_task(payload, 1048576, 64, "ext4", "X"),
        lambda: resize_partition_task(payload, "sdb1", 64),
        lambda: unmount_device(payload),
        lambda: is_system_device(payload),
    ):
        with pytest.raises(DiskEngineError) as exc:
            fn()
        assert exc.value.code == ERR_INVALID_DEVICE

    m_res.assert_not_called()
    m_ops.assert_not_called()
    m_saf.assert_not_called()


@pytest.mark.parametrize("sys_mp", ["/", "/boot", "/boot/efi", "[SWAP]"])
@patch("megaparted.core.safety.subprocess.run")
@patch("megaparted.core.ops_partition.check_sudo_ready")
@patch("megaparted.core.ops_resize.check_sudo_ready")
def test_all_critical_mountpoints_lock_whole_disk(
    _s1: MagicMock, _s2: MagicMock, mock_run: MagicMock, sys_mp: str
) -> None:
    tree = {
        "blockdevices": [
            {
                "name": "sda",
                "mountpoints": [None],
                "children": [{"name": "sda1", "mountpoints": [sys_mp]}],
            }
        ]
    }
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "sda\n", ""),
        subprocess.CompletedProcess(["lsblk"], 0, json.dumps(tree), ""),
    ]
    with pytest.raises(DiskEngineError) as exc:
        delete_partition_task("sda2")
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED


@patch("megaparted.core.ops_partition.guard_not_system_device")
@patch("megaparted.core.ops_partition.check_sudo_ready")
@patch("megaparted.core.ops_partition.subprocess.run")
def test_boundary_sizes_and_wrong_disk_resize_rejected(
    mock_run: MagicMock, _s: MagicMock, _g: MagicMock
) -> None:
    mock_run.return_value = subprocess.CompletedProcess(["lsblk"], 0, "gpt\n", "")
    for fs, bad_mb in [("fat32", 0), ("fat32", -10), ("fat32", 35), ("ext4", 19), ("ntfs", 0)]:
        with pytest.raises(DiskEngineError) as exc:
            create_partition_task("sdb", 1048576, bad_mb, fs, "X", 200 * 1024 * 1024)
        assert exc.value.code == ERR_OUT_OF_BOUNDS

    with pytest.raises(DiskEngineError) as exc_fs:
        format_partition_task("sdb1", "btrfs", "NO")
    assert exc_fs.value.code == ERR_UNSUPPORTED_FS

    with pytest.raises(DiskEngineError) as exc_pt:
        wipe_and_init_table("sdb", "sun")
    assert exc_pt.value.code == ERR_INVALID_PTTYPE

    with pytest.raises(DiskEngineError) as exc_mismatch:
        resize_partition_task("sdb", "sdc1", 64)
    assert exc_mismatch.value.code == ERR_PART_NOT_FOUND

    with patch("megaparted.core.ops_resize.guard_not_system_device"), patch(
        "megaparted.core.ops_resize.check_sudo_ready"
    ):
        for bad_mb in (0, -5, 19):
            with pytest.raises(DiskEngineError) as exc_r:
                resize_partition_task("sdb", "sdb1", bad_mb)
            assert exc_r.value.code == ERR_OUT_OF_BOUNDS


def test_corrupt_cli_outputs_fail_closed() -> None:
    with pytest.raises(DiskEngineError) as e1:
        parse_dumpe2fs_info("Block count: 100\nFree blocks: 50\nBlock size: 0\n")
    assert e1.value.code == ERR_TOOL_FAILED

    with pytest.raises(DiskEngineError) as e2:
        parse_resize2fs_min_blocks("resize2fs 1.47.2 (1-Jan-2025)\nCorrupt superblock 9999\n")
    assert e2.value.code == ERR_TOOL_FAILED

    with pytest.raises(DiskEngineError) as e3:
        parse_ntfsinfo_used("Cluster Size: 0\nVolume Size in Clusters: 10\nFree Clusters: 5\n")
    assert e3.value.code == ERR_TOOL_FAILED

    with patch("megaparted.core.scanner.subprocess.run") as m_lsblk:
        m_lsblk.return_value = subprocess.CompletedProcess(["lsblk"], 0, "{not json", "")
        with pytest.raises(DiskEngineError) as e4:
            scan_all_disks()
        assert e4.value.code == ERR_TOOL_FAILED


@patch("megaparted.core.ops_resize.reload_kernel_partition_table")
@patch("megaparted.core.ops_resize.unmount_device")
@patch("megaparted.core.ops_resize.guard_not_system_device")
@patch("megaparted.core.ops_resize.check_sudo_ready")
@patch("megaparted.core.ops_resize.subprocess.run")
def test_resize_shrink_step3_failure_and_e2fsck_rc4_fail_fast(
    mock_run: MagicMock, _s: MagicMock, _g: MagicMock, _u: MagicMock, _r: MagicMock
) -> None:
    parted_out = (
        "BYT;\n/dev/sdb:209715200B:scsi:512:512:gpt:Test:;\n"
        "1:1048576B:105906175B:104857600B:ext4:data:;\n"
    )
    # e2fsck returns 4 (uncorrected errors) -> must stop before touching FS
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "ext4\n", ""),
        subprocess.CompletedProcess(["parted"], 0, parted_out, ""),
        subprocess.CompletedProcess(["e2fsck"], 4, "", "uncorrected errors"),
    ]
    with pytest.raises(DiskEngineError) as e_chk:
        resize_partition_task("sdb", "sdb1", 60)
    assert e_chk.value.code == ERR_TOOL_FAILED

    # Step 3 final fit fails -> must raise ERR_TOOL_FAILED, never silently pass
    dump_out = "Block count: 25600\nFree blocks: 24000\nBlock size: 4096\n"
    r2fs_p = "resize2fs 1.47.2\nEstimated minimum size of the filesystem: 2000\n"
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "ext4\n", ""),
        subprocess.CompletedProcess(["parted"], 0, parted_out, ""),
        subprocess.CompletedProcess(["e2fsck"], 0, "", ""),
        subprocess.CompletedProcess(["dumpe2fs"], 0, dump_out, ""),
        subprocess.CompletedProcess(["resize2fs"], 0, r2fs_p, ""),
        subprocess.CompletedProcess(["resize2fs"], 0, "", ""),
        subprocess.CompletedProcess(["parted"], 0, "", ""),
        subprocess.CompletedProcess(["resize2fs"], 1, "", "fit failed"),
    ]
    with pytest.raises(DiskEngineError) as e_fit:
        resize_partition_task("sdb", "sdb1", 60)
    assert e_fit.value.code == ERR_TOOL_FAILED


def test_unknown_queued_op_and_conflict_matrix_completeness() -> None:
    bad_op = QueuedOp(op_id="x", op_type="unknown", disk="sdb", partition=None, desc="?")  # type: ignore[arg-type]
    with pytest.raises(DiskEngineError) as exc:
        execute_queued_op(bad_op)
    assert exc.value.code == ERR_TOOL_FAILED

    op_del = QueuedOp(op_id="1", op_type="delete", disk="sdb", partition="sdb1", desc="del")
    op_wipe = QueuedOp(op_id="2", op_type="wipe_init", disk="sdb", partition=None, desc="wipe")
    with pytest.raises(DiskEngineError) as exc_q:
        validate_enqueue([op_del], op_wipe)
    assert exc_q.value.code == ERR_QUEUE_CONFLICT
