"""Partition flags management and non-destructive MBR <-> GPT conversion via sgdisk."""

from __future__ import annotations

import subprocess

from megaparted.core.errors import (
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_PART_NOT_FOUND,
    ERR_TOOL_FAILED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.safety import (
    check_sudo_ready,
    guard_not_system_device,
    priv_prefix,
    reload_kernel_partition_table,
    split_part_name,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.scanner import parse_parted_free

ALLOWED_FLAGS: frozenset[str] = frozenset({"boot", "esp", "hidden", "msftdata", "lba", "swap"})
MBR_MAX_BYTES = 2 * (1024**4)


def run_checked(argv: list[str], fail_msg: str) -> subprocess.CompletedProcess[str]:
    """Run subprocess safely and raise ERR_TOOL_FAILED on OSError or non-zero exit."""
    try:
        res = subprocess.run(argv, capture_output=True, text=True)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {exc}") from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise DiskEngineError(ERR_TOOL_FAILED, f"{fail_msg}: {detail}")
    return res


def set_partition_flags_task(disk: str, partition: str, flags: list[str]) -> str:
    """Apply allowlisted parted flags to a non-OS partition."""
    validate_dev_name(disk)
    part_disk, part_num = split_part_name(partition)
    if part_disk != disk:
        raise DiskEngineError(ERR_PART_NOT_FOUND, f"/dev/{partition} not on /dev/{disk}.")
    check_sudo_ready()
    guard_not_system_device(disk)
    guard_not_system_device(partition)

    wanted = {str(f).strip().lower() for f in flags if str(f).strip()}
    unknown = wanted - ALLOWED_FLAGS
    if unknown:
        raise DiskEngineError(
            ERR_UNSUPPORTED_FS, f"Unsupported partition flag(s): {sorted(unknown)}"
        )

    pfx = priv_prefix()
    cur_res = run_checked(
        [*pfx, "parted", "-m", "-s", f"/dev/{disk}", "unit", "B", "print", "free"],
        f"Failed to read flags on /dev/{disk}",
    )
    current: set[str] = set()
    for entry in parse_parted_free(cur_res.stdout):
        if entry["type"] != "free" and entry["num"] == part_num:
            current = {f for f in entry.get("flags", []) if f in ALLOWED_FLAGS}
            break

    for flag in sorted(current - wanted):
        run_checked(
            [*pfx, "parted", "-s", f"/dev/{disk}", "set", part_num, flag, "off"],
            f"Failed to clear flag {flag}",
        )
    for flag in sorted(wanted - current):
        run_checked(
            [*pfx, "parted", "-s", f"/dev/{disk}", "set", part_num, flag, "on"],
            f"Failed to set flag {flag}",
        )

    reload_kernel_partition_table(disk)
    shown = ", ".join(sorted(wanted)) if wanted else "none"
    return f"Updated flags on /dev/{partition}: {shown}"


def convert_partition_table_task(disk: str, target_pttype: str) -> str:
    """Convert non-OS disk non-destructively between MBR (msdos) and GPT via sgdisk."""
    validate_dev_name(disk)
    check_sudo_ready()
    guard_not_system_device(disk)

    target = (target_pttype or "").strip().lower()
    if target not in {"gpt", "msdos", "dos"}:
        raise DiskEngineError(ERR_INVALID_PTTYPE, f"Unsupported target table: {target_pttype!r}.")
    want_gpt = target == "gpt"

    cur_res = run_checked(["lsblk", "-dno", "PTTYPE", f"/dev/{disk}"], "Failed to read PTTYPE")
    cur_pt = cur_res.stdout.strip().lower()
    if not cur_pt:
        raise DiskEngineError(
            ERR_INVALID_PTTYPE, f"Disk /dev/{disk} has no partition table to convert."
        )
    if (want_gpt and cur_pt == "gpt") or (not want_gpt and cur_pt in {"msdos", "dos"}):
        return f"Disk /dev/{disk} is already {'GPT' if want_gpt else 'MBR'}"

    unmount_device(disk)
    pfx = priv_prefix()
    dev_path = f"/dev/{disk}"

    if want_gpt:
        run_checked([*pfx, "sgdisk", "-g", dev_path], f"Failed to convert /dev/{disk} to GPT")
    else:
        parted_res = run_checked(
            [*pfx, "parted", "-m", "-s", dev_path, "unit", "B", "print", "free"],
            f"Failed to inspect partitions on /dev/{disk}",
        )
        real_entries = [e for e in parse_parted_free(parted_res.stdout) if e["type"] != "free"]
        if len(real_entries) > 4:
            raise DiskEngineError(
                ERR_OUT_OF_BOUNDS,
                f"MBR supports at most 4 primary partitions (found {len(real_entries)}).",
            )
        if any(int(e["end_b"]) >= MBR_MAX_BYTES for e in real_entries):
            raise DiskEngineError(
                ERR_OUT_OF_BOUNDS, "Cannot convert to MBR: partition extends beyond 2 TiB."
            )
        if not real_entries:
            run_checked([*pfx, "parted", "-s", dev_path, "mklabel", "msdos"], "Init empty MBR")
        else:
            nums = ":".join(str(e["num"]) for e in real_entries)
            run_checked(
                [*pfx, "sgdisk", "-m", nums, dev_path],
                f"Failed to convert /dev/{disk} to MBR",
            )

    reload_kernel_partition_table(disk)
    return f"Converted /dev/{disk} non-destructively to {'GPT' if want_gpt else 'MBR'}"
