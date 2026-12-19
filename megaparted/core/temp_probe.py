"""Fast non-blocking disk temperature probe via Linux sysfs hwmon with smartctl fallback."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from megaparted.core.models import DiskInfo
from megaparted.core.tool_caps import find_tool

SYS_BLOCK_ROOT = Path("/sys/block")


def _read_hwmon_temp(disk_name: str) -> int | None:
    """Read instantaneous drive temperature from kernel hwmon sysfs (zero subprocess)."""
    dev_dir = SYS_BLOCK_ROOT / disk_name / "device"
    for pattern in ("hwmon/hwmon*/temp1_input", "hwmon*/temp1_input"):
        for candidate in dev_dir.glob(pattern):
            try:
                raw = int(candidate.read_text(encoding="utf-8").strip())
                c = raw // 1000 if raw > 200 else raw
                if -20 <= c <= 125:
                    return c
            except (OSError, ValueError):
                continue
    return None


def _read_smartctl_temp(disk_path: str, timeout: float) -> int | None:
    """Fallback temperature query via smartctl JSON with tight timeout (fail-soft)."""
    if not find_tool("smartctl"):
        return None
    prefix = [] if os.geteuid() == 0 else ["sudo", "-n"]
    cmd = [*prefix, "smartctl", "-j", "-n", "standby", "-A", disk_path]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if not res.stdout.strip():
        return None
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return None
    temp = (data.get("temperature") or {}).get("current")
    if isinstance(temp, int) and -20 <= temp <= 125:
        return temp
    nvme = (data.get("nvme_smart_health_information_log") or {}).get("temperature")
    if isinstance(nvme, int) and -20 <= nvme <= 125:
        return nvme
    return None


def read_disk_temps_fast(
    disks: list[DiskInfo], timeout: float = 1.5
) -> dict[str, int | None]:
    """Populate disk.temp_c for all non-loop disks without blocking UI or raising errors."""
    out: dict[str, int | None] = {}
    for d in disks:
        if d.name.startswith(("loop", "zram", "ram")):
            out[d.name] = None
            continue
        t = _read_hwmon_temp(d.name)
        if t is None:
            t = _read_smartctl_temp(d.path, timeout=timeout)
        d.temp_c = t
        out[d.name] = t
    return out
