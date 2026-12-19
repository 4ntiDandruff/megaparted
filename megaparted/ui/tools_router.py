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
        if disk.is_system:
            win.banners.show_notice(f"Wipe Disk is locked on OS disk /dev/{disk.name}.", True)
            return True
        from megaparted.ui.dialogs_wipe import WipeMethodDialog

        dlg = WipeMethodDialog(f"Disk /dev/{disk.name}", disk.name, win)
        dlg.exec()
        if dlg.did_mutate:
            win.start_scan()
        return True
    if action_key == "wipe_part" and part is not None and not part.is_unallocated:
        if disk is not None and disk.is_system:
            win.banners.show_notice(f"Wipe Partition is locked on OS disk /dev/{disk.name}.", True)
            return True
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
    if action_key == "space_analyzer":
        from megaparted.ui.dialogs_analyzer import DiskSpaceAnalyzerDialog
        mp = part.mountpoints[0] if (part and part.mountpoints) else ""
        DiskSpaceAnalyzerDialog(mp, win).exec()
        return True
    if action_key == "duplicate_finder":
        from megaparted.ui.dialogs_freeup import DuplicateFinderDialog
        DuplicateFinderDialog("", win).exec()
        return True
    if action_key == "delete_large":
        from megaparted.ui.dialogs_freeup import LargeFilesDialog
        LargeFilesDialog("", win).exec()
        return True
    if action_key == "pc_cleaner":
        from megaparted.ui.dialogs_freeup import PcCleanerDialog
        PcCleanerDialog(win).exec()
        return True
    if action_key == "app_mover":
        from megaparted.ui.dialogs_freeup import AppMoverDialog
        AppMoverDialog(win).exec()
        return True
    if action_key in {"backup_disk", "backup_part", "restore_image"}:
        from megaparted.ui.dialogs_backup import BackupRestoreDialog
        dlg_b = BackupRestoreDialog(win.staging.real_disks, action_key, win)
        dlg_b.exec()
        if dlg_b.did_mutate:
            win.start_scan()
        return True
    if action_key == "migrate_os":
        from PyQt6.QtWidgets import QDialog

        from megaparted.ui.dialogs_backup import CloneSettingsDialog, MigrateOsDialog
        from megaparted.ui.dialogs_clone import CloneDiskDialog
        mdlg = MigrateOsDialog(win.staging.real_disks, win)
        if mdlg.exec() == QDialog.DialogCode.Accepted:
            src, tgt = mdlg.selected_disks()
            if src and tgt:
                CloneSettingsDialog(src, tgt, win).exec()
                cd = CloneDiskDialog(src, win.staging.real_disks, win)
                cd.exec()
                if cd.did_mutate:
                    win.start_scan()
        return True
    if action_key == "boot_repair":
        from megaparted.ui.dialogs_boot_repair import BootRepairDialog
        BootRepairDialog(win.staging.real_disks, win).exec()
        return True
    if action_key == "recover_data":
        from megaparted.ui.dialogs_boot_repair import DataRecoveryDialog
        DataRecoveryDialog(win.staging.real_disks, win).exec()
        return True
    if action_key in {"vhd_create", "vhd_attach", "vhd_detach"}:
        from megaparted.ui.dialogs_vhd import VirtualDiskDialog
        dlg_v = VirtualDiskDialog(action_key, win)
        dlg_v.exec()
        if dlg_v.did_mutate:
            win.start_scan()
        return True
    if action_key == "bootable_media":
        from megaparted.ui.dialogs_tools_extra import BootableMediaDialog
        dlg_u = BootableMediaDialog(win.staging.real_disks, win)
        dlg_u.exec()
        if dlg_u.did_mutate:
            win.start_scan()
        return True
    if action_key == "extend_wizard":
        from PyQt6.QtWidgets import QDialog

        from megaparted.ui.dialogs_adjust import OneClickAdjustDialog
        from megaparted.ui.dialogs_tools_extra import ExtendWizardDialog
        ew = ExtendWizardDialog(win.staging.sim_disks, win)
        if ew.exec() == QDialog.DialogCode.Accepted:
            ed, ep = ew.selected_target()
            if ed and ep:
                adj = OneClickAdjustDialog(ed, ep, win)
                if adj.exec() == QDialog.DialogCode.Accepted:
                    win.enqueue_ops(adj.planned_ops())
        return True
    if action_key == "users_groups":
        from megaparted.ui.dialogs_tools_extra import UsersGroupsDialog
        UsersGroupsDialog(win).exec()
        return True
    if action_key == "hw_readiness":
        from megaparted.ui.dialogs_tools_extra import ReadinessDialog
        ReadinessDialog(win).exec()
        return True
    if action_key == "dynamic_disk":
        win.banners.show_notice(
            "Linux LVM/MDADM volumes are read-only; use Basic GPT/MBR disks for partitioning."
        )
        return True
    return False
