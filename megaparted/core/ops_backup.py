"""AOMEI v11.0 Backup/Restore (partclone/dd + zstd) and Clone Settings layout engine."""

from __future__ import annotations

import contextlib
import shutil
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.models import DiskInfo
from megaparted.core.safety import (
    guard_not_system_device,
    priv_prefix,
    unmount_device,
    validate_dev_name,
)

MIB = 1024 * 1024

_PARTCLONE_MAP: dict[str, str] = {
    "ext2": "partclone.ext2",
    "ext3": "partclone.ext3",
    "ext4": "partclone.ext4",
    "ntfs": "partclone.ntfs",
    "fat32": "partclone.fat32",
    "vfat": "partclone.fat32",
    "btrfs": "partclone.btrfs",
    "exfat": "partclone.exfat",
}


def build_backup_pipeline_argv(
    src_dev: str, fstype: str | None, out_file: Path
) -> tuple[list[str], list[str]]:
    """Build (reader_argv, zstd_argv) using partclone.<fs> when available else raw dd."""
    validate_dev_name(src_dev)
    dev_path = f"/dev/{src_dev}"
    pc_bin = _PARTCLONE_MAP.get((fstype or "").lower(), "")
    if pc_bin and shutil.which(pc_bin):
        reader = [*priv_prefix(), pc_bin, "-c", "-s", dev_path]
    else:
        reader = [*priv_prefix(), "dd", f"if={dev_path}", "bs=4M", "status=none"]
    zstd = ["zstd", "-T0", "-3", "-f", "-o", str(out_file)]
    return reader, zstd


def backup_device_image(
    dev_name: str,
    fstype: str | None,
    out_file: str | Path,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> str:
    """Create compressed zstd image of a disk or partition (read-only allowed on OS disk)."""
    validate_dev_name(dev_name)
    out_p = Path(out_file).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if not shutil.which("zstd"):
        raise DiskEngineError(ERR_TOOL_FAILED, "zstd is required for compressed backups.")

    reader_cmd, zstd_cmd = build_backup_pipeline_argv(dev_name, fstype, out_p)
    if progress_cb:
        progress_cb(10, f"Imaging /dev/{dev_name} -> {out_p.name}...")

    p_read: subprocess.Popen[bytes] | None = None
    p_zstd: subprocess.Popen[bytes] | None = None
    try:
        p_read = subprocess.Popen(reader_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p_zstd = subprocess.Popen(
            zstd_cmd, stdin=p_read.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        assert p_read.stdout is not None
        p_read.stdout.close()
        while p_zstd.poll() is None:
            if cancel_ev is not None and cancel_ev.is_set():
                p_read.terminate()
                p_zstd.terminate()
                with contextlib.suppress(OSError):
                    out_p.unlink(missing_ok=True)
                return f"Backup of /dev/{dev_name} cancelled."
            with contextlib.suppress(subprocess.TimeoutExpired):
                p_zstd.wait(timeout=0.3)
        rc_r = p_read.wait(timeout=5)
        rc_z = p_zstd.returncode
        if rc_r != 0 or rc_z != 0:
            err = (p_zstd.stderr.read() if p_zstd.stderr else b"").decode(errors="replace")
            with contextlib.suppress(OSError):
                out_p.unlink(missing_ok=True)
            raise DiskEngineError(ERR_TOOL_FAILED, f"Backup pipeline failed: {err.strip()}")
    except OSError as exc:
        with contextlib.suppress(OSError):
            out_p.unlink(missing_ok=True)
        raise DiskEngineError(ERR_TOOL_FAILED, f"Backup execution failed: {exc}") from exc
    if progress_cb:
        progress_cb(100, f"Saved {out_p.name}")
    return f"Created compressed backup image: {out_p}"


def restore_device_image(
    img_file: str | Path,
    target_dev: str,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> str:
    """Restore a compressed .zst image to a non-OS disk or partition (hard OS-disk guard)."""
    validate_dev_name(target_dev)
    guard_not_system_device(target_dev)
    img_p = Path(img_file).resolve()
    if not img_p.is_file():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Image file not found: {img_p}")
    if not shutil.which("zstd"):
        raise DiskEngineError(ERR_TOOL_FAILED, "zstd is required to restore compressed images.")
    if cancel_ev is not None and cancel_ev.is_set():
        return "Restore cancelled before writing."

    unmount_device(target_dev)
    if progress_cb:
        progress_cb(15, f"Restoring {img_p.name} -> /dev/{target_dev}...")
    z_cmd = ["zstd", "-dc", str(img_p)]
    w_cmd = [*priv_prefix(), "dd", f"of=/dev/{target_dev}", "bs=4M", "conv=fsync", "status=none"]
    try:
        p_z = subprocess.Popen(z_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p_w = subprocess.Popen(
            w_cmd, stdin=p_z.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        assert p_z.stdout is not None
        p_z.stdout.close()
        rc_w = p_w.wait()
        rc_z = p_z.wait()
        if rc_z != 0 or rc_w != 0:
            err = (p_w.stderr.read() if p_w.stderr else b"").decode(errors="replace")
            raise DiskEngineError(ERR_TOOL_FAILED, f"Restore failed: {err.strip()}")
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Restore command failed: {exc}") from exc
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
