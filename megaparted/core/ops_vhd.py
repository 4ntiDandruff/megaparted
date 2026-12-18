"""AOMEI Virtual Disk (VHD/VHDX/IMG/QCOW2) create, attach & detach engine via qemu-img/losetup."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.safety import priv_prefix

_VHD_FMTS: frozenset[str] = frozenset({"raw", "vpc", "vhdx", "qcow2"})
_VDEV_RE = re.compile(r"^/dev/(?:loop\d+|nbd\d+)$")


def create_virtual_disk(path: str | Path, size_mb: int, fmt: str = "raw") -> Path:
    """Create a raw IMG, VHD (vpc), VHDX, or QCOW2 virtual disk image."""
    clean_fmt = fmt.strip().lower()
    if clean_fmt not in _VHD_FMTS:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Unsupported virtual disk format: {fmt}")
    if not (1 <= size_mb <= 2_097_152):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Virtual disk size must be 1 MB .. 2 TB.")

    out = Path(path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if clean_fmt == "raw":
        with out.open("wb") as fh:
            fh.truncate(size_mb * 1024 * 1024)
        return out

    if not shutil.which("qemu-img"):
        raise DiskEngineError(ERR_TOOL_FAILED, "qemu-img is required for VHD/VHDX/QCOW2 creation.")
    res = subprocess.run(
        ["qemu-img", "create", "-f", clean_fmt, str(out), f"{size_mb}M"],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"qemu-img create failed: {res.stderr.strip()}")
    return out


def attach_virtual_disk(path: str | Path) -> str:
    """Attach .img via losetup or .vhd/.vhdx/.qcow2 via qemu-nbd and return device path."""
    p = Path(path).resolve()
    if not p.is_file():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Virtual disk image not found: {p}")

    ext = p.suffix.lower()
    if ext in {".vhd", ".vhdx", ".qcow2"}:
        if not shutil.which("qemu-nbd"):
            raise DiskEngineError(ERR_TOOL_FAILED, "qemu-nbd is required to attach VHD/QCOW2.")
        subprocess.run([*priv_prefix(), "modprobe", "nbd", "max_part=16"], capture_output=True)
        dev = "/dev/nbd0"
        res = subprocess.run(
            [*priv_prefix(), "qemu-nbd", f"--connect={dev}", str(p)],
            capture_output=True, text=True,
        )
        if res.returncode != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"qemu-nbd attach failed: {res.stderr.strip()}")
        return dev

    res = subprocess.run(
        [*priv_prefix(), "losetup", "--find", "--show", "--partscan", str(p)],
        capture_output=True, text=True,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise DiskEngineError(ERR_TOOL_FAILED, f"losetup attach failed: {res.stderr.strip()}")
    return res.stdout.strip()


def list_attached_virtual_disks() -> list[tuple[str, str]]:
    """Return active [(device_path, backing_file)] loop virtual disks."""
    try:
        res = subprocess.run(["losetup", "-J"], capture_output=True, text=True, timeout=5)
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout).get("loopdevices", [])
        return [
            (str(d.get("name") or ""), str(d.get("back-file") or ""))
            for d in data
            if d.get("name") and d.get("back-file")
        ]
    except (OSError, json.JSONDecodeError, subprocess.TimeoutExpired):
        return []


def detach_virtual_disk(dev_path: str) -> str:
    """Cleanly detach an active /dev/loopN or /dev/nbdN virtual block device."""
    clean = dev_path.strip()
    if not _VDEV_RE.match(clean):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Invalid virtual disk device: {dev_path}")
    if clean.startswith("/dev/nbd"):
        res = subprocess.run(
            [*priv_prefix(), "qemu-nbd", "--disconnect", clean],
            capture_output=True, text=True,
        )
    else:
        res = subprocess.run(
            [*priv_prefix(), "losetup", "-d", clean], capture_output=True, text=True
        )
    if res.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Detach {clean} failed: {res.stderr.strip()}")
    return f"Detached virtual disk {clean}."
