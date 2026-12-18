"""Wave 2 AOMEI tool-suite action router (Test, Wipe, Free up, Recover, Backup, Tools, VHD)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from megaparted.ui.main_window import MainWindow


def route_wave2_action(win: MainWindow, action_key: str) -> bool:
    """Dispatch Wave 2 AOMEI tool suite dialogs; return True if handled."""
    disk, part = win._find_selected()
    if action_key == "disk_speed":
        from megaparted.ui.dialogs_speed import DiskSpeedTestDialog

        DiskSpeedTestDialog(win.staging.real_disks, win).exec()
        return True
    if action_key == "wipe_disk" and disk is not None:
        from megaparted.ui.dialogs_wipe import WipeMethodDialog

        dlg = WipeMethodDialog(f"Disk /dev/{disk.name}", disk.name, win)
        dlg.exec()
        if dlg.did_mutate:
            win.start_scan()
        return True
    if action_key == "wipe_part" and part is not None and not part.is_unallocated:
        from megaparted.ui.dialogs_wipe import WipeMethodDialog

        dlg = WipeMethodDialog(f"Partition /dev/{part.name}", part.name, win)
        dlg.exec()
        if dlg.did_mutate:
            win.start_scan()
        return True
    if action_key == "shred_files":
        from megaparted.ui.dialogs_wipe import ShredFilesDialog

        ShredFilesDialog(win).exec()
        return True
    if action_key == "ssd_secure_erase":
        from megaparted.ui.dialogs_wipe import SsdSecureEraseDialog

        dlg_e = SsdSecureEraseDialog(win.staging.real_disks, win)
        dlg_e.exec()
        if dlg_e.did_mutate:
            win.start_scan()
        return True
    return False
