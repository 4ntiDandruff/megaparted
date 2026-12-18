"""Low-level LC_ALL=C streaming runners and parsers for ddrescue and partclone."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass

from megaparted.core.errors import ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.safety import priv_prefix
from megaparted.core.tool_caps import find_tool

DDR_PCT_RE = re.compile(r"pct rescued:\s*(\d+(?:\.\d+)?)%")
DDR_RATE_RE = re.compile(r"(?:average|current) rate:\s*(\d+(?:\.\d+)?)\s*([kMG]?B)/s")
DDR_RESCUED_RE = re.compile(r"rescued:\s*([0-9.]+\s*[kMGT]?B)")
DDR_BAD_RE = re.compile(r"bad areas:\s*(\d+)")
PC_PCT_RE = re.compile(r"Completed:\s*(\d+(?:\.\d+)?)%")
PC_RATE_RE = re.compile(r"Rate:\s*(\d+(?:\.\d+)?)\s*([kMG]?B)/min")


@dataclass(frozen=True)
class CloneProgress:
    """Live cloning telemetry for Disk Clone and Partition Clone."""

    percent: float
    speed_mbs: float
    rescued_human: str
    bad_areas: int
    mode: str
    finished: bool = False
    cancelled: bool = False
    summary: str = ""


def _to_mbs(val: float, unit: str, per_min: bool = False) -> float:
    scale = {"B": 1 / (1024 * 1024), "kB": 1 / 1024, "MB": 1.0, "GB": 1024.0}.get(unit, 1.0)
    return (val * scale) / 60.0 if per_min else val * scale


def parse_ddrescue_chunk(text: str) -> tuple[float, float, str, int]:
    """Extract (percent, speed_mbs, rescued_str, bad_areas) from LC_ALL=C ddrescue output."""
    pct = float(m.group(1)) if (m := DDR_PCT_RE.search(text)) else 0.0
    speed = _to_mbs(float(m.group(1)), m.group(2)) if (m := DDR_RATE_RE.search(text)) else 0.0
    rescued = m.group(1).strip() if (m := DDR_RESCUED_RE.search(text)) else "0 B"
    bad = int(m.group(1)) if (m := DDR_BAD_RE.search(text)) else 0
    return min(100.0, pct), speed, rescued, bad


def parse_partclone_line(line: str) -> tuple[float, float]:
    """Extract (percent, speed_mbs) from LC_ALL=C partclone progress output."""
    pct = float(m.group(1)) if (m := PC_PCT_RE.search(line)) else 0.0
    speed = (
        _to_mbs(float(m.group(1)), m.group(2), per_min=True)
        if (m := PC_RATE_RE.search(line))
        else 0.0
    )
    return min(100.0, pct), speed


def _c_env() -> dict[str, str]:
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    return env


def cleanup_root_dir(path: str) -> None:
    """Remove a temp directory that may contain root-owned files created via sudo."""
    subprocess.run([*priv_prefix(), "rm", "-rf", path], capture_output=True)


def stream_ddrescue(
    src_dev: str,
    dst_dev: str,
    retries: int,
    on_progress: Callable[[CloneProgress], None],
    cancel_event: threading.Event,
    mode_label: str,
) -> CloneProgress:
    """Run ddrescue streaming live progress and supporting clean SIGTERM cancellation."""
    ddrescue_bin = find_tool("ddrescue")
    if not ddrescue_bin:
        raise DiskEngineError(ERR_TOOL_FAILED, "ddrescue is not installed (install gddrescue).")
    tmp_dir = tempfile.mkdtemp(prefix="mp_clone_", dir="/tmp")
    mapfile = os.path.join(tmp_dir, "clone.map")
    cmd = [
        *priv_prefix(), ddrescue_bin, "-f", "-r", str(max(0, int(retries))),
        f"/dev/{src_dev}", f"/dev/{dst_dev}", mapfile,
    ]
    pct, speed, rescued, bad, cancelled = 0.0, 0.0, "0 B", 0, False
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, bufsize=1, env=_c_env(),
        )
        assert proc.stdout is not None
        chunk = ""
        while True:
            if cancel_event.is_set():
                cancelled = True
                proc.terminate()
                break
            ch = proc.stdout.read(1)
            if not ch:
                break
            chunk += ch
            if ch in {"\r", "\n"} and ("pct rescued:" in chunk or "Finished" in chunk):
                p, sp, rs, bd = parse_ddrescue_chunk(chunk)
                if p > 0 or rs != "0 B":
                    pct, speed, rescued, bad = p, sp, rs, bd
                    on_progress(CloneProgress(pct, speed, rescued, bad, mode_label))
                chunk = ""
        try:
            rc = proc.wait(timeout=5 if cancelled else None)
        except subprocess.TimeoutExpired:
            proc.kill()
            rc = proc.wait(timeout=3)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
        if not cancelled and rc != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"ddrescue exited with code {rc}.")
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to run ddrescue: {exc}") from exc
    finally:
        cleanup_root_dir(tmp_dir)

    if not cancelled:
        pct = 100.0
    summary = (
        "Clone cancelled by operator."
        if cancelled
        else f"Cloned /dev/{src_dev} -> /dev/{dst_dev} ({rescued}, {bad} bad area(s))."
    )
    final = CloneProgress(pct, speed, rescued, bad, mode_label, True, cancelled, summary)
    on_progress(final)
    return final


def stream_partclone(
    pc_bin: str,
    src_part: str,
    dst_part: str,
    on_progress: Callable[[CloneProgress], None],
    cancel_event: threading.Event,
) -> CloneProgress:
    """Run partclone.<fs> device-to-device smart clone streaming live progress."""
    tmp_dir = tempfile.mkdtemp(prefix="mp_pclone_", dir="/tmp")
    logfile = os.path.join(tmp_dir, "partclone.log")
    cmd = [
        *priv_prefix(), pc_bin, "-b", "-f", "1",
        "-s", f"/dev/{src_part}", "-o", f"/dev/{dst_part}", "-L", logfile, "--force",
    ]
    pct, speed, cancelled = 0.0, 0.0, False
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, bufsize=1, env=_c_env(),
        )
        assert proc.stdout is not None
        line = ""
        while True:
            if cancel_event.is_set():
                cancelled = True
                proc.terminate()
                break
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch in {"\r", "\n"}:
                if "Completed:" in line:
                    pct, speed = parse_partclone_line(line)
                    on_progress(CloneProgress(pct, speed, f"{pct:.1f}%", 0, "Smart (partclone)"))
                line = ""
            else:
                line += ch
        try:
            rc = proc.wait(timeout=5 if cancelled else None)
        except subprocess.TimeoutExpired:
            proc.kill()
            rc = proc.wait(timeout=3)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
        if not cancelled and rc != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"partclone exited with code {rc}.")
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to run partclone: {exc}") from exc
    finally:
        cleanup_root_dir(tmp_dir)

    if not cancelled:
        pct = 100.0
    summary = (
        "Partition clone cancelled by operator."
        if cancelled
        else f"Smart-cloned /dev/{src_part} -> /dev/{dst_part} via partclone."
    )
    final = CloneProgress(
        pct, speed, f"{pct:.0f}%", 0, "Smart (partclone)", True, cancelled, summary
    )
    on_progress(final)
    return final
