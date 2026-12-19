"""AOMEI Boot Repair & PhotoRec Data Recovery native Linux engines."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.models import DiskInfo
from megaparted.core.safety import priv_prefix, validate_dev_name
from megaparted.core.tool_caps import find_tool


@dataclass(frozen=True)
class BootEntryFinding:
    """Detected OS or EFI boot partition candidate for Boot Repair."""

    disk: str
    part: str
    os_type: str
    details: str
    mountpoint: str


def scan_os_boot_entries(disks: list[DiskInfo]) -> list[BootEntryFinding]:
    """Scan all disks for EFI System, Linux OS, and Windows NTFS boot partitions."""
    findings: list[BootEntryFinding] = []
    for d in disks:
        for seg in d.layout:
            if seg.is_unallocated:
                continue
            fs = (seg.fstype or "").lower()
            flags = {f.lower() for f in seg.flags}
            mps = list(seg.mountpoints)
            mp = mps[0] if mps else ""
            if fs in {"fat32", "vfat"} and (
                "esp" in flags or "boot" in flags or "/boot/efi" in mps
            ):
                findings.append(
                    BootEntryFinding(
                        d.name, seg.name, "EFI System",
                        f"FAT32 ESP ({seg.size_human}) · Flags: {', '.join(seg.flags) or '-'}", mp,
                    )
                )
            elif fs in {"ext4", "btrfs", "xfs"} and (
                "/" in mps or "linux" in (seg.label or "").lower()
            ):
                findings.append(
                    BootEntryFinding(
                        d.name, seg.name, "Linux OS",
                        f"{fs.upper()} root ({seg.size_human}) · Mount: {mp or 'Unmounted'}", mp,
                    )
                )
            elif fs == "ntfs" and (seg.size >= 10 * 1024**3 or "boot" in flags):
                findings.append(
                    BootEntryFinding(
                        d.name, seg.name, "Windows NTFS",
                        f"NTFS partition ({seg.size_human}) · Label: {seg.label or '-'}", mp,
                    )
                )
    return findings


def repair_boot_entry(finding: BootEntryFinding, mode: str = "check") -> str:
    """Run read-only boot diagnosis or explicit GRUB2 EFI repair."""
    validate_dev_name(finding.disk)
    if mode == "check":
        efi_bin = find_tool("efibootmgr")
        grub_bin = find_tool("grub-install")
        has_efi, has_grub = bool(efi_bin), bool(grub_bin)
        efi_ok = Path("/sys/firmware/efi").is_dir()
        lines = [
            f"Target: /dev/{finding.part} ({finding.os_type})",
            f"Host Boot Mode: {'UEFI' if efi_ok else 'Legacy BIOS'}",
            f"efibootmgr: {'Installed' if has_efi else 'Missing'} | "
            f"grub-install: {'Installed' if has_grub else 'Missing'}",
        ]
        if efi_bin and efi_ok:
            res = subprocess.run([efi_bin], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                lines.append("\nActive UEFI Boot Table:\n" + res.stdout.strip())
        return "\n".join(lines)

    if mode == "grub_efi":
        grub_bin = find_tool("grub-install")
        if not grub_bin:
            raise DiskEngineError(ERR_TOOL_FAILED, "grub-install is not installed.")
        efi_dir = finding.mountpoint or "/boot/efi"
        if not Path(efi_dir).is_dir():
            raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"EFI directory not mounted: {efi_dir}")
        res = subprocess.run(
            [*priv_prefix(), grub_bin, "--target=x86_64-efi", f"--efi-directory={efi_dir}"],
            capture_output=True, text=True, timeout=60,
        )
        if res.returncode != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"grub-install failed: {res.stderr.strip()}")
        return f"GRUB2 EFI boot repaired using {efi_dir}."
    raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Unknown boot repair mode: {mode}")


def build_photorec_argv(dev_name: str, out_dir: str | Path) -> list[str]:
    """Build non-interactive PhotoRec file-carving command targeting an external output folder."""
    validate_dev_name(dev_name)
    out_p = Path(out_dir).resolve()
    if not out_p.is_dir():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Output directory does not exist: {out_p}")
    return [*priv_prefix(), "photorec", "/d", str(out_p), "/cmd", f"/dev/{dev_name}", "search"]
