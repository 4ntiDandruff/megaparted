"""Read-only S.M.A.R.T. health viewer, Check Partition, and Read-Only Surface Test."""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from collections.abc import Callable

from megaparted.core.errors import ERR_TOOL_FAILED, ERR_UNSUPPORTED_FS, DiskEngineError
from megaparted.core.models import FsCheckResult, SmartHealthInfo, SurfaceTestProgress
from megaparted.core.safety import (
    check_sudo_ready,
    guard_not_system_device,
    priv_prefix,
    unmount_device,
    validate_dev_name,
)

GRID_CELLS = 200
PCT_RE = re.compile(r"(\d+(?:\.\d+)?)%\s+done")


def parse_smartctl_json(disk: str, raw_json: str) -> SmartHealthInfo:
    """Parse SATA or NVMe `smartctl -j -H -A -i` JSON payload into SmartHealthInfo."""
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Invalid smartctl JSON for /dev/{disk}.") from exc

    model = str(data.get("model_name") or data.get("scsi_model_name") or disk)
    serial = str(data.get("serial_number") or "-")
    health = data.get("smart_status", {}).get("passed")
    temp = data.get("temperature", {}).get("current")
    poh = data.get("power_on_time", {}).get("hours")
    wear = reallocated = pending = uncorrectable = None
    attrs: list[tuple[str, str, str]] = []

    nvme_log = data.get("nvme_smart_health_information_log")
    if isinstance(nvme_log, dict):
        if "percentage_used" in nvme_log:
            wear = int(nvme_log["percentage_used"])
        if "media_errors" in nvme_log:
            uncorrectable = int(nvme_log["media_errors"])
        for key, label in (
            ("available_spare", "Available Spare (%)"),
            ("percentage_used", "Percentage Used (%)"),
            ("data_units_written", "Data Units Written"),
            ("power_cycles", "Power Cycles"),
            ("unsafe_shutdowns", "Unsafe Shutdowns"),
            ("media_errors", "Media & Integrity Errors"),
        ):
            if key in nvme_log:
                val = nvme_log[key]
                st = "Warning" if key == "media_errors" and int(val) > 0 else "OK"
                attrs.append((label, str(val), st))

    ata_table = data.get("ata_smart_attributes", {}).get("table")
    if isinstance(ata_table, list):
        for row in ata_table:
            aid = row.get("id")
            name = str(row.get("name") or f"ID-{aid}")
            raw_val = row.get("raw", {}).get("value")
            raw_str = str(row.get("raw", {}).get("string") or raw_val or "-")
            if aid == 5 and raw_val is not None:
                reallocated = int(raw_val)
            elif aid == 197 and raw_val is not None:
                pending = int(raw_val)
            elif aid == 198 and raw_val is not None:
                uncorrectable = int(raw_val)
            elif aid in {177, 231, 233} and raw_val is not None and wear is None:
                wear = max(0, min(100, 100 - int(row.get("value", 100))))
            is_bad = aid in {5, 197, 198} and raw_val is not None and int(raw_val) > 0
            attrs.append((f"{aid}: {name}", raw_str, "Warning" if is_bad else "OK"))

    if health is False:
        summary = "FAILED - Backup Immediately"
    elif (uncorrectable or 0) > 0 or (reallocated or 0) > 0:
        summary = "Caution / Health Warning"
    elif health is True:
        summary = "Good / Healthy"
    else:
        summary = "SMART Not Supported or Unavailable"

    return SmartHealthInfo(
        disk=disk, model=model, serial=serial,
        health_passed=bool(health) if health is not None else None,
        temperature_c=int(temp) if temp is not None else None,
        power_on_hours=int(poh) if poh is not None else None,
        wear_percent=wear, reallocated_sectors=reallocated,
        pending_sectors=pending, uncorrectable_sectors=uncorrectable,
        summary=summary, attributes=attrs,
    )


