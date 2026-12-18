"""Partition Recovery engine using read-only TestDisk signature scanning and safe table restore."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from megaparted.core.clone_stream import cleanup_root_dir
from megaparted.core.errors import (
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_TOOL_FAILED,
    DiskEngineError,
)
from megaparted.core.models import format_bytes
from megaparted.core.ops_partition import (
    VALID_CREATE_PTTYPES,
    _get_disk_pttype,
    _list_disk_partitions,
)
from megaparted.core.safety import (
    check_sudo_ready,
    guard_not_system_device,
    priv_prefix,
    reload_kernel_partition_table,
    sanitize_label,
    validate_dev_name,
)
from megaparted.core.scanner import parse_parted_free
from megaparted.core.tool_caps import find_tool

TD_PART_RE = re.compile(
    r"^\s*(?:\d+\s+[*PEDL]\s+)?(?P<ptype>[A-Za-z0-9 /._-]+?)\s+"
    r"(?P<start>\d+)\s+(?P<end>\d+)\s+(?P<size>\d+)"
    r"(?:\s+\[(?P<label>[^\]]*)\])?\s*$"
)
FS_HINTS = (
    ("ext4", "ext4"),
    ("ext3", "ext3"),
    ("ext2", "ext2"),
    ("btrfs", "btrfs"),
    ("exfat", "exfat"),
    ("ntfs", "ntfs"),
    ("fat32", "fat32"),
    ("fat16", "fat16"),
    ("swap", "linux-swap"),
)


@dataclass(frozen=True)
class RecoveredPartition:
    """Candidate lost partition discovered by TestDisk signature scanning."""

    start_sector: int
    end_sector: int
    size_sectors: int
    start_b: int
    end_b: int
    size_b: int
    size_human: str
    fstype: str
    label: str
    already_present: bool = False


def _detect_fs_from_lines(ptype: str, next_line: str) -> str:
    combined = f"{next_line} {ptype}".lower()
    for needle, canonical in FS_HINTS:
        if needle in combined:
            return canonical
    return "ext4" if "linux" in combined else "ntfs"


def parse_testdisk_log(log_text: str, sector_size: int = 512) -> list[RecoveredPartition]:
    """Parse search_part() findings from testdisk.log into deduplicated candidates."""
    lines = log_text.splitlines()
    in_search = False
    seen: set[tuple[int, int]] = set()
    results: list[RecoveredPartition] = []

    for idx, raw in enumerate(lines):
        stripped = raw.strip()
        if stripped.startswith("search_part()"):
            in_search = True
            continue
        if stripped.startswith(("interface_write()", "Current partition")):
            in_search = False
            continue
        if not in_search:
            continue

        match = TD_PART_RE.match(raw)
        if not match:
            continue
        ptype = match.group("ptype").strip()
        if "efi gpt" in ptype.lower() or ptype.lower().startswith("disk "):
            continue
        start_s = int(match.group("start"))
        end_s = int(match.group("end"))
        size_s = int(match.group("size"))
        if size_s <= 0 or end_s <= start_s or (start_s, end_s) in seen:
            continue
        seen.add((start_s, end_s))
        next_line = lines[idx + 1] if idx + 1 < len(lines) else ""
        fs = _detect_fs_from_lines(ptype, next_line)
        label = (match.group("label") or "").strip()
        start_b = start_s * sector_size
        end_b = ((end_s + 1) * sector_size) - 1
        size_b = size_s * sector_size
        results.append(
            RecoveredPartition(
                start_sector=start_s,
                end_sector=end_s,
                size_sectors=size_s,
                start_b=start_b,
                end_b=end_b,
                size_b=size_b,
                size_human=format_bytes(size_b),
                fstype=fs,
                label=label,
                already_present=False,
            )
        )
    return results


def _get_sector_size(disk: str) -> int:
    res = subprocess.run(
        ["lsblk", "-dno", "LOG-SEC", f"/dev/{disk}"], capture_output=True, text=True
    )
    if res.returncode == 0 and res.stdout.strip().isdigit() and int(res.stdout.strip()) > 0:
        return int(res.stdout.strip())
    return 512


def _current_part_ranges(disk: str) -> list[tuple[int, int]]:
    res = subprocess.run(
        [*priv_prefix(), "parted", "-m", "-s", f"/dev/{disk}", "unit", "B", "print", "free"],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        return []
    return [
        (int(e["start_b"]), int(e["end_b"]))
        for e in parse_parted_free(res.stdout)
        if e["type"] != "free"
    ]


def scan_lost_partitions(
    disk: str, cancel_event: threading.Event | None = None
) -> list[RecoveredPartition]:
    """Run read-only TestDisk quick search to locate deleted/lost partitions on a disk."""
    validate_dev_name(disk)
    check_sudo_ready()
    td_bin = find_tool("testdisk")
    if not td_bin:
        raise DiskEngineError(ERR_TOOL_FAILED, "testdisk is not installed (install testdisk).")

    sec_size = _get_sector_size(disk)
    tmp_dir = tempfile.mkdtemp(prefix="mp_td_", dir="/tmp")
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    try:
        proc = subprocess.Popen(
            [*priv_prefix(), td_bin, "/log", "/cmd", f"/dev/{disk}", "analyze,search"],
            cwd=tmp_dir,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                proc.wait(timeout=3)
                return []
            try:
                proc.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                continue

        log_path = Path(tmp_dir) / "testdisk.log"
        if not log_path.exists():
            return []
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to run testdisk: {exc}") from exc
    finally:
        cleanup_root_dir(tmp_dir)

    raw_cands = parse_testdisk_log(log_text, sector_size=sec_size)
    existing = _current_part_ranges(disk)
    marked: list[RecoveredPartition] = []
    for c in raw_cands:
        present = any(
            abs(s - c.start_b) <= 4096 and abs(e - c.end_b) <= 4096 for s, e in existing
        )
        marked.append(
            RecoveredPartition(
                c.start_sector, c.end_sector, c.size_sectors, c.start_b, c.end_b,
                c.size_b, c.size_human, c.fstype, c.label, already_present=present,
            )
        )
    return marked


def restore_lost_partition(disk: str, cand: RecoveredPartition) -> str:
    """Restore a lost partition entry to the partition table without formatting data."""
    validate_dev_name(disk)
    check_sudo_ready()
    guard_not_system_device(disk)

    pttype = _get_disk_pttype(disk)
    if pttype not in VALID_CREATE_PTTYPES:
        raise DiskEngineError(
            ERR_INVALID_PTTYPE, f"Disk /dev/{disk} must have a GPT/MBR table to restore entry."
        )

    existing = _current_part_ranges(disk)
    for s, e in existing:
        if not (cand.end_b < s or cand.start_b > e):
            raise DiskEngineError(
                ERR_OUT_OF_BOUNDS,
                "Candidate partition overlaps an existing active partition on this disk.",
            )

    before = _list_disk_partitions(disk)
    parted_fs = (
        "fat32"
        if cand.fstype in {"fat32", "vfat"}
        else ("ntfs" if cand.fstype == "exfat" else cand.fstype)
    )
    first_arg = (
        "primary"
        if pttype in {"msdos", "dos"}
        else (sanitize_label(cand.label, cand.fstype) or "recovered")
    )
    cmd = [
        *priv_prefix(), "parted", "-s", f"/dev/{disk}", "mkpart",
        first_arg, parted_fs, f"{cand.start_b}B", f"{cand.end_b}B",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise DiskEngineError(
            ERR_TOOL_FAILED,
            f"Failed to restore partition entry: {(res.stderr or res.stdout).strip()}",
        )
    reload_kernel_partition_table(disk)
    diff = sorted(_list_disk_partitions(disk) - before)
    created = diff[0] if diff else f"{disk} (restored)"
    return f"Restored lost partition /dev/{created} ({cand.fstype.upper()}, {cand.size_human})"
