"""Foundation tests for version, typed error codes, and core dataclasses."""

from __future__ import annotations

import pytest

from megaparted import __version__
from megaparted.core.errors import (
    ALL_ERROR_CODES,
    ERR_CANCELLED,
    ERR_DEVICE_BUSY,
    ERR_INSUFFICIENT_FREE_DATA,
    ERR_INVALID_DEVICE,
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_PRIVILEGE_REQUIRED,
    ERR_QUEUE_CONFLICT,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_TOOL_FAILED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.models import (
    DiskInfo,
    OpResult,
    PartitionInfo,
    QueuedOp,
    ResizeBounds,
    format_bytes,
)


def test_version_and_error_codes() -> None:
    assert __version__ == "1.0.0"
    expected = {
        ERR_INVALID_DEVICE,
        ERR_SYSTEM_DISK_LOCKED,
        ERR_PRIVILEGE_REQUIRED,
        ERR_DEVICE_BUSY,
        ERR_UNSUPPORTED_FS,
        ERR_INVALID_PTTYPE,
        ERR_OUT_OF_BOUNDS,
        ERR_INSUFFICIENT_FREE_DATA,
        ERR_QUEUE_CONFLICT,
        ERR_PART_NOT_FOUND,
        ERR_TOOL_FAILED,
        ERR_CANCELLED,
    }
    assert expected == ALL_ERROR_CODES


def test_disk_engine_error_structure() -> None:
    err = DiskEngineError(ERR_SYSTEM_DISK_LOCKED, "OS disk locked")
    assert err.code == ERR_SYSTEM_DISK_LOCKED
    assert err.message == "OS disk locked"
    assert "[ERR_SYSTEM_DISK_LOCKED]" in str(err)

    with pytest.raises(ValueError):
        DiskEngineError("ERR_UNKNOWN_CODE", "invalid")


def test_format_bytes_and_models() -> None:
    assert format_bytes(0) == "0 B"
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024) == "1,0 KB"
    assert format_bytes(10 * 1024 * 1024) == "10,0 MB"
    assert format_bytes(2 * 1024**3) == "2,0 GB"
    assert format_bytes(3 * 1024**4) == "3,0 TB"

    part = PartitionInfo(
        name="sdb1",
        disk="sdb",
        is_unallocated=False,
        start_b=1048576,
        end_b=105906175,
        size=104857600,
        size_human="100.0 MB",
        fstype="ext4",
    )
    assert part.max_resize_bytes == part.size
    assert part.right_free_end_b == part.end_b
    assert part.left_free_start_b == part.start_b
    assert part.aligned_4k is True

    disk = DiskInfo(name="sdb", path="/dev/sdb", size=104857600, size_human="100.0 MB")
    bounds = ResizeBounds(
        supported=True,
        fstype="ext4",
        curr_bytes=100,
        used_bytes=20,
        min_bytes=40,
        max_bytes=100,
        curr_mb=100,
        min_mb=40,
        max_mb=100,
        can_shrink=True,
    )
    op = QueuedOp(op_id="op-1", op_type="format", disk="sdb", partition="sdb1", desc="Format")
    res = OpResult(op_id="op-1", status="ok", message="done")
    assert disk.layout == []
    assert bounds.can_shrink is True
    assert op.params == {}
    assert res.error_code is None
