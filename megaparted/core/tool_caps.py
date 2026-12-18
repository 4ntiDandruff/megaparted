"""Dynamic runtime CLI capability probing for graceful feature degradation across hosts."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass

_EXTRA_BIN_DIRS = ("/usr/sbin", "/sbin", "/usr/bin", "/bin")

PARTCLONE_MAP: dict[str, str] = {
    "ext2": "partclone.ext2",
    "ext3": "partclone.ext3",
    "ext4": "partclone.ext4",
    "ntfs": "partclone.ntfs",
    "fat32": "partclone.fat32",
    "vfat": "partclone.fat32",
    "exfat": "partclone.exfat",
    "btrfs": "partclone.btrfs",
}

_INSTALL_HINTS: dict[str, str] = {
    "ddrescue": "Install package 'gddrescue' to enable bad-sector resilient Disk/Partition Clone.",
    "partclone": "Install package 'partclone' to enable fast used-blocks Smart Partition Clone.",
    "testdisk": "Install package 'testdisk' to enable Partition Recovery scanning.",
    "efibootmgr": "Install package 'efibootmgr' to manage UEFI NVRAM boot entries.",
    "chntpw": "Install package 'chntpw' to reset offline Windows passwords.",
    "dislocker": "Install package 'dislocker' to unlock BitLocker volumes.",
}


def _search_path() -> str:
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    for extra in _EXTRA_BIN_DIRS:
        if extra not in parts:
            parts.append(extra)
    return os.pathsep.join(parts)


def find_tool(binary_name: str) -> str | None:
    """Locate a Linux CLI utility across PATH plus /usr/sbin and /sbin."""
    return shutil.which(binary_name, path=_search_path())


@dataclass(frozen=True)
class ToolCapabilities:
    """Detected availability of optional v0.4.0 workbench CLI backends."""

    ddrescue: bool = False
    partclone_bins: tuple[tuple[str, str], ...] = ()
    testdisk: bool = False
    efibootmgr: bool = False
    chntpw: bool = False
    dislocker: bool = False
    smartctl: bool = False
    badblocks: bool = False

    def partclone_for(self, fstype: str | None) -> str | None:
        """Return absolute path of partclone.<fs> binary if supported and installed."""
        fs = (fstype or "").strip().lower()
        mapping = dict(self.partclone_bins)
        return mapping.get(fs)

    @property
    def has_clone(self) -> bool:
        return self.ddrescue or bool(self.partclone_bins)

    @property
    def has_windows_tools(self) -> bool:
        return self.efibootmgr or self.chntpw or self.dislocker


def probe_capabilities() -> ToolCapabilities:
    """Inspect host system binaries once without executing external processes."""
    pc_found: list[tuple[str, str]] = []
    for fs, binary in PARTCLONE_MAP.items():
        path = find_tool(binary)
        if path:
            pc_found.append((fs, path))

    return ToolCapabilities(
        ddrescue=bool(find_tool("ddrescue")),
        partclone_bins=tuple(pc_found),
        testdisk=bool(find_tool("testdisk")),
        efibootmgr=bool(find_tool("efibootmgr")),
        chntpw=bool(find_tool("chntpw")),
        dislocker=bool(find_tool("dislocker") or find_tool("dislocker-fuse")),
        smartctl=bool(find_tool("smartctl")),
        badblocks=bool(find_tool("badblocks")),
    )


def missing_tool_hint(tool_key: str) -> str:
    """Return clear install guidance tooltip when an optional tool is missing."""
    return _INSTALL_HINTS.get(tool_key, f"Install package '{tool_key}' to enable this feature.")
