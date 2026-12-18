"""Read-only hardware disk scanner, CLI output parsers, and safe resize bounds calculator."""

from __future__ import annotations

import json
import math
import re
import subprocess
from typing import Any

from megaparted.core.errors import ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.models import DiskInfo, PartitionInfo, ResizeBounds, format_bytes
from megaparted.core.safety import (
    SYSTEM_MOUNTPOINTS,
    format_part_name,
    has_system_mount,
    priv_prefix,
    validate_dev_name,
)
from megaparted.core.temp_probe import (
    read_disk_temps_fast as read_disk_temps_fast,
)

SUPPORTED_RESIZE_FS: frozenset[str] = frozenset({"ext2", "ext3", "ext4", "ntfs"})
SUPPORTED_LABEL_FS: frozenset[str] = frozenset(
    {"fat32", "vfat", "exfat", "ntfs", "ext2", "ext3", "ext4", "btrfs", "linux-swap", "swap"}
)
RESIZE_HEADROOM_BYTES = 16 * 1024 * 1024
MIN_RESIZE_MB = 20
MIB = 1024 * 1024

RESIZE2FS_MIN_RE = re.compile(r"Estimated minimum size of the filesystem:\s*(\d+)")
NTFSRESIZE_MIN_RE = re.compile(r"You might resize at (\d+) bytes")


def parse_dumpe2fs_info(stdout: str) -> tuple[int, int, int]:
    """Parse (block_count, free_blocks, block_size) from `dumpe2fs -h` output."""
    bc = fb = bs = None
    for line in stdout.splitlines():
        s = line.strip()
        if s.startswith("Block count:"):
            bc = int(s.split(":", 1)[1].strip())
        elif s.startswith("Free blocks:"):
            fb = int(s.split(":", 1)[1].strip())
        elif s.startswith("Block size:"):
            bs = int(s.split(":", 1)[1].strip())
    if bc is None or fb is None or bs is None or bs <= 0:
        raise DiskEngineError(ERR_TOOL_FAILED, "Failed to parse dumpe2fs superblock metadata.")
    return bc, fb, bs


def parse_resize2fs_min_blocks(stdout: str) -> int:
    """Extract minimum filesystem block count from `resize2fs -P` output."""
    match = RESIZE2FS_MIN_RE.search(stdout)
    if not match:
        raise DiskEngineError(
            ERR_TOOL_FAILED, "Failed to parse minimum size from resize2fs -P output."
        )
    return int(match.group(1))


def parse_ntfsinfo_used(stdout: str) -> int:
    """Parse used bytes from `ntfsinfo -m` output."""
    cs = vs = fc = None
    for line in stdout.splitlines():
        s = line.strip()
        if s.startswith("Cluster Size:"):
            cs = int(s.split(":", 1)[1].strip())
        elif s.startswith("Volume Size in Clusters:"):
            vs = int(s.split(":", 1)[1].strip())
        elif s.startswith("Free Clusters:"):
            fc = int(s.split(":", 1)[1].strip().split()[0])
    if cs is None or vs is None or fc is None or cs <= 0:
        raise DiskEngineError(ERR_TOOL_FAILED, "Failed to parse NTFS cluster info (ntfsinfo).")
    return max(0, (vs - fc) * cs)


def parse_parted_free(stdout: str) -> list[dict[str, Any]]:
    """Parse machine-readable `parted -m -s <dev> unit B print free` entries with flags."""
    lines = [ln.strip().rstrip(";") for ln in stdout.strip().splitlines() if ln.strip()]
    entries: list[dict[str, Any]] = []
    for line in lines[2:]:
        cols = line.split(":")
        if len(cols) < 5:
            continue
        try:
            start_b = int(cols[1].rstrip("B"))
            end_b = int(cols[2].rstrip("B"))
            size_b = int(cols[3].rstrip("B"))
        except ValueError:
            continue
        raw_flags = cols[6].strip() if len(cols) >= 7 else ""
        flags = [f.strip().lower() for f in raw_flags.split(",") if f.strip()]
        entries.append({
            "num": cols[0], "start_b": start_b, "end_b": end_b,
            "size_b": size_b, "type": cols[4].lower(), "flags": flags,
        })
    return entries


