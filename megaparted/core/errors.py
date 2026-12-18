"""Typed domain errors and exact machine-readable error codes for MegaParted."""

from __future__ import annotations

ERR_INVALID_DEVICE = "ERR_INVALID_DEVICE"
ERR_SYSTEM_DISK_LOCKED = "ERR_SYSTEM_DISK_LOCKED"
ERR_PRIVILEGE_REQUIRED = "ERR_PRIVILEGE_REQUIRED"
ERR_DEVICE_BUSY = "ERR_DEVICE_BUSY"
ERR_UNSUPPORTED_FS = "ERR_UNSUPPORTED_FS"
ERR_INVALID_PTTYPE = "ERR_INVALID_PTTYPE"
ERR_OUT_OF_BOUNDS = "ERR_OUT_OF_BOUNDS"
ERR_INSUFFICIENT_FREE_DATA = "ERR_INSUFFICIENT_FREE_DATA"
ERR_QUEUE_CONFLICT = "ERR_QUEUE_CONFLICT"
ERR_PART_NOT_FOUND = "ERR_PART_NOT_FOUND"
ERR_TOOL_FAILED = "ERR_TOOL_FAILED"
ERR_CANCELLED = "ERR_CANCELLED"

ALL_ERROR_CODES: frozenset[str] = frozenset(
    {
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
)


class DiskEngineError(Exception):
    """Structured error carrying an exact machine code and human message."""

    def __init__(self, code: str, message: str) -> None:
        if code not in ALL_ERROR_CODES:
            raise ValueError(f"Unknown error code: {code}")
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")
