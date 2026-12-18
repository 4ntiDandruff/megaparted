"""Core disk inspection, safety guards, queue validation, and block operations."""

from megaparted.core.errors import (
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

__all__ = [
    "DiskEngineError",
    "DiskInfo",
    "OpResult",
    "PartitionInfo",
    "QueuedOp",
    "ResizeBounds",
    "format_bytes",
    "ERR_INVALID_DEVICE",
    "ERR_SYSTEM_DISK_LOCKED",
    "ERR_PRIVILEGE_REQUIRED",
    "ERR_DEVICE_BUSY",
    "ERR_UNSUPPORTED_FS",
    "ERR_INVALID_PTTYPE",
    "ERR_OUT_OF_BOUNDS",
    "ERR_INSUFFICIENT_FREE_DATA",
    "ERR_QUEUE_CONFLICT",
    "ERR_PART_NOT_FOUND",
    "ERR_TOOL_FAILED",
]
