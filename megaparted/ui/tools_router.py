"""Wave 2 AOMEI tool-suite action router (Test, Wipe, Free up, Recover, Backup, Tools, VHD)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from megaparted.ui.main_window import MainWindow


def route_wave2_action(win: MainWindow, action_key: str) -> bool:
    """Dispatch Wave 2 AOMEI tool suite dialogs; return True if handled."""
    if action_key == "disk_speed":
        from megaparted.ui.dialogs_speed import DiskSpeedTestDialog

        DiskSpeedTestDialog(win.staging.real_disks, win).exec()
        return True
    return False
