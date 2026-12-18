"""Immutable and structured data models for disks, partitions, resize bounds, and queue ops."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

OpType = Literal["format", "create", "resize", "label", "delete", "wipe_init"]
OpStatus = Literal["ok", "failed", "cancelled"]
PtType = Literal["gpt", "msdos", "none"]


def format_bytes(num_bytes: int) -> str:
    """Format a non-negative byte count into a human-readable binary unit string."""
    value = max(0, int(num_bytes))
    units = (
        (1024**4, "TB"),
        (1024**3, "GB"),
        (1024**2, "MB"),
        (1024, "KB"),
    )
    for factor, suffix in units:
        if value >= factor:
            return f"{value / factor:.1f} {suffix}"
    return f"{value} B"


@dataclass
class PartitionInfo:
    """Physical partition or unallocated gap segment on a disk."""

    name: str
    disk: str
    is_unallocated: bool
    start_b: int
    end_b: int
    size: int
    size_human: str
    fstype: str | None = None
    label: str | None = None
    mountpoints: list[str] = field(default_factory=list)
    is_system: bool = False
    fs_used: int | None = None
    max_resize_bytes: int = 0
    right_free_end_b: int = 0

    def __post_init__(self) -> None:
        if self.max_resize_bytes == 0 and not self.is_unallocated:
            self.max_resize_bytes = self.size
        if self.right_free_end_b == 0:
            self.right_free_end_b = self.end_b


@dataclass
class DiskInfo:
    """Physical storage block device with partition table and full layout."""

    name: str
    path: str
    size: int
    size_human: str
    model: str | None = None
    serial: str | None = None
    tran: str | None = None
    pttype: str | None = None
    is_usb: bool = False
    is_system: bool = False
    layout: list[PartitionInfo] = field(default_factory=list)


@dataclass(frozen=True)
class ResizeBounds:
    """Calculated safe shrink and expand limits for a partition."""

    supported: bool
    fstype: str
    curr_bytes: int
    used_bytes: int | None
    min_bytes: int
    max_bytes: int
    curr_mb: int
    min_mb: int
    max_mb: int
    can_shrink: bool
    reason: str = ""


@dataclass
class QueuedOp:
    """Pending disk mutation queued by the operator before physical apply."""

    op_id: str
    op_type: OpType
    disk: str
    partition: str | None
    desc: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OpResult:
    """Outcome of a single queued operation after QueueWorker execution."""

    op_id: str
    status: OpStatus
    message: str
    error_code: str | None = None
