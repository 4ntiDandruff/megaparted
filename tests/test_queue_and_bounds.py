"""TDD tests for queue conflict matrix and safe resize bounds calculation."""

from __future__ import annotations

import pytest

from megaparted.core.errors import ERR_QUEUE_CONFLICT, DiskEngineError
from megaparted.core.models import PartitionInfo, QueuedOp
from megaparted.core.queue_validator import validate_enqueue
from megaparted.core.scanner import get_resize_bounds


def _op(
    op_type: str,
    disk: str = "sdb",
    part: str | None = "sdb1",
    params: dict | None = None,
) -> QueuedOp:
    return QueuedOp(
        op_id="op-test",
        op_type=op_type,  # type: ignore[arg-type]
        disk=disk,
        partition=part,
        desc=f"{op_type} {part or disk}",
        params=params or {},
    )


def test_queue_blocks_anything_with_wipe_on_same_disk() -> None:
    wipe = _op("wipe_init", disk="sdb", part=None, params={"pttype": "gpt"})
    fmt = _op("format", disk="sdb", part="sdb1")
    with pytest.raises(DiskEngineError) as exc1:
        validate_enqueue([wipe], fmt)
    assert exc1.value.code == ERR_QUEUE_CONFLICT

    with pytest.raises(DiskEngineError) as exc2:
        validate_enqueue([fmt], wipe)
    assert exc2.value.code == ERR_QUEUE_CONFLICT

    # Different disk is allowed
    validate_enqueue([wipe], _op("format", disk="sdc", part="sdc1"))


def test_queue_blocks_ops_with_delete_and_duplicates() -> None:
    delete_op = _op("delete", disk="sdb", part="sdb1")
    for other_type in ("format", "resize", "label", "delete"):
        with pytest.raises(DiskEngineError) as exc:
            validate_enqueue([delete_op], _op(other_type, disk="sdb", part="sdb1"))
        assert exc.value.code == ERR_QUEUE_CONFLICT

    # Format + Resize mix on same partition forbidden
    with pytest.raises(DiskEngineError) as exc_mix:
        validate_enqueue(
            [_op("format", disk="sdb", part="sdb1")],
            _op("resize", disk="sdb", part="sdb1"),
        )
    assert exc_mix.value.code == ERR_QUEUE_CONFLICT

    # Duplicate label on same partition forbidden
    with pytest.raises(DiskEngineError) as exc_dup:
        validate_enqueue(
            [_op("label", disk="sdb", part="sdb1")],
            _op("label", disk="sdb", part="sdb1"),
        )
    assert exc_dup.value.code == ERR_QUEUE_CONFLICT


def test_queue_blocks_two_geometry_ops_on_same_disk_but_allows_safe_combos() -> None:
    create_op = _op(
        "create", disk="sdb", part=None, params={"start_b": 1048576, "max_end_b": 200000000}
    )
    resize_op = _op("resize", disk="sdb", part="sdb1")
    delete_op = _op("delete", disk="sdb", part="sdb2")

    with pytest.raises(DiskEngineError) as exc1:
        validate_enqueue([create_op], resize_op)
    assert exc1.value.code == ERR_QUEUE_CONFLICT

    with pytest.raises(DiskEngineError) as exc2:
        validate_enqueue([resize_op], delete_op)
    assert exc2.value.code == ERR_QUEUE_CONFLICT

    # Label on untouched sdb2 alongside create on sdb is safe
    validate_enqueue([create_op], _op("label", disk="sdb", part="sdb2"))
    # Geometry ops on DIFFERENT disks are safe
    validate_enqueue([resize_op], _op("delete", disk="sdc", part="sdc1"))


def test_resize_bounds_disables_shrink_when_used_unknown() -> None:
    part = PartitionInfo(
        name="sdb1",
        disk="sdb",
        is_unallocated=False,
        start_b=1048576,
        end_b=105906175,
        size=100 * 1024 * 1024,
        size_human="100.0 MB",
        fstype="ext4",
        fs_used=None,
        max_resize_bytes=200 * 1024 * 1024,
    )
    bounds = get_resize_bounds(part, probe_used=False)
    assert bounds.supported is True
    assert bounds.can_shrink is False
    assert bounds.min_mb == 100
    assert bounds.max_mb == 200


def test_resize_bounds_with_known_used_bytes_adds_16mib_headroom() -> None:
    part = PartitionInfo(
        name="sdb1",
        disk="sdb",
        is_unallocated=False,
        start_b=1048576,
        end_b=105906175,
        size=100 * 1024 * 1024,
        size_human="100.0 MB",
        fstype="ntfs",
        fs_used=30 * 1024 * 1024,
        max_resize_bytes=150 * 1024 * 1024,
    )
    bounds = get_resize_bounds(part, probe_used=False)
    assert bounds.supported is True
    assert bounds.can_shrink is True
    assert bounds.min_mb == 46
    assert bounds.curr_mb == 100
    assert bounds.max_mb == 150


def test_resize_bounds_rejects_unsupported_fs() -> None:
    part = PartitionInfo(
        name="sdb1",
        disk="sdb",
        is_unallocated=False,
        start_b=1048576,
        end_b=105906175,
        size=100 * 1024 * 1024,
        size_human="100.0 MB",
        fstype="exfat",
        fs_used=10 * 1024 * 1024,
        max_resize_bytes=100 * 1024 * 1024,
    )
    bounds = get_resize_bounds(part, probe_used=False)
    assert bounds.supported is False
