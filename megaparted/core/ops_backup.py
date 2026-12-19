"""AOMEI v11.0 Backup/Restore (partclone/dd + zstd) and Clone Settings layout engine."""

from __future__ import annotations

import contextlib
import subprocess
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import IO

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.models import DiskInfo
from megaparted.core.safety import (
    guard_not_system_device,
    priv_prefix,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.tool_caps import PARTCLONE_MAP, find_tool

MIB = 1024 * 1024
_PARTCLONE_MAGIC = b"partclone-image"


def _stop_proc(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        with contextlib.suppress(OSError):
            proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(OSError):
                proc.kill()
            with contextlib.suppress(subprocess.TimeoutExpired, OSError):
                proc.wait(timeout=2)


def _read_tmp_err(fh: IO[bytes]) -> str:
    try:
        fh.seek(0)
        return fh.read(8192).decode(errors="replace").strip()
    except OSError:
        return ""


def build_backup_pipeline_argv(
    src_dev: str, fstype: str | None, out_file: Path
) -> tuple[list[str], list[str]]:
    """Build (reader_argv, zstd_argv) using partclone.<fs> when available else raw dd."""
    validate_dev_name(src_dev)
    dev_path = f"/dev/{src_dev}"
    pc_name = PARTCLONE_MAP.get((fstype or "").lower(), "")
    pc_bin = find_tool(pc_name) if pc_name else None
    if pc_bin:
        reader = [*priv_prefix(), pc_bin, "-c", "-s", dev_path]
    else:
        reader = [*priv_prefix(), "dd", f"if={dev_path}", "bs=4M", "status=none"]
    zstd_bin = find_tool("zstd") or "zstd"
    zstd = [zstd_bin, "-T0", "-3", "-f", "-o", str(out_file)]
    return reader, zstd


def _detect_zst_partclone_image(img_p: Path, zstd_bin: str) -> bool:
    """Peek first 16 decompressed bytes of a .zst archive to detect partclone-image magic."""
    proc: subprocess.Popen[bytes] | None = None
    try:
        proc = subprocess.Popen(
            [zstd_bin, "-dc", str(img_p)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        head = proc.stdout.read(len(_PARTCLONE_MAGIC)) if proc.stdout else b""
        return head.startswith(_PARTCLONE_MAGIC)
    except OSError:
        return False
    finally:
        if proc and proc.stdout:
            with contextlib.suppress(OSError):
                proc.stdout.close()
        _stop_proc(proc)


def build_restore_writer_argv(target_dev: str, is_partclone: bool) -> list[str]:
    """Build restore sink command (partclone.restore for partclone streams, dd for raw images)."""
    validate_dev_name(target_dev)
    dev_path = f"/dev/{target_dev}"
    if is_partclone:
        pc_rest = find_tool("partclone.restore")
        if not pc_rest:
            raise DiskEngineError(
                ERR_TOOL_FAILED,
                "partclone.restore is required to restore this partclone backup image.",
            )
        return [*priv_prefix(), pc_rest, "-s", "-", "-o", dev_path]
    return [*priv_prefix(), "dd", f"of={dev_path}", "bs=4M", "conv=fsync", "status=none"]


def _run_two_stage_pipe(
    cmd1: list[str],
    cmd2: list[str],
    cancel_ev: threading.Event | None,
) -> tuple[bool, int, int, str]:
    """Run cmd1 | cmd2 with temp-file stderr (zero 64KB deadlock) and mid-run cancel polling."""
    p1: subprocess.Popen[bytes] | None = None
    p2: subprocess.Popen[bytes] | None = None
    with tempfile.TemporaryFile() as err1, tempfile.TemporaryFile() as err2:
        try:
            p1 = subprocess.Popen(cmd1, stdout=subprocess.PIPE, stderr=err1)
            p2 = subprocess.Popen(
                cmd2, stdin=p1.stdout, stdout=subprocess.DEVNULL, stderr=err2
            )
            if p1.stdout is not None:
                p1.stdout.close()
            while p2.poll() is None:
                if cancel_ev is not None and cancel_ev.is_set():
                    _stop_proc(p2)
                    _stop_proc(p1)
                    return True, -15, -15, ""
                with contextlib.suppress(subprocess.TimeoutExpired):
                    p2.wait(timeout=0.2)
            rc1 = p1.wait(timeout=10) if p1.poll() is None else p1.returncode
            rc2 = p2.returncode
            msg = _read_tmp_err(err2) or _read_tmp_err(err1)
            return False, int(rc1 or 0), int(rc2 or 0), msg
        finally:
            _stop_proc(p2)
            _stop_proc(p1)


def backup_device_image(
    dev_name: str,
    fstype: str | None,
    out_file: str | Path,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> str:
    """Create compressed zstd image of a disk or partition (read-only allowed on OS disk)."""
    validate_dev_name(dev_name)
    raw = str(out_file).strip()
    if not raw:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Backup output file path cannot be empty.")
    out_p = Path(raw).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if not find_tool("zstd"):
        raise DiskEngineError(ERR_TOOL_FAILED, "zstd is required for compressed backups.")
    if cancel_ev is not None and cancel_ev.is_set():
        return f"Backup of /dev/{dev_name} cancelled."

    reader_cmd, zstd_cmd = build_backup_pipeline_argv(dev_name, fstype, out_p)
    if progress_cb:
        progress_cb(10, f"Imaging /dev/{dev_name} -> {out_p.name}...")

    try:
        cancelled, rc_r, rc_z, err = _run_two_stage_pipe(reader_cmd, zstd_cmd, cancel_ev)
    except (OSError, subprocess.TimeoutExpired) as exc:
        with contextlib.suppress(OSError):
            out_p.unlink(missing_ok=True)
        raise DiskEngineError(ERR_TOOL_FAILED, f"Backup execution failed: {exc}") from exc

    if cancelled:
        with contextlib.suppress(OSError):
            out_p.unlink(missing_ok=True)
        return f"Backup of /dev/{dev_name} cancelled."
    if rc_r != 0 or rc_z != 0:
        with contextlib.suppress(OSError):
            out_p.unlink(missing_ok=True)
        raise DiskEngineError(ERR_TOOL_FAILED, f"Backup pipeline failed: {err}")
    if progress_cb:
        progress_cb(100, f"Saved {out_p.name}")
    return f"Created compressed backup image: {out_p}"


def restore_device_image(
    img_file: str | Path,
    target_dev: str,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> str:
    """Restore a compressed .zst image (partclone or raw) to a non-OS disk or partition."""
    validate_dev_name(target_dev)
    guard_not_system_device(target_dev)
    raw = str(img_file).strip()
    if not raw:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Image file path cannot be empty.")
    img_p = Path(raw).resolve()
    if not img_p.is_file():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Image file not found: {img_p}")
    zstd_bin = find_tool("zstd")
    if not zstd_bin:
        raise DiskEngineError(ERR_TOOL_FAILED, "zstd is required to restore compressed images.")
    if cancel_ev is not None and cancel_ev.is_set():
        return "Restore cancelled before writing."

    is_pc = _detect_zst_partclone_image(img_p, zstd_bin)
    w_cmd = build_restore_writer_argv(target_dev, is_partclone=is_pc)
    unmount_device(target_dev)
    if progress_cb:
        mode_lbl = "partclone" if is_pc else "raw dd"
        progress_cb(15, f"Restoring {img_p.name} ({mode_lbl}) -> /dev/{target_dev}...")
    z_cmd = [zstd_bin, "-dc", str(img_p)]
    try:
        cancelled, rc_z, rc_w, err = _run_two_stage_pipe(z_cmd, w_cmd, cancel_ev)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Restore command failed: {exc}") from exc

    if cancelled:
        return f"Restore to /dev/{target_dev} cancelled."
    if rc_z != 0 or rc_w != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Restore failed: {err}")
    if progress_cb:
        progress_cb(100, f"Restored /dev/{target_dev}")
    return f"Restored {img_p.name} to /dev/{target_dev}."


def compute_clone_layout(
    source_disk: DiskInfo, target_size_b: int, mode: str
) -> list[dict[str, object]]:
    """Compute target partition sizes for AOMEI Clone Settings (without_resizing / fit / edit)."""
    parts = [p for p in source_disk.layout if not p.is_unallocated]
    if not parts:
        return []
    usable_mb = max(32, (target_size_b // MIB) - 2)
    src_sum_mb = sum(max(1, p.size // MIB) for p in parts)
    if mode == "without_resizing" and src_sum_mb > usable_mb:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS, "Target disk is smaller than source partitions without resizing."
        )

    out: list[dict[str, object]] = []
    if mode == "fit_entire_disk":
        # Keep small EFI/boot (<1 GB) fixed and scale data/OS partitions proportionally
        fixed = [p for p in parts if (p.size // MIB) <= 1024]
        scalable = [p for p in parts if (p.size // MIB) > 1024] or parts
        fixed_mb = sum(max(1, p.size // MIB) for p in fixed if p not in scalable)
        rem_mb = max(len(scalable) * 32, usable_mb - fixed_mb)
        scal_sum = max(1, sum(max(1, p.size // MIB) for p in scalable))
        for p in parts:
            cur_mb = max(1, p.size // MIB)
            new_mb = round((cur_mb / scal_sum) * rem_mb) if p in scalable else cur_mb
            out.append({
                "name": p.name, "fstype": p.fstype or "RAW", "label": p.label or "",
                "old_size_mb": cur_mb, "new_size_mb": max(32, new_mb),
            })
        return out

    for p in parts:
        cur_mb = max(1, p.size // MIB)
        out.append({
            "name": p.name, "fstype": p.fstype or "RAW", "label": p.label or "",
            "old_size_mb": cur_mb, "new_size_mb": cur_mb,
        })
    return out
