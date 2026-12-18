"""Regression tests proving root-cause fixes from the deep functional audit."""

from __future__ import annotations

import json
import subprocess
from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtGui import QCloseEvent

from megaparted.core.errors import (
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_TOOL_FAILED,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.ops_partition import change_label_task, create_partition_task
from megaparted.core.ops_resize import resize_partition_task
from megaparted.core.safety import is_system_device
from megaparted.core.scanner import scan_all_disks
from megaparted.ui.dialogs_size import CreateDialog
from megaparted.ui.main_window import MainWindow


@patch("megaparted.core.ops_partition.reload_kernel_partition_table")
@patch("megaparted.core.ops_partition.unmount_device")
@patch("megaparted.core.safety.is_system_device", return_value=False)
@patch("megaparted.core.ops_partition.check_sudo_ready")
@patch("megaparted.core.ops_partition.subprocess.run")
def test_fat32_empty_label_uses_reset_flag(
    mock_run: MagicMock,
    _sudo: MagicMock,
    _sys: MagicMock,
    _umount: MagicMock,
    _reload: MagicMock,
) -> None:
    mock_run.return_value = subprocess.CompletedProcess(["fatlabel"], 0, "", "")
    change_label_task("sdb1", "fat32", "")
    mock_run.assert_called_once_with(
        ["sudo", "-n", "fatlabel", "-r", "/dev/sdb1"],
        capture_output=True,
        text=True,
    )


@patch("megaparted.core.safety.subprocess.run")
def test_is_system_device_fails_closed_on_lsblk_error_or_oserror(mock_run: MagicMock) -> None:
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "\n", ""),
        subprocess.CompletedProcess(["lsblk"], 1, "", "I/O error"),
    ]
    with pytest.raises(DiskEngineError) as exc1:
        is_system_device("sdb")
    assert exc1.value.code == ERR_TOOL_FAILED

    mock_run.reset_mock()
    mock_run.side_effect = FileNotFoundError("lsblk missing")
    with pytest.raises(DiskEngineError) as exc2:
        is_system_device("sdb")
    assert exc2.value.code == ERR_TOOL_FAILED


@patch("megaparted.core.ops_resize.guard_not_system_device")
@patch("megaparted.core.ops_resize.check_sudo_ready")
@patch("megaparted.core.ops_resize.subprocess.run")
def test_resize_missing_device_reports_part_not_found_and_oserror_typed(
    mock_run: MagicMock, _sudo: MagicMock, _guard: MagicMock
) -> None:
    mock_run.return_value = subprocess.CompletedProcess(["lsblk"], 32, "", "not a block device")
    with pytest.raises(DiskEngineError) as exc_nf:
        resize_partition_task("sdb", "sdb1", 64)
    assert exc_nf.value.code == ERR_PART_NOT_FOUND

    mock_run.side_effect = FileNotFoundError("lsblk missing")
    with pytest.raises(DiskEngineError) as exc_os:
        resize_partition_task("sdb", "sdb1", 64)
    assert exc_os.value.code == ERR_TOOL_FAILED


@patch("megaparted.core.ops_partition.guard_not_system_device")
@patch("megaparted.core.ops_partition.check_sudo_ready")
@patch("megaparted.core.ops_partition.subprocess.run")
def test_create_rejects_negative_start_and_aligned_under_minimum(
    mock_run: MagicMock, _sudo: MagicMock, _guard: MagicMock
) -> None:
    mock_run.return_value = subprocess.CompletedProcess(["lsblk"], 0, "gpt\n", "")
    with pytest.raises(DiskEngineError) as exc_neg:
        create_partition_task("sdb", -1024, 64, "ext4", "X", 200 * 1024 * 1024)
    assert exc_neg.value.code == ERR_OUT_OF_BOUNDS

    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "gpt\n", ""),
        subprocess.CompletedProcess(
            ["lsblk"], 0, json.dumps({"blockdevices": [{"name": "sdb", "children": []}]}), ""
        ),
    ]
    with pytest.raises(DiskEngineError) as exc_align:
        create_partition_task("sdb", 17408, 36, "fat32", "BOOT", 38273023)
    assert exc_align.value.code == ERR_OUT_OF_BOUNDS


@patch("megaparted.core.scanner.subprocess.run")
def test_scanner_falls_back_to_lsblk_partitions_when_parted_fails(mock_run: MagicMock) -> None:
    lsblk_data = {
        "blockdevices": [
            {
                "name": "sdb",
                "path": "/dev/sdb",
                "size": 100 * 1024 * 1024,
                "type": "disk",
                "pttype": "gpt",
                "children": [
                    {
                        "name": "sdb1",
                        "type": "part",
                        "size": 80 * 1024 * 1024,
                        "fstype": "ext4",
                        "label": "DATA",
                        "mountpoints": [None],
                    }
                ],
            }
        ]
    }
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, json.dumps(lsblk_data), ""),
        subprocess.CompletedProcess(["parted"], 1, "", "sudo denied"),
    ]
    disks = scan_all_disks()
    assert len(disks) == 1
    assert len(disks[0].layout) == 1
    assert disks[0].layout[0].name == "sdb1"


