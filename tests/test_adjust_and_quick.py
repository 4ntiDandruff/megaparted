"""TDD tests for Task 4: 1-Click Adjust Space, Quick Partition, Pending Ops & Progress UI."""

from __future__ import annotations

import pytest

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_SYSTEM_DISK_LOCKED, DiskEngineError
from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp

MIB = 1024 * 1024


def _make_disk(is_system: bool = False, pttype: str = "gpt") -> DiskInfo:
    p1 = PartitionInfo(
        name="sdb1", disk="sdb", is_unallocated=False,
        start_b=1 * MIB, end_b=401 * MIB - 1, size=400 * MIB, size_human="400,0 MB",
        fstype="ext4", label="SYS", fs_used=100 * MIB,
    )
    p2 = PartitionInfo(
        name="sdb2", disk="sdb", is_unallocated=False,
        start_b=401 * MIB, end_b=901 * MIB - 1, size=500 * MIB, size_human="500,0 MB",
        fstype="ext4", label="DATA", fs_used=100 * MIB,
    )
    gap = PartitionInfo(
        name="Unallocated", disk="sdb", is_unallocated=True,
        start_b=901 * MIB, end_b=1000 * MIB - 1, size=99 * MIB, size_human="99,0 MB",
    )
    p1.max_resize_bytes = p1.size
    p2.max_resize_bytes = p2.size + gap.size
    p2.right_free_end_b = gap.end_b
    return DiskInfo(
        name="sdb", path="/dev/sdb", size=1000 * MIB, size_human="1,0 GB",
        model="Test SSD", pttype=pttype, tran="usb", is_usb=True,
        is_system=is_system, layout=[p1, p2, gap],
    )


def test_quick_partition_plan_os_lock_mbr_guard_and_lock_distribution() -> None:
    from megaparted.core.ops_quick import (
        QuickPartitionItem,
        QuickPartitionSpec,
        distribute_quick_sizes,
        plan_quick_partition_ops,
    )

    # Lock/unlock proportional remainder math
    items = [
        QuickPartitionItem(1, 200, "ext4", "OS", locked=True),
        QuickPartitionItem(2, 100, "ext4", "DATA", locked=False),
        QuickPartitionItem(3, 100, "ntfs", "BACK", locked=False),
    ]
    dist = distribute_quick_sizes(1000, items)
    assert dist[0].size_mb == 200
    assert dist[1].size_mb + dist[2].size_mb == 800
    assert dist[1].size_mb == 400 and dist[2].size_mb == 400

    # OS disk MUST be refused
    os_disk = _make_disk(is_system=True)
    with pytest.raises(DiskEngineError) as exc:
        plan_quick_partition_ops(os_disk, QuickPartitionSpec("gpt", True, dist))
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    # MBR > 4 partitions MUST be refused
    usb = _make_disk(is_system=False)
    five = [QuickPartitionItem(i, 150, "ext4", f"P{i}") for i in range(1, 6)]
    with pytest.raises(DiskEngineError) as exc2:
        plan_quick_partition_ops(usb, QuickPartitionSpec("msdos", True, five))
    assert exc2.value.code == ERR_OUT_OF_BOUNDS

    # Valid GPT 3-partition plan stages wipe_init + 3 aligned creates
    fit = distribute_quick_sizes(998, items)
    ops = plan_quick_partition_ops(usb, QuickPartitionSpec("gpt", True, fit))
    assert len(ops) == 4
    assert ops[0].op_type == "wipe_init"
    assert [o.op_type for o in ops[1:]] == ["create", "create", "create"]
    assert ops[1].params["start_b"] == 1 * MIB
    assert ops[2].params["start_b"] > ops[1].params["start_b"]


def test_one_click_adjust_space_neighbor_steal_and_os_lock() -> None:
    from megaparted.core.ops_quick import plan_one_click_adjust_ops

    os_disk = _make_disk(is_system=True)
    with pytest.raises(DiskEngineError) as exc:
        plan_one_click_adjust_ops(os_disk, os_disk.layout[0], 500, os_disk.layout[1])
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    usb = _make_disk(is_system=False)
    p1, p2 = usb.layout[0], usb.layout[1]
    ops = plan_one_click_adjust_ops(usb, p1, 550, p2)
    assert len(ops) == 1
    assert ops[0].op_type == "allocate"
    assert ops[0].params["donor"] == "sdb2"
    assert ops[0].params["alloc_mb"] == 150

    # Shrink directly emits resize
    ops_sh = plan_one_click_adjust_ops(usb, p1, 300, p2)
    assert len(ops_sh) == 1
    assert ops_sh[0].op_type == "resize"
    assert ops_sh[0].params["new_size_mb"] == 300


@pytest.mark.usefixtures("qt_app")
def test_task4_dialogs_quick_adjust_pending_and_progress() -> None:
    from megaparted.ui.dialogs_adjust import OneClickAdjustDialog
    from megaparted.ui.dialogs_base import ConfirmApplyDialog
    from megaparted.ui.dialogs_ops import FormatDialog
    from megaparted.ui.dialogs_quick import QuickPartitionDialog
    from megaparted.ui.progress_dialog import ExecutionProgressDialog

    usb = _make_disk(is_system=False)
    p1 = usb.layout[0]

    adj = OneClickAdjustDialog(usb, p1)
    assert adj.windowTitle() == "1-Click Adjust Space"
    adj.set_target_size_mb(520)
    ops = adj.planned_ops()
    assert len(ops) == 1 and ops[0].op_type == "allocate"
    adj.close()

    qdlg = QuickPartitionDialog(usb)
    qdlg.set_partition_count(3)
    assert len(qdlg.current_items()) == 3
    qops = qdlg.planned_ops()
    assert len(qops) == 4 and qops[0].op_type == "wipe_init"
    qdlg.close()

    fdlg = FormatDialog(p1)
    assert fdlg.combo_cluster.count() >= 4
    assert fdlg.chk_wipe.isChecked() is False
    fdlg.close()

    cdlg = ConfirmApplyDialog([QueuedOp("1", "label", "sdb", "sdb1", "Label sdb1", {})])
    assert cdlg.chk_check_before.isChecked() is True
    cdlg.close()

    pdlg = ExecutionProgressDialog(2)
    assert pdlg.pbar_current is not None
    assert pdlg.chk_shutdown.isChecked() is False
    pdlg.close()
