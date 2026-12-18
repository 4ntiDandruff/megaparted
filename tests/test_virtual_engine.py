"""TDD tests for AOMEI Virtual Staging Engine, privilege prefix, and pkexec fallback."""

from __future__ import annotations

import pytest

from megaparted.core.errors import (
    ERR_OUT_OF_BOUNDS,
    ERR_QUEUE_CONFLICT,
    ERR_SYSTEM_DISK_LOCKED,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.safety import build_pkexec_relaunch_argv, is_root, priv_prefix
from megaparted.core.virtual_engine import (
    is_virtual_part_name,
    simulate_layout,
    validate_staged_op,
)

MIB = 1024 * 1024


def _sample_disk(
    name: str = "sdb",
    pttype: str | None = "gpt",
    size_mb: int = 1000,
    is_system: bool = False,
) -> DiskInfo:
    p1_start = 1 * MIB
    p1_end = 401 * MIB - 1
    gap_start = 401 * MIB
    gap_end = size_mb * MIB - 1
    p1 = PartitionInfo(
        name=f"{name}1",
        disk=name,
        is_unallocated=False,
        start_b=p1_start,
        end_b=p1_end,
        size=p1_end - p1_start + 1,
        size_human="400.0 MB",
        fstype="ext4",
        label="DATA",
        fs_used=50 * MIB,
        max_resize_bytes=(gap_end - p1_start + 1),
        right_free_end_b=gap_end,
    )
    gap = PartitionInfo(
        name="Unallocated",
        disk=name,
        is_unallocated=True,
        start_b=gap_start,
        end_b=gap_end,
        size=gap_end - gap_start + 1,
        size_human="599.0 MB",
        label="Unallocated",
    )
    return DiskInfo(
        name=name,
        path=f"/dev/{name}",
        size=size_mb * MIB,
        size_human=f"{size_mb}.0 MB",
        model="Test SSD",
        pttype=pttype,
        is_system=is_system,
        layout=[p1, gap],
    )


def _op(
    op_id: str,
    op_type: str,
    disk: str = "sdb",
    part: str | None = None,
    params: dict | None = None,
) -> QueuedOp:
    return QueuedOp(
        op_id=op_id,
        op_type=op_type,  # type: ignore[arg-type]
        disk=disk,
        partition=part,
        desc=f"{op_type} {part or disk}",
        params=params or {},
    )


def test_privilege_prefix_and_pkexec_argv(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("megaparted.core.safety.os.geteuid", lambda: 0)
    assert is_root() is True
    assert priv_prefix() == []

    monkeypatch.setattr("megaparted.core.safety.os.geteuid", lambda: 1000)
    assert is_root() is False
    assert priv_prefix() == ["sudo", "-n"]

    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XAUTHORITY", "/tmp/xauth_test")
    argv = build_pkexec_relaunch_argv()
    assert argv[0] == "pkexec"
    assert "env" in argv
    assert "DISPLAY=:0" in argv
    assert "-m" in argv and "megaparted" in argv


def test_virtual_chain_delete_create_two_parts_label_flags() -> None:
    disks = [_sample_disk("sdb", pttype="gpt", size_mb=1000)]
    ops = [
        _op("1", "delete", "sdb", "sdb1"),
        _op(
            "2",
            "create",
            "sdb",
            None,
            {
                "virtual_id": "virt:sdb:1",
                "start_b": 1 * MIB,
                "size_mb": 300,
                "fs_type": "ext4",
                "label": "BOOT",
                "max_end_b": 1000 * MIB - 1,
            },
        ),
        _op(
            "3",
            "create",
            "sdb",
            None,
            {
                "virtual_id": "virt:sdb:2",
                "start_b": 301 * MIB,
                "size_mb": 400,
                "fs_type": "ntfs",
                "label": "WIN",
                "max_end_b": 1000 * MIB - 1,
            },
        ),
        _op("4", "label", "sdb", "virt:sdb:2", {"fs_type": "ntfs", "new_label": "STORAGE"}),
        _op("5", "flags", "sdb", "virt:sdb:1", {"flags": ["boot", "esp"]}),
    ]

    sim = simulate_layout(disks, ops)
    layout = sim[0].layout
    real_parts = [p for p in layout if not p.is_unallocated]
    free_gaps = [p for p in layout if p.is_unallocated]

    assert len(real_parts) == 2
    assert is_virtual_part_name(real_parts[0].name)
    assert real_parts[0].label == "BOOT"
    assert real_parts[0].flags == ["boot", "esp"]
    assert real_parts[1].label == "STORAGE"
    assert real_parts[1].fstype == "ntfs"
    assert len(free_gaps) == 1
    assert free_gaps[0].start_b == 701 * MIB
    # Original real_disks must remain unmutated
    assert disks[0].layout[0].name == "sdb1"


def test_virtual_blocks_os_disk_and_mbr_limits() -> None:
    os_disks = [_sample_disk("nvme0n1", is_system=True)]
    with pytest.raises(DiskEngineError) as exc_os:
        validate_staged_op(os_disks, [], _op("1", "delete", "nvme0n1", "nvme0n11"))
    assert exc_os.value.code == ERR_SYSTEM_DISK_LOCKED

    mbr_disk = _sample_disk("sdb", pttype="dos", size_mb=1000)
    ops: list[QueuedOp] = []
    # Already has 1 partition; adding 3 more reaches 4 primary MBR limit
    for idx in range(3):
        op = _op(
            f"c{idx}",
            "create",
            "sdb",
            None,
            {
                "virtual_id": f"virt:sdb:{idx + 1}",
                "start_b": (401 + idx * 100) * MIB,
                "size_mb": 100,
                "fs_type": "ext4",
                "label": f"P{idx}",
                "max_end_b": 1000 * MIB - 1,
            },
        )
        validate_staged_op([mbr_disk], ops, op)
        ops.append(op)

    fifth = _op(
        "c4",
        "create",
        "sdb",
        None,
        {
            "virtual_id": "virt:sdb:4",
            "start_b": 701 * MIB,
            "size_mb": 100,
            "fs_type": "ext4",
            "label": "P4",
            "max_end_b": 1000 * MIB - 1,
        },
    )
    with pytest.raises(DiskEngineError) as exc_mbr:
        validate_staged_op([mbr_disk], ops, fifth)
    assert exc_mbr.value.code == ERR_OUT_OF_BOUNDS


def test_virtual_split_merge_move_convert_and_allocate() -> None:
    disks = [_sample_disk("sdb", pttype="gpt", size_mb=1000)]

    # Split sdb1 (400MB) into 200MB + 200MB virtual
    split_op = _op(
        "s1",
        "split",
        "sdb",
        "sdb1",
        {
            "keep_size_mb": 200,
            "new_fs": "ntfs",
            "new_label": "SPLIT2",
            "virtual_id": "virt:sdb:1",
        },
    )
    sim1 = validate_staged_op(disks, [], split_op)
    parts1 = [p for p in sim1[0].layout if not p.is_unallocated]
    assert len(parts1) == 2
    assert parts1[0].size == 200 * MIB
    assert parts1[1].name == "virt:sdb:1"
    assert parts1[1].size == 200 * MIB

    # Move virt:sdb:1 right by 100 MiB and resize to 250 MiB
    move_op = _op(
        "m1",
        "move",
        "sdb",
        "virt:sdb:1",
        {"new_start_b": 301 * MIB, "new_size_mb": 250},
    )
    sim2 = validate_staged_op(disks, [split_op], move_op)
    parts2 = [p for p in sim2[0].layout if not p.is_unallocated]
    assert parts2[1].start_b == 301 * MIB
    assert parts2[1].size == 250 * MIB
    # Unallocated gap now exists between parts2[0] and parts2[1]
    assert any(g.is_unallocated and g.start_b == 201 * MIB for g in sim2[0].layout)

    # Convert GPT -> MBR works (2 partitions, <2 TiB)
    conv_op = _op("cv1", "convert_pt", "sdb", None, {"target_pttype": "msdos"})
    sim3 = validate_staged_op(disks, [split_op, move_op], conv_op)
    assert sim3[0].pttype == "msdos"

    # Merge sdb1 with adjacent unallocated gap [201..301)
    merge_gap = _op(
        "mg1",
        "merge",
        "sdb",
        "sdb1",
        {"donor": "Unallocated", "gap_start_b": 201 * MIB, "gap_end_b": 301 * MIB - 1},
    )
    sim4 = validate_staged_op(disks, [split_op, move_op, conv_op], merge_gap)
    parts4 = [p for p in sim4[0].layout if not p.is_unallocated]
    assert parts4[0].size == 300 * MIB

    # Reject acting on a nonexistent/deleted partition
    del_op = _op("d1", "delete", "sdb", "sdb1")
    with pytest.raises(DiskEngineError) as exc_nf:
        validate_staged_op(disks, [del_op], _op("f1", "format", "sdb", "sdb1", {"fs_type": "ext4"}))
    assert exc_nf.value.code == ERR_QUEUE_CONFLICT