def _run_probe(argv: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(argv, capture_output=True, text=True)
    except OSError:
        return None


def probe_fs_used_bytes(
    part_name: str,
    fstype: str | None,
    mountpoints: list[str] | None = None,
) -> int | None:
    """Read actual used bytes on a partition read-only without modifying filesystem."""
    validate_dev_name(part_name)
    for mp in mountpoints or []:
        if mp and mp != "[SWAP]":
            r = _run_probe(["df", "-B1", "--output=used", mp])
            if r is None:
                continue
            lines = r.stdout.strip().splitlines() if r.returncode == 0 else []
            if len(lines) >= 2 and lines[1].strip().isdigit():
                return int(lines[1].strip())

    fs = (fstype or "").lower()
    dev_path = f"/dev/{part_name}"
    pfx = priv_prefix()
    if fs in {"ext2", "ext3", "ext4"}:
        r = _run_probe([*pfx, "dumpe2fs", "-h", dev_path])
        if r is not None and r.returncode == 0:
            try:
                bc, fb, bs = parse_dumpe2fs_info(r.stdout)
                return max(0, (bc - fb) * bs)
            except DiskEngineError:
                return None
    if fs == "ntfs":
        r = _run_probe([*pfx, "ntfsinfo", "-m", dev_path])
        if r is not None and r.returncode == 0:
            try:
                return parse_ntfsinfo_used(r.stdout)
            except DiskEngineError:
                return None
    return None


def get_resize_bounds(part: PartitionInfo, probe_used: bool = True) -> ResizeBounds:
    """Compute safe shrink/grow limits; disable shrinking when used_bytes cannot be read."""
    fs = (part.fstype or "").lower()
    supported = fs in SUPPORTED_RESIZE_FS
    size_b = max(0, int(part.size))
    max_b = max(size_b, int(part.max_resize_bytes or size_b))

    used_b = part.fs_used
    if probe_used and supported and used_b is None and not part.is_unallocated:
        used_b = probe_fs_used_bytes(part.name, fs, part.mountpoints)

    curr_mb = max(MIN_RESIZE_MB, size_b // MIB)
    max_mb = max(curr_mb, max_b // MIB)

    if not supported:
        reason = f"Safe resize supports EXT2/3/4 and NTFS only (not {fs.upper() or 'RAW'})."
        return ResizeBounds(
            False, fs, size_b, used_b, size_b, size_b, curr_mb, curr_mb, curr_mb, False, reason
        )

    if used_b is None:
        reason = "Used data size unreadable; expansion only."
        return ResizeBounds(
            True, fs, size_b, None, size_b, max_b, curr_mb, curr_mb, max_mb, False, reason
        )

    min_b = min(size_b, max(MIN_RESIZE_MB * MIB, int(used_b) + RESIZE_HEADROOM_BYTES))
    min_mb = min(curr_mb, max(MIN_RESIZE_MB, math.ceil(min_b / MIB)))
    can_shrink = min_mb < curr_mb
    reason = "" if (can_shrink or max_mb > curr_mb) else "No free space to shrink or expand."
    return ResizeBounds(
        True, fs, size_b, int(used_b), min_b, max_b, curr_mb, min_mb, max_mb, can_shrink, reason
    )


def _build_disk_layout(
    disk_name: str, pttype: str | None, part_map: dict[str, dict[str, Any]]
) -> list[PartitionInfo]:
    if not pttype:
        return []
    res = _run_probe(
        [*priv_prefix(), "parted", "-m", "-s", f"/dev/{disk_name}", "unit", "B", "print", "free"]
    )
    layout: list[PartitionInfo] = []
    if res is not None and res.returncode == 0:
        for entry in parse_parted_free(res.stdout):
            if entry["type"] == "free":
                if entry["size_b"] >= MIB:
                    layout.append(
                        PartitionInfo(
                            name="Unallocated", disk=disk_name, is_unallocated=True,
                            start_b=entry["start_b"], end_b=entry["end_b"],
                            size=entry["size_b"], size_human=format_bytes(entry["size_b"]),
                            label="Unallocated",
                        )
                    )
                continue
            p_name = format_part_name(disk_name, entry["num"])
            child = part_map.get(p_name) or part_map.get(f"{disk_name}{entry['num']}")
            mounts = [m for m in (child.get("mountpoints") or []) if m] if child else []
            p_used = child.get("fsused") if child else None
            layout.append(
                PartitionInfo(
                    name=child["name"] if child else p_name, disk=disk_name, is_unallocated=False,
                    start_b=entry["start_b"], end_b=entry["end_b"],
                    size=entry["size_b"], size_human=format_bytes(entry["size_b"]),
                    fstype=(child.get("fstype") if child else None) or (entry["type"] or None),
                    label=child.get("label") if child else None, mountpoints=mounts,
                    is_system=any(m in SYSTEM_MOUNTPOINTS for m in mounts),
                    fs_used=int(p_used) if p_used is not None else None,
                    flags=list(entry.get("flags") or []),
                )
            )
    if not layout and part_map:
        cursor = MIB
        for child in part_map.values():
            p_size = max(0, int(child.get("size") or 0))
            mounts = [m for m in (child.get("mountpoints") or []) if m]
            p_used = child.get("fsused")
            layout.append(
                PartitionInfo(
                    name=child["name"], disk=disk_name, is_unallocated=False,
                    start_b=cursor, end_b=cursor + max(p_size - 1, 0),
                    size=p_size, size_human=format_bytes(p_size),
                    fstype=child.get("fstype"), label=child.get("label"), mountpoints=mounts,
                    is_system=any(m in SYSTEM_MOUNTPOINTS for m in mounts),
                    fs_used=int(p_used) if p_used is not None else None,
                )
            )
            cursor += p_size
    for idx, seg in enumerate(layout):
        if seg.is_unallocated:
            continue
        seg.left_free_start_b = (
            layout[idx - 1].start_b if idx > 0 and layout[idx - 1].is_unallocated else seg.start_b
        )
        if idx + 1 < len(layout) and layout[idx + 1].is_unallocated:
            seg.max_resize_bytes = seg.size + layout[idx + 1].size
            seg.right_free_end_b = layout[idx + 1].end_b
        else:
            seg.max_resize_bytes = seg.size
            seg.right_free_end_b = seg.end_b
    return layout


def scan_all_disks(loop_devices: set[str] | None = None) -> list[DiskInfo]:
    """Scan physical disks (plus explicitly allowlisted loop devices for tests)."""
    allowed_loops = loop_devices or set()
    cmd = [
        "lsblk", "-J", "-b", "-o",
        "NAME,PATH,SIZE,FSUSED,MODEL,SERIAL,TRAN,TYPE,FSTYPE,LABEL,MOUNTPOINTS,RM,PTTYPE,ROTA,REV",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to execute lsblk: {exc}") from exc
    if res.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"lsblk failed: {res.stderr.strip()}")
    try:
        blockdevices = json.loads(res.stdout).get("blockdevices", [])
    except json.JSONDecodeError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Invalid lsblk JSON output: {exc}") from exc

    disks: list[DiskInfo] = []
    for dev in blockdevices:
        name = str(dev.get("name") or "")
        dev_type = dev.get("type")
        size = int(dev.get("size") or 0)
        if size <= 0 or name.startswith("zram"):
            continue
        if dev_type == "loop":
            if name not in allowed_loops:
                continue
        elif dev_type != "disk" or name.startswith("loop"):
            continue

        pttype = (dev.get("pttype") or "").strip().lower() or None
        is_usb = (dev.get("tran") == "usb") or (dev.get("rm") in (True, 1, "1"))
        part_map = {c["name"]: c for c in (dev.get("children") or []) if c.get("type") == "part"}
        tran_s = (dev.get("tran") or "").strip()
        rota = dev.get("rota")
        is_ssd = (rota in (0, False, "0")) or tran_s.lower() == "nvme"
        disks.append(
            DiskInfo(
                name=name, path=str(dev.get("path") or f"/dev/{name}"),
                size=size, size_human=format_bytes(size),
                model=(dev.get("model") or "").strip() or None,
                serial=(dev.get("serial") or "").strip() or None,
                tran=tran_s or None, pttype=pttype, is_usb=is_usb,
                is_system=has_system_mount(dev), layout=_build_disk_layout(name, pttype, part_map),
                bus_type=tran_s.upper(), firmware=(dev.get("rev") or "").strip(), is_ssd=is_ssd,
            )
        )
    return disks
