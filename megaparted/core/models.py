"""Structured data models for disks, partitions, virtual staging, diagnostics, and queue ops."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

OpType = Literal[
    "format",
    "create",
    "resize",
    "move",
    "split",
    "merge",
    "allocate",
    "label",
    "flags",
    "delete",
    "wipe_init",
    "convert_pt",
]
OpStatus = Literal["ok", "failed", "cancelled"]


def format_int_id(value: int) -> str:
    """Format integer with dot thousands separator (e.g. 476940 -> '476.940')."""
    return f"{int(value):,}".replace(",", ".")


def format_dec_id(value: float, decimals: int = 1) -> str:
    """Format decimal number in Indonesian style: dot thousands, comma decimal."""
    raw = f"{value:,.{decimals}f}"
    return raw.replace(",", "_").replace(".", ",").replace("_", ".")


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
            return f"{format_dec_id(value / factor, 1)} {suffix}"
    return f"{format_int_id(value)} B"



def format_pttype(pttype: str | None) -> str:
    """Normalize parted/lsblk partition table type ('dos'/'msdos' -> 'MBR', 'gpt' -> 'GPT')."""
    low = (pttype or "").strip().lower()
    if low in {"dos", "msdos"}:
        return "MBR"
    if not low or low == "none":
        return "RAW"
    return low.upper()


def format_temp(temp_c: int | None, unit: str = "C") -> str:
    """Format integer Celsius temperature into '°C' or '°F' (or '-' when unavailable)."""
    if not isinstance(temp_c, int):
        return "-"
    if "f" in (unit or "C").strip().lower():
        return f"{round(temp_c * 9 / 5 + 32)}°F"
    return f"{temp_c}°C"


@dataclass
class PartitionInfo:
    """Physical or virtually staged partition / unallocated gap segment on a disk."""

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
    left_free_start_b: int = 0
    flags: list[str] = field(default_factory=list)
    is_virtual: bool = False
    pending_tag: str = ""
    aligned_4k: bool = True

    def __post_init__(self) -> None:
        if self.max_resize_bytes == 0 and not self.is_unallocated:
            self.max_resize_bytes = self.size
        if self.right_free_end_b == 0:
            self.right_free_end_b = self.end_b
        if self.left_free_start_b == 0:
            self.left_free_start_b = self.start_b
        self.aligned_4k = (self.start_b % 4096) == 0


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
    smart_status: str = ""
    pending_tag: str = ""
    temp_c: int | None = None
    bus_type: str = ""
    firmware: str = ""
    power_on_hours: int | None = None
    power_on_count: int | None = None
    is_ssd: bool = False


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


@dataclass(frozen=True)
class SmartHealthInfo:
    """Parsed S.M.A.R.T. health telemetry for a SATA or NVMe disk."""

    disk: str
    model: str
    serial: str
    health_passed: bool | None
    temperature_c: int | None
    power_on_hours: int | None
    wear_percent: int | None
    reallocated_sectors: int | None
    pending_sectors: int | None
    uncorrectable_sectors: int | None
    summary: str
    attributes: list[tuple[str, str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class FsCheckResult:
    """Outcome of a filesystem check or repair pass."""

    partition: str
    fstype: str
    ok: bool
    repaired: bool
    summary: str
    output: str


@dataclass(frozen=True)
class SurfaceTestProgress:
    """Streaming progress snapshot for read-only surface bad-block scan."""

    disk: str
    percent: float
    blocks_done: int
    blocks_total: int
    bad_blocks: int
    speed_mbs: float
    block_states: list[int]
    finished: bool = False
    cancelled: bool = False
    summary: str = ""