@pytest.mark.usefixtures("qt_app")
def test_create_dialog_accounts_for_1mib_alignment() -> None:
    # Gap from 17408 B to 38273023 B is 36.5 MiB raw, but only 35 MiB after 1 MiB alignment
    gap = PartitionInfo(
        name="Unallocated", disk="sdb", is_unallocated=True,
        start_b=17408, end_b=38273023, size=38273023 - 17408 + 1, size_human="36.5 MB",
    )
    dlg = CreateDialog(gap)
    assert dlg._max_mb == 35
    fat_idx = dlg.combo_fs.findData("fat32")
    assert fat_idx >= 0
    dlg.combo_fs.setCurrentIndex(fat_idx)
    assert dlg.btn_ok.isEnabled() is False
    dlg.close()


@pytest.mark.usefixtures("qt_app")
def test_close_blocked_while_queue_worker_running_and_notice_persists() -> None:
    disk = DiskInfo(
        name="sdb", path="/dev/sdb", size=500 * 1024 * 1024, size_human="500.0 MB", pttype="gpt"
    )
    win = MainWindow(auto_scan=False)
    win.load_disks([disk])

    # Notice banner persists across subsequent background scan completion
    win.banners.show_notice("Apply stopped [ERR_DEVICE_BUSY]: busy", is_error=True)
    win._on_scan_finished([disk], "")
    assert win.banners.notice_banner.isHidden() is False
    assert "ERR_DEVICE_BUSY" in win.banners.lbl_notice.text()

    # Reject closing window while QueueWorker is actively writing to disk
    fake_worker = MagicMock()
    fake_worker.isRunning.return_value = True
    win._queue_worker = fake_worker
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert ev.isAccepted() is False
    win._queue_worker = None
    win.close()

    # Dependent op removal blocked safely
    win2 = MainWindow(auto_scan=False)
    win2.load_disks([disk])
    assert win2.enqueue_op(
        QueuedOp(
            "c1", "create", "sdb", None, "Create",
            {"virtual_id": "virt:sdb:1", "start_b": 1048576, "size_mb": 100, "fs_type": "ext4"},
        )
    )
    assert win2.enqueue_op(
        QueuedOp("l1", "label", "sdb", "virt:sdb:1", "Label", {"fs_type": "ext4", "new_label": "X"})
    )
    win2.remove_queued_op("c1")
    assert [o.op_id for o in win2.staging.pending_ops] == ["c1", "l1"]
    win2.close()


def test_virtual_engine_convert_mbr_and_nonadjacent_merge_blocked() -> None:
    from megaparted.core.errors import ERR_OUT_OF_BOUNDS, DiskEngineError
    from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp, format_pttype
    from megaparted.core.scanner import MIB
    from megaparted.core.virtual_engine import simulate_layout

    p1 = PartitionInfo("sdb1", "sdb", False, 1 * MIB, 101 * MIB - 1, 100 * MIB, "100 MB", "ext4")
    p2 = PartitionInfo("sdb2", "sdb", False, 101 * MIB, 201 * MIB - 1, 100 * MIB, "100 MB", "ext4")
    p3 = PartitionInfo("sdb3", "sdb", False, 201 * MIB, 301 * MIB - 1, 100 * MIB, "100 MB", "ext4")
    d = DiskInfo("sdb", "/dev/sdb", 400 * MIB, "400 MB", "Test", pttype="gpt", layout=[p1, p2, p3])

    op_c = QueuedOp("1", "convert_pt", "sdb", None, "MBR", {"target_pttype": "msdos"})
    sim = simulate_layout([d], [op_c])
    assert format_pttype(sim[0].pttype) == "MBR"

    bad_merge = QueuedOp("2", "merge", "sdb", "sdb1", "Bad merge", {"donor": "sdb3"})
    with pytest.raises(DiskEngineError) as exc:
        simulate_layout([d], [bad_merge])
    assert exc.value.code == ERR_OUT_OF_BOUNDS


def test_smart_spinbox_endpoints_split_floor_and_dialog_done_hook() -> None:
    from PyQt6.QtWidgets import QApplication

    from megaparted.core.models import PartitionInfo, ResizeBounds
    from megaparted.core.scanner import MIB
    from megaparted.ui.dialogs_base import ThemedDialog
    from megaparted.ui.split_slider import SplitDialog
    from megaparted.ui.unit_controls import SmartSizeSpinBox

    _app = QApplication.instance() or QApplication([])
    sp = SmartSizeSpinBox("GB")
    sp.set_mb_range(180, 476939)
    sp.set_mb_value(476939)
    sp.stepDown()
    sp.stepUp()
    assert sp.mb_value() == 476939
    sp.set_mb_value(180)
    assert sp.mb_value() == 180

    part = PartitionInfo("sdb1", "sdb", False, 1 * MIB, 501 * MIB - 1, 500 * MIB, "500 MB", "ext4")
    full_b = ResizeBounds(
        True, "ext4", 500 * MIB, 495 * MIB, 500 * MIB, 500, 495, 500, True, 480 * MIB
    )
    sdlg = SplitDialog(part, full_b)
    assert sdlg.btn_ok.isEnabled() is False
    sdlg.close()

    cleaned: list[str] = []

    class _Probe(ThemedDialog):
        def _cleanup_before_close(self) -> bool:
            cleaned.append("ok")
            return True

    _Probe("probe").accept()
    _Probe("probe2").reject()
    assert len(cleaned) == 2
