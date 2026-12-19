"""AOMEI 4-method Wipe engine (Zero/Random/DoD/Gutmann), Shred Files & SSD Secure Erase."""

from __future__ import annotations

import contextlib
import subprocess
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from megaparted.core.errors import (
    ERR_OUT_OF_BOUNDS,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_TOOL_FAILED,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo
from megaparted.core.safety import (
    guard_not_system_device,
    priv_prefix,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.tool_caps import find_tool


@dataclass(frozen=True)
class WipeMethodSpec:
    """Wipe algorithm specification matching AOMEI Safety/Speed rating indicators."""

    key: str
    title: str
    subtitle: str
    default_passes: int
    min_passes: int
    max_passes: int
    safety: int  # 1..4 shields
    speed: int   # 1..4 bolts


WIPE_METHODS: dict[str, WipeMethodSpec] = {
    "zero": WipeMethodSpec(
        "zero", "Fill sectors with Zero", "Safe & quick single-pass zero fill", 1, 1, 1, 1, 4
    ),
    "random": WipeMethodSpec(
        "random", "Fill sectors with random data", "Single-pass cryptographic random overwrite",
        1, 1, 1, 2, 4,
    ),
    "dod": WipeMethodSpec(
        "dod", "DoD 5220.22-M", "1-7 passes military wipe + zero finish", 3, 1, 7, 3, 2
    ),
    "gutmann": WipeMethodSpec(
        "gutmann", "Gutmann (35 passes)", "Maximum forensic overwrite", 35, 35, 35, 4, 1
    ),
}

CRITICAL_SYSTEM_PREFIXES: tuple[str, ...] = (
    "/boot", "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64",
    "/var/lib/dpkg", "/proc", "/sys", "/dev",
)
CRITICAL_EXACT_ROOTS: frozenset[str] = frozenset({"/", "/var", "/root", "/home"})


def assert_safe_shred_path(raw_path: str | Path) -> Path:
    """Block critical OS roots and system directories from destructive file operations."""
    p = Path(raw_path).resolve()
    s = str(p)
    if s in CRITICAL_EXACT_ROOTS:
        raise DiskEngineError(ERR_SYSTEM_DISK_LOCKED, f"Protected system root refused: {s}")
    for pref in CRITICAL_SYSTEM_PREFIXES:
        if s == pref or s.startswith(pref + "/"):
            raise DiskEngineError(ERR_SYSTEM_DISK_LOCKED, f"Protected system path refused: {s}")
    return p


def _run_cancellable(
    cmd: list[str], cancel_ev: threading.Event | None
) -> tuple[int, str, bool]:
    """Run command with Popen polling cancel_ev; returns (rc, stderr_text, cancelled)."""
    proc: subprocess.Popen[str] | None = None
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err_f:
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=err_f, text=True)
            while proc.poll() is None:
                if cancel_ev is not None and cancel_ev.is_set():
                    with contextlib.suppress(OSError):
                        proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        with contextlib.suppress(OSError):
                            proc.kill()
                        with contextlib.suppress(subprocess.TimeoutExpired, OSError):
                            proc.wait(timeout=2)
                    return -15, "", True
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=0.2)
            rc = int(proc.returncode or 0)
            err_f.seek(0)
            return rc, err_f.read(8192).strip(), False
        finally:
            if proc is not None and proc.poll() is None:
                with contextlib.suppress(OSError):
                    proc.kill()


def wipe_block_device(
    dev_name: str,
    method: str = "zero",
    passes: int | None = None,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> str:
    """Securely wipe a non-OS disk or partition using one of 4 AOMEI methods."""
    validate_dev_name(dev_name)
    guard_not_system_device(dev_name)
    spec = WIPE_METHODS.get(method)
    if spec is None:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Unknown wipe method: {method}")
    n_passes = spec.default_passes if passes is None else int(passes)
    if not (spec.min_passes <= n_passes <= spec.max_passes):
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS,
            f"Passes must be between {spec.min_passes} and {spec.max_passes} for {spec.title}.",
        )
    if cancel_ev is not None and cancel_ev.is_set():
        return f"Wipe cancelled before writing /dev/{dev_name}."

    unmount_device(dev_name)
    dev_path = f"/dev/{dev_name}"
    if progress_cb:
        progress_cb(10, f"Wiping {dev_path} ({spec.title})...")

    if method == "zero":
        cmd = [*priv_prefix(), "dd", "if=/dev/zero", f"of={dev_path}", "bs=4M", "conv=fsync"]
    elif method == "random":
        cmd = [*priv_prefix(), "shred", "-n", "1", dev_path]
    else:
        cmd = [*priv_prefix(), "shred", "-n", str(n_passes), "-z", dev_path]

    try:
        rc, err_txt, cancelled = _run_cancellable(cmd, cancel_ev)
    except OSError as exc:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Wipe command failed: {exc}") from exc
    if cancelled:
        return f"Wipe cancelled on {dev_path}."
    # dd hits end-of-device with rc=1 and 'No space left on device' on normal completion
    is_normal_dd_eof = method == "zero" and "no space left on device" in err_txt.lower()
    if rc != 0 and not is_normal_dd_eof:
        raise DiskEngineError(ERR_TOOL_FAILED, f"Wipe failed: {err_txt or f'exit {rc}'}")
    if progress_cb:
        progress_cb(100, f"Completed {spec.title} on {dev_path}.")
    return f"Wiped {dev_path} using {spec.title} ({n_passes} pass(es))."


