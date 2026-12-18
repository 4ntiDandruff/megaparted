"""Windows bench repair from Linux: offline chntpw SAM reset (atomic backup) & BitLocker unlock."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from megaparted.core.clone_stream import cleanup_root_dir
from megaparted.core.errors import ERR_INVALID_DEVICE, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.safety import (
    check_sudo_ready,
    guard_not_system_device,
    priv_prefix,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.tool_caps import find_tool

RID_HEX_RE = re.compile(r"\A[0-9A-Fa-f]{1,8}\Z")
RECOVERY_KEY_RE = re.compile(r"\A\d{6}(?:-\d{6}){7}\Z")
CHNTPW_ROW_RE = re.compile(
    r"^\|\s*([0-9A-Fa-f]{4})\s*\|\s*(.+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|$"
)


@dataclass(frozen=True)
class WindowsUserEntry:
    """Local Windows user account parsed from SAM hive via `chntpw -l`."""

    rid: str
    username: str
    is_admin: bool
    is_locked: bool


@dataclass(frozen=True)
class BitLockerSession:
    """Active decrypted BitLocker mount session managed by MegaParted."""

    partition: str
    raw_dir: str
    mount_dir: str
    read_only: bool


def parse_chntpw_users(stdout: str) -> list[WindowsUserEntry]:
    """Parse local user rows from `chntpw -l SAM` output."""
    users: list[WindowsUserEntry] = []
    for line in stdout.splitlines():
        m = CHNTPW_ROW_RE.match(line.strip())
        if not m:
            continue
        rid = m.group(1).lower()
        name = m.group(2).strip()
        admin = "admin" in m.group(3).lower()
        locked = bool(m.group(4).strip())
        if name and not name.startswith("-"):
            users.append(WindowsUserEntry(rid, name, admin, locked))
    return users


def _find_case_insensitive_path(base: Path, parts: tuple[str, ...]) -> Path | None:
    cur = base
    for target in parts:
        if not cur.is_dir():
            return None
        match = next((p for p in cur.iterdir() if p.name.lower() == target.lower()), None)
        if match is None:
            return None
        cur = match
    return cur


def _c_env() -> dict[str, str]:
    return {**os.environ, "LC_ALL": "C"}


def _existing_mountpoint(partition: str) -> str | None:
    res = subprocess.run(
        ["lsblk", "-J", "-o", "MOUNTPOINTS", f"/dev/{partition}"], capture_output=True, text=True
    )
    if res.returncode != 0:
        return None
    try:
        devs = json.loads(res.stdout).get("blockdevices", [])
    except json.JSONDecodeError:
        return None
    for d in devs:
        for mp in d.get("mountpoints") or []:
            if isinstance(mp, str) and mp and mp != "[SWAP]":
                return mp
    return None


def list_windows_sam_users(partition: str) -> list[WindowsUserEntry]:
    """List local Windows SAM users via chntpw (reuses existing mount if already mounted)."""
    validate_dev_name(partition)
    check_sudo_ready()
    chntpw_bin = find_tool("chntpw")
    if not chntpw_bin:
        raise DiskEngineError(ERR_TOOL_FAILED, "chntpw is not installed (install chntpw).")

    pfx, existing_mp = priv_prefix(), _existing_mountpoint(partition)
    tmp_mnt = "" if existing_mp else tempfile.mkdtemp(prefix="mp_sam_ro_", dir="/tmp")
    scan_root = existing_mp or tmp_mnt
    try:
        if tmp_mnt:
            mr = subprocess.run(
                [*pfx, "mount", "-t", "ntfs-3g", "-o", "ro", f"/dev/{partition}", tmp_mnt],
                capture_output=True, text=True,
            )
            if mr.returncode != 0:
                mr = subprocess.run(
                    [*pfx, "mount", "-o", "ro", f"/dev/{partition}", tmp_mnt],
                    capture_output=True, text=True,
                )
            if mr.returncode != 0:
                raise DiskEngineError(
                    ERR_TOOL_FAILED, f"Failed to mount /dev/{partition} RO: {mr.stderr.strip()}"
                )
        sam_path = _find_case_insensitive_path(
            Path(scan_root), ("Windows", "System32", "config", "SAM")
        )
        if sam_path is None:
            raise DiskEngineError(
                ERR_TOOL_FAILED, f"No Windows/System32/config/SAM hive found on /dev/{partition}."
            )
        res = subprocess.run(
            [*pfx, chntpw_bin, "-l", str(sam_path)], capture_output=True, text=True, env=_c_env()
        )
        return parse_chntpw_users(res.stdout)
    finally:
        if tmp_mnt:
            subprocess.run([*pfx, "umount", tmp_mnt], capture_output=True)
            cleanup_root_dir(tmp_mnt)


def reset_windows_user_password(
    partition: str,
    rid_hex: str,
    clear_password: bool = True,
    unlock_account: bool = True,
) -> str:
    """Create atomic timestamped SAM/SYSTEM backup, then clear password/unlock via chntpw."""
    validate_dev_name(partition)
    clean_rid = (rid_hex or "").strip().lower().removeprefix("0x")
    if not RID_HEX_RE.match(clean_rid):
        raise DiskEngineError(ERR_INVALID_DEVICE, f"Invalid Windows user RID: {rid_hex!r}")
    if not clear_password and not unlock_account:
        raise DiskEngineError(ERR_INVALID_DEVICE, "Select Clear Password and/or Unlock Account.")

    check_sudo_ready()
    guard_not_system_device(partition)
    chntpw_bin = find_tool("chntpw")
    if not chntpw_bin:
        raise DiskEngineError(ERR_TOOL_FAILED, "chntpw is not installed (install chntpw).")

    unmount_device(partition)
    pfx = priv_prefix()
    tmp_mnt = tempfile.mkdtemp(prefix="mp_sam_rw_", dir="/tmp")
    try:
        mnt_res = subprocess.run(
            [
                *pfx, "mount", "-t", "ntfs-3g", "-o", "remove_hiberfile",
                f"/dev/{partition}", tmp_mnt,
            ],
            capture_output=True, text=True,
        )
        if mnt_res.returncode != 0:
            subprocess.run([*pfx, "ntfsfix", "-d", f"/dev/{partition}"], capture_output=True)
            mnt_res = subprocess.run(
                [*pfx, "mount", "-t", "ntfs-3g", f"/dev/{partition}", tmp_mnt],
                capture_output=True, text=True,
            )
        if mnt_res.returncode != 0:
            raise DiskEngineError(
                ERR_TOOL_FAILED, f"Failed to mount /dev/{partition} RW: {mnt_res.stderr.strip()}"
            )

        cfg_dir = _find_case_insensitive_path(Path(tmp_mnt), ("Windows", "System32", "config"))
        sam_path = _find_case_insensitive_path(cfg_dir, ("SAM",)) if cfg_dir else None
        sys_path = _find_case_insensitive_path(cfg_dir, ("SYSTEM",)) if cfg_dir else None
        if cfg_dir is None or sam_path is None:
            raise DiskEngineError(
                ERR_TOOL_FAILED, f"Windows SAM hive not found on /dev/{partition}."
            )

        # Mandatory atomic timestamped backup before hive mutation
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sam_bak = cfg_dir / f"SAM.bak_{stamp}"
        cp_sam = subprocess.run(
            [*pfx, "cp", str(sam_path), str(sam_bak)], capture_output=True, text=True
        )
        if cp_sam.returncode != 0 or not sam_bak.exists():
            raise DiskEngineError(
                ERR_TOOL_FAILED, "Failed to create mandatory SAM backup; aborted."
            )
        if sys_path is not None:
            subprocess.run(
                [*pfx, "cp", str(sys_path), str(cfg_dir / f"SYSTEM.bak_{stamp}")],
                capture_output=True,
            )

        steps = (["1"] if clear_password else []) + (["2"] if unlock_account else []) + ["q", "y"]
        stdin_seq = "\n".join(steps) + "\n"

        run = subprocess.run(
            [*pfx, chntpw_bin, "-u", f"0x{clean_rid}", str(sam_path)],
            input=stdin_seq, capture_output=True, text=True, env=_c_env(),
        )
        if run.returncode not in (0, 2):
            raise DiskEngineError(ERR_TOOL_FAILED, f"chntpw failed (rc={run.returncode}).")
        subprocess.run(["sync"], capture_output=True)
        return f"Updated account 0x{clean_rid} on /dev/{partition} (Backup: {sam_bak.name})"
    finally:
        subprocess.run([*pfx, "umount", tmp_mnt], capture_output=True)
        cleanup_root_dir(tmp_mnt)


def validate_bitlocker_secret(secret: str, use_user_password: bool = False) -> str:
    """Validate 48-digit BitLocker Recovery Key or non-empty user password."""
    clean = (secret or "").strip()
    if use_user_password:
        if not clean:
            raise DiskEngineError(ERR_INVALID_DEVICE, "BitLocker user password cannot be empty.")
        return clean
    if not RECOVERY_KEY_RE.match(clean):
        raise DiskEngineError(
            ERR_INVALID_DEVICE,
            "Invalid BitLocker Recovery Key (expected 8 groups of 6 digits separated by '-').",
        )
    return clean


def unlock_bitlocker_partition(
    partition: str,
    secret: str,
    use_user_password: bool = False,
    read_only: bool = True,
) -> BitLockerSession:
    """Decrypt a BitLocker volume via dislocker and mount its virtual NTFS image."""
    validate_dev_name(partition)
    clean_secret = validate_bitlocker_secret(secret, use_user_password)
    check_sudo_ready()
    if not read_only:
        guard_not_system_device(partition)

    dis_bin = find_tool("dislocker") or find_tool("dislocker-fuse")
    if not dis_bin:
        raise DiskEngineError(ERR_TOOL_FAILED, "dislocker is not installed (install dislocker).")

    pfx = priv_prefix()
    raw_dir = tempfile.mkdtemp(prefix=f"mp_bl_raw_{partition}_", dir="/tmp")
    mnt_dir = tempfile.mkdtemp(prefix=f"mp_bl_mnt_{partition}_", dir="/tmp")
    flag = f"-u{clean_secret}" if use_user_password else f"-p{clean_secret}"
    try:
        dec = subprocess.run(
            [*pfx, dis_bin, "-V", f"/dev/{partition}", flag, "--", raw_dir],
            capture_output=True, text=True,
        )
        if dec.returncode != 0:
            raise DiskEngineError(
                ERR_TOOL_FAILED,
                f"dislocker failed on /dev/{partition}: {(dec.stderr or dec.stdout).strip()}",
            )
        img = str(Path(raw_dir) / "dislocker-file")
        opts = "loop,ro" if read_only else "loop"
        mnt = subprocess.run(
            [*pfx, "mount", "-t", "ntfs-3g", "-o", opts, img, mnt_dir],
            capture_output=True, text=True,
        )
        if mnt.returncode != 0:
            raise DiskEngineError(
                ERR_TOOL_FAILED, f"Unlocked image but NTFS mount failed: {mnt.stderr.strip()}"
            )
        return BitLockerSession(partition, raw_dir, mnt_dir, read_only)
    except Exception:
        subprocess.run([*pfx, "umount", mnt_dir], capture_output=True)
        subprocess.run([*pfx, "umount", raw_dir], capture_output=True)
        cleanup_root_dir(mnt_dir)
        cleanup_root_dir(raw_dir)
        raise


def lock_bitlocker_session(session: BitLockerSession) -> str:
    """Cleanly unmount both the decrypted NTFS mount and dislocker virtual layer."""
    pfx = priv_prefix()
    subprocess.run([*pfx, "umount", session.mount_dir], capture_output=True)
    subprocess.run([*pfx, "umount", session.raw_dir], capture_output=True)
    cleanup_root_dir(session.mount_dir)
    cleanup_root_dir(session.raw_dir)
    return f"Locked and unmounted BitLocker session for /dev/{session.partition}"
