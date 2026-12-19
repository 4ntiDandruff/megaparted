"""Native Linux engines for Users & Groups, Hardware/Win11 Readiness & ISO-to-USB Bootable Media."""

from __future__ import annotations

import grp
import os
import platform
import pwd
import shutil
import threading
from collections.abc import Callable
from pathlib import Path

from megaparted.core.errors import (
    ERR_OUT_OF_BOUNDS,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_TOOL_FAILED,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo
from megaparted.core.ops_wipe import _run_cancellable
from megaparted.core.safety import (
    guard_not_system_device,
    priv_prefix,
    unmount_device,
    validate_dev_name,
)


def list_local_users_groups() -> list[dict[str, object]]:
    """Read local human & root accounts plus their Linux group memberships."""
    all_groups = grp.getgrall()
    out: list[dict[str, object]] = []
    for entry in pwd.getpwall():
        if entry.pw_uid != 0 and not (1000 <= entry.pw_uid < 65534):
            continue
        primary = ""
        try:
            primary = grp.getgrgid(entry.pw_gid).gr_name
        except KeyError:
            primary = str(entry.pw_gid)
        extra = [g.gr_name for g in all_groups if entry.pw_name in g.gr_mem]
        groups = [primary, *[g for g in extra if g != primary]]
        out.append({
            "user": entry.pw_name,
            "uid": entry.pw_uid,
            "gid": entry.pw_gid,
            "home": entry.pw_dir,
            "shell": entry.pw_shell,
            "groups": ", ".join(groups),
        })
    return out


def _read_ram_gb() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return kb / (1024 * 1024)
    except (OSError, ValueError, IndexError):
        pass
    return 0.0


def _check_secure_boot() -> tuple[bool, str]:
    efi_vars = Path("/sys/firmware/efi/efivars")
    if not efi_vars.is_dir():
        return False, "Legacy BIOS (no EFI vars)"
    for f in efi_vars.glob("SecureBoot-*"):
        try:
            raw = f.read_bytes()
            if len(raw) >= 5 and raw[4] == 1:
                return True, "Enabled"
            return False, "Disabled in UEFI"
        except OSError:
            return False, "Unreadable"
    return False, "Variable not found"


def check_hw_win11_readiness() -> list[dict[str, object]]:
    """Audit CPU, RAM, System Disk, UEFI Firmware, Secure Boot & TPM 2.0 readiness."""
    cores = os.cpu_count() or 1
    arch = platform.machine()
    cpu_ok = cores >= 2 and arch in {"x86_64", "AMD64", "aarch64"}

    ram_gb = _read_ram_gb()
    ram_ok = ram_gb >= 3.8

    disk_gb = shutil.disk_usage("/").total / (1024**3)
    disk_ok = disk_gb >= 60.0

    uefi_ok = Path("/sys/firmware/efi").is_dir()
    sb_ok, sb_detail = _check_secure_boot()

    tpm_dir = Path("/sys/class/tpm/tpm0")
    tpm_ok = tpm_dir.is_dir()
    tpm_ver = ""
    if tpm_ok:
        vf = tpm_dir / "tpm_version_major"
        tpm_ver = vf.read_text(encoding="utf-8").strip() if vf.is_file() else "present"
        tpm_ok = tpm_ver in {"2", "present"}

    return [
        {"item": "CPU Architecture & Cores", "ok": cpu_ok, "status": "Pass" if cpu_ok else "Fail",
         "detail": f"{arch} · {cores} logical core(s) (min 2 cores 64-bit)"},
        {"item": "System Memory (RAM)", "ok": ram_ok, "status": "Pass" if ram_ok else "Fail",
         "detail": f"{ram_gb:.1f} GB detected (min 4 GB)"},
        {"item": "Root Storage Capacity", "ok": disk_ok, "status": "Pass" if disk_ok else "Fail",
         "detail": f"{disk_gb:.1f} GB total on / (min 64 GB)"},
        {"item": "UEFI Firmware", "ok": uefi_ok, "status": "Pass" if uefi_ok else "Fail",
         "detail": "UEFI Active" if uefi_ok else "Legacy BIOS"},
        {"item": "Secure Boot", "ok": sb_ok, "status": "Pass" if sb_ok else "Caution",
         "detail": sb_detail},
        {"item": "TPM 2.0 Module", "ok": tpm_ok, "status": "Pass" if tpm_ok else "Fail",
         "detail": f"TPM v{tpm_ver}" if tpm_ver else "Not detected (/sys/class/tpm/tpm0)"},
    ]


def write_iso_to_usb(
    iso_path: str | Path,
    target_disk: DiskInfo,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> str:
    """Write a bootable ISO directly to a non-OS USB drive using dd conv=fsync."""
    validate_dev_name(target_disk.name)
    if target_disk.is_system:
        raise DiskEngineError(
            ERR_SYSTEM_DISK_LOCKED, f"ISO write blocked on OS disk /dev/{target_disk.name}."
        )
    guard_not_system_device(target_disk.name)
    raw_iso = str(iso_path).strip()
    if not raw_iso:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "ISO file path cannot be empty.")
    iso = Path(raw_iso).resolve()
    if not iso.is_file():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"ISO file not found: {iso}")
    if cancel_ev is not None and cancel_ev.is_set():
        return "ISO write cancelled."

    unmount_device(target_disk.name)
    if progress_cb:
        progress_cb(15, f"Writing {iso.name} -> /dev/{target_disk.name}...")
    cmd = [
        *priv_prefix(), "dd", f"if={iso}", f"of=/dev/{target_disk.name}",
        "bs=4M", "conv=fsync", "status=none",
    ]
    try:
        rc, err_txt, cancelled = _run_cancellable(cmd, cancel_ev)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"dd ISO write failed: {exc}") from exc
    if cancelled:
        return "ISO write cancelled."
    if rc != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"dd ISO write failed: {err_txt}")
    if progress_cb:
        progress_cb(100, f"Bootable USB ready on /dev/{target_disk.name}.")
    return f"Successfully wrote {iso.name} to /dev/{target_disk.name}."