def shred_paths(
    paths: list[str | Path],
    passes: int = 3,
    cancel_ev: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> int:
    """Irreversibly shred files/folders after blocking all critical OS system paths."""
    if not (1 <= passes <= 35):
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Shred passes must be 1..35.")
    safe_targets = [assert_safe_shred_path(p) for p in paths]
    files: list[Path] = []
    dirs: list[Path] = []
    for t in safe_targets:
        if not t.exists():
            continue
        if t.is_file() or t.is_symlink():
            files.append(t)
        elif t.is_dir():
            for child in sorted(t.rglob("*"), reverse=True):
                assert_safe_shred_path(child)
                if child.is_file() or child.is_symlink():
                    files.append(child)
                elif child.is_dir():
                    dirs.append(child)
            dirs.append(t)

    destroyed = 0
    total = max(1, len(files))
    for idx, f in enumerate(files, 1):
        if cancel_ev is not None and cancel_ev.is_set():
            break
        if progress_cb:
            progress_cb(round((idx / total) * 95), f"Shredding {f.name}...")
        if f.is_symlink():
            f.unlink(missing_ok=True)
        else:
            res = subprocess.run(
                ["shred", "-u", "-z", "-n", str(passes), str(f)],
                capture_output=True, text=True,
            )
            if res.returncode != 0:
                raise DiskEngineError(
                    ERR_TOOL_FAILED, f"shred failed on {f}: {res.stderr.strip()}"
                )
        destroyed += 1

    for d in dirs:
        with contextlib.suppress(OSError):
            d.rmdir()
    if progress_cb:
        progress_cb(100, f"Shredded {destroyed} file(s).")
    return destroyed


def probe_ssd_erase_cap(disk: DiskInfo) -> dict[str, object]:
    """Probe NVMe or SATA hdparm security capability without modifying the drive."""
    if disk.is_system:
        return {"supported": False, "frozen": False, "tool": "-", "reason": "OS Disk Locked"}
    if disk.is_usb:
        return {"supported": False, "frozen": False, "tool": "-", "reason": "USB unsupported"}
    if (disk.bus_type or disk.tran or "").lower() == "nvme":
        has_nvme = bool(find_tool("nvme"))
        return {
            "supported": has_nvme, "frozen": False,
            "tool": "nvme-cli" if has_nvme else "nvme missing",
            "reason": "Ready for NVMe Format" if has_nvme else "Install nvme-cli",
        }
    hdparm_bin = find_tool("hdparm")
    if not hdparm_bin:
        return {
            "supported": False, "frozen": False,
            "tool": "hdparm missing", "reason": "Install hdparm",
        }
    try:
        res = subprocess.run(
            [*priv_prefix(), hdparm_bin, "-I", disk.path],
            capture_output=True, text=True, timeout=5,
        )
        out = res.stdout.lower()
        frozen = "not\tfrozen" not in out and "not frozen" not in out and "frozen" in out
        supp = "supported: enhanced erase" in out or "security erase" in out
        reason = "Drive is FROZEN (sleep/resume PC to unfreeze)" if frozen else (
            "SATA Security Erase ready" if supp else "Security Erase not reported"
        )
        return {
            "supported": supp and not frozen, "frozen": frozen,
            "tool": "hdparm", "reason": reason,
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"supported": False, "frozen": False, "tool": "hdparm", "reason": str(exc)}


def ssd_secure_erase(disk: DiskInfo) -> str:
    """Execute factory SSD Secure Erase on a non-OS, non-USB NVMe or SATA SSD."""
    validate_dev_name(disk.name)
    if disk.is_system:
        raise DiskEngineError(
            ERR_SYSTEM_DISK_LOCKED, f"SSD Secure Erase blocked on OS /dev/{disk.name}."
        )
    guard_not_system_device(disk.name)
    if disk.is_usb:
        raise DiskEngineError(
            ERR_OUT_OF_BOUNDS, "SSD Secure Erase is not supported over USB bridges."
        )
    unmount_device(disk.name)
    if (disk.bus_type or disk.tran or "").lower() == "nvme":
        nvme_bin = find_tool("nvme") or "nvme"
        res = subprocess.run(
            [*priv_prefix(), nvme_bin, "format", disk.path, "-s", "1", "--force"],
            capture_output=True, text=True,
        )
        if res.returncode != 0:
            raise DiskEngineError(ERR_TOOL_FAILED, f"nvme format failed: {res.stderr.strip()}")
        return f"NVMe Secure Erase completed on {disk.path}."
    hdparm_bin = find_tool("hdparm") or "hdparm"
    p1 = subprocess.run(
        [*priv_prefix(), hdparm_bin, "--user-master", "u",
         "--security-set-pass", "MegaParted", disk.path],
        capture_output=True, text=True,
    )
    if p1.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"hdparm set-pass failed: {p1.stderr.strip()}")
    p2 = subprocess.run(
        [*priv_prefix(), hdparm_bin, "--user-master", "u",
         "--security-erase", "MegaParted", disk.path],
        capture_output=True, text=True,
    )
    if p2.returncode != 0:
        raise DiskEngineError(ERR_TOOL_FAILED, f"hdparm security-erase failed: {p2.stderr.strip()}")
    return f"SATA SSD Secure Erase completed on {disk.path}."