def read_smart_health(disk: str) -> SmartHealthInfo:
    """Read S.M.A.R.T. health telemetry read-only (allowed on active OS disks)."""
    validate_dev_name(disk)
    check_sudo_ready()
    cmd = [*priv_prefix(), "smartctl", "-j", "-H", "-A", "-i", f"/dev/{disk}"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to run smartctl: {exc}") from exc

    if res.stdout.strip().startswith("{"):
        return parse_smartctl_json(disk, res.stdout)
    detail = (res.stderr or res.stdout).strip()
    raise DiskEngineError(ERR_TOOL_FAILED, f"smartctl failed on /dev/{disk}: {detail}")


def check_filesystem_task(partition: str, fstype: str, repair: bool = False) -> FsCheckResult:
    """Check (and optionally repair) a filesystem; read-only check allowed on OS disk."""
    validate_dev_name(partition)
    check_sudo_ready()
    if repair:
        guard_not_system_device(partition)
        unmount_device(partition)

    fs = (fstype or "").strip().lower()
    dev_path, pfx = f"/dev/{partition}", priv_prefix()
    if fs in {"ext2", "ext3", "ext4"}:
        cmd = [*pfx, "e2fsck", "-f", "-p" if repair else "-n", dev_path]
        ok_codes = {0, 1} if repair else {0}
    elif fs in {"fat32", "vfat"}:
        cmd = [*pfx, "fsck.vfat", "-a" if repair else "-n", dev_path]
        ok_codes = {0, 1} if repair else {0}
    elif fs == "exfat":
        cmd = [*pfx, "fsck.exfat", "-p" if repair else "-n", dev_path]
        ok_codes = {0, 1} if repair else {0}
    elif fs == "ntfs":
        cmd, ok_codes = [*pfx, "ntfsfix", "-d" if repair else "-n", dev_path], {0}
    elif fs == "btrfs":
        if repair:
            raise DiskEngineError(ERR_UNSUPPORTED_FS, "BTRFS only supports read-only check.")
        cmd, ok_codes = [*pfx, "btrfs", "check", "--readonly", "--force", dev_path], {0}
    else:
        raise DiskEngineError(
            ERR_UNSUPPORTED_FS, f"Filesystem check is not supported for {fstype or 'RAW'}."
        )

    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to run filesystem check: {exc}") from exc

    output = "\n".join(part for part in (res.stdout.strip(), res.stderr.strip()) if part)
    ok, repaired = res.returncode in ok_codes, repair and res.returncode == 1
    if ok:
        summary = (
            f"Filesystem /dev/{partition} repaired cleanly"
            if repaired
            else f"No filesystem errors found on /dev/{partition}"
        )
    elif fs == "ntfs" and "read-write mounted" in output.lower():
        summary = (
            f"/dev/{partition} is mounted read-write; unmount it (or enable Repair "
            "on non-OS disk) to check NTFS."
        )
    else:
        summary = f"Filesystem errors detected on /dev/{partition} (exit {res.returncode})"
    return FsCheckResult(partition, fs, ok, repaired, summary, output or summary)


def _get_disk_size_bytes(disk: str) -> int:
    try:
        res = subprocess.run(
            ["lsblk", "-bdno", "SIZE", f"/dev/{disk}"], capture_output=True, text=True
        )
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to read disk size: {exc}") from exc
    if res.returncode != 0 or not res.stdout.strip().isdigit():
        raise DiskEngineError(ERR_TOOL_FAILED, f"Cannot determine byte size of /dev/{disk}.")
    return int(res.stdout.strip())


def _paint_grid(grid: list[int], pct: float, bad_blocks: list[int], total_blocks: int) -> None:
    done_cells = min(GRID_CELLS, int((pct / 100.0) * GRID_CELLS))
    for i in range(done_cells):
        if grid[i] == 0:
            grid[i] = 1
    for blk in bad_blocks:
        grid[min(GRID_CELLS - 1, int((blk / total_blocks) * GRID_CELLS))] = 2


def run_surface_test(
    disk: str,
    on_progress: Callable[[SurfaceTestProgress], None],
    cancel_event: threading.Event,
    max_blocks: int | None = None,
) -> SurfaceTestProgress:
    """Run strictly read-only badblocks scan (allowed on OS disk) with live 200-cell grid."""
    validate_dev_name(disk)
    check_sudo_ready()

    block_size = 4096
    total_blocks = max(1, _get_disk_size_bytes(disk) // block_size)
    if max_blocks is not None:
        total_blocks = min(total_blocks, max(1, int(max_blocks)))
    grid = [0] * GRID_CELLS

    if cancel_event.is_set():
        snap = SurfaceTestProgress(
            disk, 0.0, 0, total_blocks, 0, 0.0, list(grid), True, True, "Surface test cancelled."
        )
        on_progress(snap)
        return snap

    cmd = [*priv_prefix(), "badblocks", "-s", "-v", "-b", str(block_size), f"/dev/{disk}"]
    if max_blocks is not None:
        cmd.extend([str(total_blocks - 1), "0"])

    start_ts, pct = time.monotonic(), 0.0
    env = {**os.environ, "LC_ALL": "C", "LANG": "C"}
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL, text=True, bufsize=1, env=env,
        )
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Failed to start badblocks: {exc}") from exc

    bad_blocks: list[int] = []

    def _drain_stdout() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            if line.strip().isdigit():
                bad_blocks.append(int(line.strip()))

    t_out = threading.Thread(target=_drain_stdout, daemon=True)
    t_out.start()

    assert proc.stderr is not None
    buf, cancelled = "", False
    try:
        while True:
            if cancel_event.is_set():
                cancelled = True
                proc.terminate()
                break
            ch = proc.stderr.read(1)
            if not ch:
                break
            if ch in {"\r", "\n"}:
                m = PCT_RE.search(buf)
                if m:
                    pct = min(100.0, float(m.group(1)))
                    done_b = int((pct / 100.0) * total_blocks)
                    _paint_grid(grid, pct, bad_blocks, total_blocks)
                    elapsed = max(0.05, time.monotonic() - start_ts)
                    speed = ((done_b * block_size) / (1024 * 1024)) / elapsed
                    on_progress(
                        SurfaceTestProgress(
                            disk, pct, done_b, total_blocks, len(bad_blocks), speed, list(grid)
                        )
                    )
                buf = ""
            else:
                buf += ch
    finally:
        try:
            proc.wait(timeout=5 if cancelled else None)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                pipe.close()
        t_out.join(timeout=2.0)

    if not cancelled:
        pct = 100.0
    _paint_grid(grid, pct, bad_blocks, total_blocks)
    done_b = int((pct / 100.0) * total_blocks)
    speed = ((done_b * block_size) / (1024 * 1024)) / max(0.05, time.monotonic() - start_ts)
    bc = len(bad_blocks)
    summary = (
        "Surface test cancelled by operator."
        if cancelled
        else (f"0 bad blocks on /dev/{disk}." if bc == 0 else f"{bc} bad block(s) detected!")
    )
    final = SurfaceTestProgress(
        disk, pct, done_b, total_blocks, bc, speed, list(grid), True, cancelled, summary
    )
    on_progress(final)
    return final
