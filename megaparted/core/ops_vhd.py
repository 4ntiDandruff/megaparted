"""AOMEI Virtual Disk (VHD/VHDX/IMG/QCOW2) create, attach & detach engine via qemu-img/losetup."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.safety import priv_prefix
from megaparted.core.tool_caps import find_tool

_VHD_FMTS: frozenset[str] = frozenset({"raw", "vpc", "vhdx", "qcow2"})
_VDEV_RE = re.compile(r"^/dev/(?:loop\d+|nbd\d+)$")
SYS_BLOCK_ROOT = Path("/sys/block")


def _find_free_nbd() -> str:
    """Return the first unused /dev/nbd0..15 device slot by inspecting sysfs pid files."""
    for idx in range(16):
        pid_file = SYS_BLOCK_ROOT / f"nbd{idx}" / "pid"
        if not pid_file.is_file():
            return f"/dev/nbd{idx}"
    raise DiskEngineError(ERR_TOOL_FAILED, "All /dev/nbd0..15 virtual disk slots are busy.")


def _nbd_backing_label(pid_txt: str) -> str:
    """Best-effort extract backing image path from /proc/<pid>/cmdline for an active qemu-nbd."""
    try:
        raw = Path(f"/proc/{int(pid_txt)}/cmdline").read_bytes().split(b"\x00")
        args = [a.decode("utf-8", errors="replace") for a in raw if a]
        for tok in reversed(args):
            if not tok.startswith("-") and tok not in {"qemu-nbd", "sudo"} and "/" in tok:
                return tok
    except (OSError, ValueError):
        pass
    return f"(qemu-nbd pid {pid_txt})"


def create_virtual_disk(path: str | Path, size_mb: int, fmt: str = "raw") -> Path:
    """Create a raw IMG, VHD (vpc), VHDX, or QCOW2 virtual disk image."""
    raw_path = str(path).strip()
    if not raw_path:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Virtual disk output path cannot be empty.")
    clean_fmt = fmt.strip().lower()
    if clean_fmt not in _VHD_FMTS:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Unsupported virtual disk format: {fmt}")
    if not (1 <= size_mb <= 2_097_152):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Virtual disk size must be 1 MB .. 2 TB.")

    out = Path(raw_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if clean_fmt == "raw":
        with out.open("wb") as fh:
            fh.truncate(size_mb * 1024 * 1024)
        return out

    qimg = find_tool("qemu-img")
    if not qimg:
        raise DiskEngineError(ERR_TOOL_FAILED, "qemu-img is required for VHD/VHDX/QCOW2 creation.")
    res = subprocess.run(
        [qimg, "create", "-f", clean_fmt, str(out), f"{size_mb}M"],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"qemu-img create failed: {res.stderr.strip()}")
    return out


def attach_virtual_disk(path: str | Path) -> str:
    """Attach .img via losetup or .vhd/.vhdx/.qcow2 via qemu-nbd and return device path."""
    raw_path = str(path).strip()
    if not raw_path:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Virtual disk image path cannot be empty.")
    p = Path(raw_path).resolve()
    if not p.is_file():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Virtual disk image not found: {p}")

    ext = p.suffix.lower()
    if ext in {".vhd", ".vhdx", ".qcow2"}:
        qnbd = find_tool("qemu-nbd")
        if not qnbd:
            raise DiskEngineError(ERR_TOOL_FAILED, "qemu-nbd is required to attach VHD/QCOW2.")
        subprocess.run([*priv_prefix(), "modprobe", "nbd", "max_part=16"], capture_output=True)
        dev = _find_free_nbd()
        res = subprocess.run(
            [*priv_prefix(), qnbd, f"--connect={dev}", str(p)],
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
    """Return active [(device_path, backing_file)] loop and NBD virtual disks."""
    out: list[tuple[str, str]] = []
    try:
        res = subprocess.run(["losetup", "-J"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0 and res.stdout.strip():
            out.extend(
                (str(d["name"]), str(d["back-file"]))
                for d in json.loads(res.stdout).get("loopdevices", [])
                if d.get("name") and d.get("back-file")
            )
    except (OSError, json.JSONDecodeError, subprocess.TimeoutExpired):
        pass

    for idx in range(16):
        pid_file = SYS_BLOCK_ROOT / f"nbd{idx}" / "pid"
        if pid_file.is_file():
            try:
                pid_txt = pid_file.read_text(encoding="utf-8").strip()
            except OSError:
                pid_txt = ""
            if pid_txt:
                out.append((f"/dev/nbd{idx}", _nbd_backing_label(pid_txt)))
    return out


def detach_virtual_disk(dev_path: str) -> str:
    """Cleanly detach an active /dev/loopN or /dev/nbdN virtual block device."""
    clean = dev_path.strip()
    if not _VDEV_RE.match(clean):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Invalid virtual disk device: {dev_path}")
    if clean.startswith("/dev/nbd"):
        qnbd = find_tool("qemu-nbd") or "qemu-nbd"
        res = subprocess.run(
            [*priv_prefix(), qnbd, "--disconnect", clean],
            capture_output=True, text=True,
        )
    else:
        res = subprocess.run(
            [*priv_prefix(), "losetup", "-d", clean], capture_output=True, text=True
        )
    if res.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Detach {clean} failed: {res.stderr.strip()}")
    return f"Detached virtual disk {clean}."
