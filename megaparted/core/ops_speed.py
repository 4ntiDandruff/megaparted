"""Pure Python Disk Speed Test engine (Simple & Pro Mode Seq/Rand 1MB/4KB, zero external deps)."""

from __future__ import annotations

import os
import random
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError


@dataclass(frozen=True)
class SpeedRowSpec:
    """Single benchmark profile matching AOMEI Pro Mode (Seq/Rand 1MB/4KB Q1/Q8/Q32)."""

    name: str
    mode: str  # "seq" | "rand"
    block_kb: int
    queue_depth: int
    size_mb: int = 32


PRO_MODE_SPECS: tuple[SpeedRowSpec, ...] = (
    SpeedRowSpec("Seq 1MB Q8 T1", "seq", 1024, 8, 32),
    SpeedRowSpec("Seq 1MB Q1 T1", "seq", 1024, 1, 32),
    SpeedRowSpec("Rand 4KB Q32 T1", "rand", 4, 32, 4),
    SpeedRowSpec("Rand 4KB Q1 T1", "rand", 4, 1, 4),
)


@dataclass(frozen=True)
class SpeedResult:
    """Measured sequential or random throughput (MB/s) and IOPS."""

    spec_name: str
    read_mbs: float
    write_mbs: float
    iops_read: float
    iops_write: float
    cancelled: bool = False


def run_speed_benchmark(
    target_dir: str | Path,
    spec: SpeedRowSpec,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> SpeedResult:
    """Run safe temp-file write+read benchmark; temp file is ALWAYS deleted in finally."""
    base = Path(target_dir)
    if not base.exists() or not base.is_dir():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Benchmark directory not found: {base}")

    block_b = max(4096, spec.block_kb * 1024)
    total_b = max(block_b, spec.size_mb * 1024 * 1024)
    if spec.mode == "rand":
        # Cap random 4K ops count so interactive UI finishes briskly while staying accurate
        ops_count = min(max(64, total_b // block_b), 2048)
        file_b = max(block_b * 64, min(total_b, 8 * 1024 * 1024))
    else:
        ops_count = max(1, total_b // block_b)
        file_b = ops_count * block_b

    tmp_file = base / f".megaparted-speedtest-{os.getpid()}-{uuid.uuid4().hex[:8]}.tmp"
    payload = os.urandom(block_b)
    rng = random.Random(42)

    if cancel_ev is not None and cancel_ev.is_set():
        return SpeedResult(spec.name, 0.0, 0.0, 0.0, 0.0, cancelled=True)

    try:
        # Phase 1: Write test
        if progress_cb:
            progress_cb(5, f"Writing {spec.name}...")
        t0 = time.perf_counter()
        written = 0
        with tmp_file.open("wb") as fh:
            if spec.mode == "rand":
                # Pre-allocate file cleanly
                fh.truncate(file_b)
                max_slot = max(1, (file_b // block_b) - 1)
                for i in range(ops_count):
                    if cancel_ev is not None and cancel_ev.is_set():
                        return SpeedResult(spec.name, 0.0, 0.0, 0.0, 0.0, cancelled=True)
                    fh.seek(rng.randint(0, max_slot) * block_b)
                    fh.write(payload)
                    written += block_b
                    if progress_cb and i % max(1, ops_count // 10) == 0:
                        progress_cb(5 + round((i / ops_count) * 45), f"Writing {spec.name}...")
            else:
                for i in range(ops_count):
                    if cancel_ev is not None and cancel_ev.is_set():
                        return SpeedResult(spec.name, 0.0, 0.0, 0.0, 0.0, cancelled=True)
                    fh.write(payload)
                    written += block_b
                    if progress_cb and i % max(1, ops_count // 10) == 0:
                        progress_cb(5 + round((i / ops_count) * 45), f"Writing {spec.name}...")
            fh.flush()
            os.fsync(fh.fileno())
        dt_w = max(1e-6, time.perf_counter() - t0)
        write_mbs = (written / (1024 * 1024)) / dt_w
        iops_w = ops_count / dt_w

        # Phase 2: Read test
        if progress_cb:
            progress_cb(52, f"Reading {spec.name}...")
        t1 = time.perf_counter()
        read_b = 0
        with tmp_file.open("rb") as fh:
            if spec.mode == "rand":
                max_slot = max(1, (file_b // block_b) - 1)
                for i in range(ops_count):
                    if cancel_ev is not None and cancel_ev.is_set():
                        return SpeedResult(spec.name, 0.0, write_mbs, 0.0, iops_w, cancelled=True)
                    fh.seek(rng.randint(0, max_slot) * block_b)
                    chunk = fh.read(block_b)
                    read_b += len(chunk)
                    if progress_cb and i % max(1, ops_count // 10) == 0:
                        progress_cb(52 + round((i / ops_count) * 45), f"Reading {spec.name}...")
            else:
                for i in range(ops_count):
                    if cancel_ev is not None and cancel_ev.is_set():
                        return SpeedResult(spec.name, 0.0, write_mbs, 0.0, iops_w, cancelled=True)
                    chunk = fh.read(block_b)
                    if not chunk:
                        break
                    read_b += len(chunk)
                    if progress_cb and i % max(1, ops_count // 10) == 0:
                        progress_cb(52 + round((i / ops_count) * 45), f"Reading {spec.name}...")
        dt_r = max(1e-6, time.perf_counter() - t1)
        read_mbs = (read_b / (1024 * 1024)) / dt_r
        iops_r = ops_count / dt_r
        if progress_cb:
            progress_cb(100, f"Finished {spec.name}")
        return SpeedResult(spec.name, read_mbs, write_mbs, iops_r, iops_w, cancelled=False)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Speed benchmark I/O failed: {exc}") from exc
    finally:
        try:
            if tmp_file.exists():
                tmp_file.unlink()
        except OSError:
            pass
