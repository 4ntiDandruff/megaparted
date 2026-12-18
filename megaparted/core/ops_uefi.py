"""UEFI NVRAM Boot Manager backed by efibootmgr with strict hex boot-ID validation."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass

from megaparted.core.errors import ERR_INVALID_DEVICE, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.safety import check_sudo_ready, priv_prefix
from megaparted.core.tool_caps import find_tool

BOOT_ID_RE = re.compile(r"\A[0-9A-Fa-f]{4}\Z")
BOOT_LINE_RE = re.compile(r"^Boot([0-9A-Fa-f]{4})(\*?)\s+([^\t\n]+)(?:\t(.*))?$")


@dataclass(frozen=True)
class EfiBootEntry:
    """Single UEFI NVRAM boot entry parsed from efibootmgr."""

    boot_num: str
    label: str
    active: bool
    path_info: str
    is_current: bool = False
    is_next: bool = False


@dataclass(frozen=True)
class EfiBootState:
    """Complete parsed state of host UEFI NVRAM boot entries and order."""

    current: str
    next_boot: str
    order: list[str]
    entries: list[EfiBootEntry]


def _validate_boot_id(boot_num: str) -> str:
    clean = (boot_num or "").strip().upper()
    if not BOOT_ID_RE.match(clean):
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Invalid UEFI boot entry ID: {boot_num!r}")
    return clean


def _run_efi(args: list[str], fail_msg: str) -> str:
    check_sudo_ready()
    efi_bin = find_tool("efibootmgr")
    if not efi_bin:
        raise DiskEngineError(ERR_TOOL_FAILED, "efibootmgr is not installed.")
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    try:
        res = subprocess.run(
            [*priv_prefix(), efi_bin, *args], capture_output=True, text=True, env=env
        )
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {exc}") from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {detail}")
    return res.stdout


def parse_efibootmgr(stdout: str) -> EfiBootState:
    """Parse `efibootmgr -v` output into structured EfiBootState."""
    current, next_boot = "", ""
    order: list[str] = []
    raw_entries: list[tuple[str, str, bool, str]] = []

    for line in stdout.splitlines():
        s = line.strip()
        if s.startswith("BootCurrent:"):
            current = s.split(":", 1)[1].strip().upper()
        elif s.startswith("BootNext:"):
            next_boot = s.split(":", 1)[1].strip().upper()
        elif s.startswith("BootOrder:"):
            raw = s.split(":", 1)[1].strip()
            order = [x.strip().upper() for x in raw.split(",") if BOOT_ID_RE.match(x.strip())]
        elif m := BOOT_LINE_RE.match(line):
            bnum = m.group(1).upper()
            active = m.group(2) == "*"
            label = m.group(3).strip()
            path_info = (m.group(4) or "").strip()
            if len(path_info) > 120:
                path_info = path_info[:117] + "..."
            raw_entries.append((bnum, label, active, path_info))

    entries = [
        EfiBootEntry(
            boot_num=bnum,
            label=label,
            active=active,
            path_info=path_info,
            is_current=(bnum == current),
            is_next=(bnum == next_boot),
        )
        for bnum, label, active, path_info in raw_entries
    ]
    return EfiBootState(current=current, next_boot=next_boot, order=order, entries=entries)


def read_uefi_entries() -> EfiBootState:
    """Read current host UEFI boot entries via `efibootmgr -v`."""
    return parse_efibootmgr(_run_efi(["-v"], "Failed to read UEFI boot entries"))


def set_uefi_boot_order(order: list[str]) -> str:
    """Update UEFI BootOrder NVRAM variable."""
    clean = [_validate_boot_id(x) for x in order]
    if not clean:
        raise DiskEngineError(ERR_INVALID_DEVICE, "Boot order cannot be empty.")
    joined = ",".join(clean)
    _run_efi(["-o", joined], "Failed to update UEFI BootOrder")
    return f"Updated UEFI BootOrder: {joined}"


def set_uefi_next_boot(boot_num: str) -> str:
    """Set one-shot UEFI BootNext entry for the next reboot."""
    clean = _validate_boot_id(boot_num)
    _run_efi(["-n", clean], f"Failed to set BootNext {clean}")
    return f"Set UEFI BootNext to Boot{clean}"


def toggle_uefi_entry_active(boot_num: str, active: bool) -> str:
    """Enable (`-a`) or disable (`-A`) a UEFI boot entry."""
    clean = _validate_boot_id(boot_num)
    flag = "-a" if active else "-A"
    _run_efi(["-b", clean, flag], f"Failed to toggle Boot{clean}")
    return f"{'Enabled' if active else 'Disabled'} UEFI entry Boot{clean}"


def delete_uefi_entry(boot_num: str) -> str:
    """Remove an orphan UEFI boot entry (`-B`)."""
    clean = _validate_boot_id(boot_num)
    _run_efi(["-b", clean, "-B"], f"Failed to delete Boot{clean}")
    return f"Deleted UEFI boot entry Boot{clean}"


def export_uefi_state_json(state: EfiBootState) -> str:
    """Serialize UEFI BootOrder & entries to portable JSON backup."""
    payload = {
        "current": state.current,
        "next_boot": state.next_boot,
        "order": list(state.order),
        "entries": [
            {"boot_num": e.boot_num, "label": e.label, "active": e.active, "path_info": e.path_info}
            for e in state.entries
        ],
    }
    return json.dumps(payload, indent=2)


def parse_uefi_backup_json(raw: str) -> list[str]:
    """Validate and extract UEFI BootOrder IDs from a JSON backup."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Invalid UEFI backup JSON: {exc}") from exc
    order = data.get("order")
    if not isinstance(order, list) or not order:
        raise DiskEngineError(ERR_INVALID_DEVICE, "UEFI backup JSON contains empty boot order.")
    return [_validate_boot_id(str(x)) for x in order]


def reboot_to_uefi_firmware() -> str:
    """Request systemd reboot directly into UEFI Firmware Setup."""
    res = subprocess.run(
        [*priv_prefix(), "systemctl", "reboot", "--firmware-setup"],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Firmware reboot failed: {res.stderr.strip()}")
    return "Rebooting into UEFI Firmware Setup..."
