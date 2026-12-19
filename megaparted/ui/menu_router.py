"""Router for AOMEI 9-category ribbon popovers & top-right hamburger utility actions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QApplication, QComboBox, QFormLayout, QLabel, QWidget

from megaparted import __version__
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE

if TYPE_CHECKING:
    from megaparted.core.models import DiskInfo, PartitionInfo
    from megaparted.ui.main_window import MainWindow


class SettingsDialog(ThemedDialog):
    """AOMEI-style general settings dialog (default size unit & temperature unit)."""

    def __init__(self, prefs: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__("Settings", width=440, parent=parent)
        self.add_header(
            "MegaParted Settings", "Configure display units and preferences.",
            icon_key="settings",
        )
        form = QFormLayout()
        form.setSpacing(10)
        self.cmb_unit = QComboBox()
        self.cmb_unit.addItems(["Auto (GB/MB)", "GB", "MB"])
        idx_u = self.cmb_unit.findText(prefs.get("size_unit", "Auto (GB/MB)"))
        if idx_u >= 0:
            self.cmb_unit.setCurrentIndex(idx_u)
        self.cmb_temp = QComboBox()
        self.cmb_temp.addItems(["Celsius (C)", "Fahrenheit (F)"])
        idx_t = self.cmb_temp.findText(prefs.get("temp_unit", "Celsius (C)"))
        if idx_t >= 0:
            self.cmb_temp.setCurrentIndex(idx_t)
        form.addRow("Default Size Unit:", self.cmb_unit)
        form.addRow("Temperature Display:", self.cmb_temp)
        self.body.addLayout(form)
        self.add_footer("Save", "Cancel")

    def result_prefs(self) -> dict[str, str]:
        return {
            "size_unit": self.cmb_unit.currentText(),
            "temp_unit": self.cmb_temp.currentText(),
        }


class AboutDialog(ThemedDialog):
    """Concise About MegaParted modal accessible from top-right hamburger menu."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("About MegaParted", width=440, parent=parent)
        self.add_header(
            f"MegaParted Partition Assistant v{__version__}",
            "Zero-bloat native Linux disk & partition servicing suite.",
            "info",
        )
        txt = QLabel(
            "Native PyQt6 + Linux storage toolchain (parted, sgdisk, util-linux, "
            "ddrescue, partclone, smartctl, testdisk, photorec, efibootmgr, chntpw, "
            "dislocker, qemu-img).\n\n"
            "OS-disk hardware write protection is permanently enforced at the core layer."
        )
        txt.setWordWrap(True)
        txt.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 13px;")
        self.body.addWidget(txt)
        self.add_footer("Close", "")


def route_category_action(win: MainWindow, action_key: str) -> None:
    """Dispatch an action clicked from one of the 9 AOMEI top category popovers."""
    win.handle_action(action_key)


def open_settings_dialog(win: MainWindow) -> None:
    """Open Settings dialog and store updated display preferences on MainWindow."""
    dlg = SettingsDialog(win.prefs, win)
    if dlg.exec():
        win.prefs.update(dlg.result_prefs())
        win._sync_all_views()
        win.banners.show_notice(
            f"Settings saved: unit={win.prefs['size_unit']}, temp={win.prefs['temp_unit']}."
        )


def copy_session_logs(win: MainWindow) -> None:
    """Copy current disk topology & pending queue snapshot to system clipboard."""
    lines = [f"MegaParted v{__version__} Session Log"]
    lines.append(f"Disks detected: {len(win.staging.sim_disks)}")
    lines.extend(
        f"- /dev/{d.name} ({d.size_human}, {d.pttype or 'uninit'}, "
        f"OS={d.is_system}, parts={sum(1 for s in d.layout if not s.is_unallocated)})"
        for d in win.staging.sim_disks
    )
    lines.append(f"Pending ops: {len(win.staging.pending_ops)}")
    for idx, op in enumerate(win.staging.pending_ops, 1):
        lines.append(f"  {idx}. [{op.op_type}] {op.desc}")
    if cb := QApplication.clipboard():
        cb.setText("\n".join(lines))
    win.banners.show_notice("Session diagnostics copied to clipboard.")


def open_about_dialog(win: MainWindow) -> None:
    """Display the About MegaParted modal dialog."""
    AboutDialog(win).exec()


def handle_multi_op_dialog(win: MainWindow, action_key: str) -> bool:
    """Handle Quick Partition and 1-Click Adjust Space dialogs returning 1..N staged ops."""
    from PyQt6.QtWidgets import QDialog

    from megaparted.core.errors import DiskEngineError
    from megaparted.ui.dialogs_adjust import OneClickAdjustDialog
    from megaparted.ui.dialogs_quick import QuickPartitionDialog
    from megaparted.ui.tools_router import route_wave2_action
    if route_wave2_action(win, action_key):
        return True
    disk, part = win._find_selected()
    if disk is None:
        return False
    if action_key == "quick_partition":
        if disk.is_system:
            win.banners.show_notice(f"Quick Partition is locked on OS disk /dev/{disk.name}.", True)
            return True
        dlg = QuickPartitionDialog(disk, win)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                win.enqueue_ops(dlg.planned_ops())
            except DiskEngineError as exc:
                win.banners.show_notice(str(exc), True)
        return True
    if action_key == "one_click_adjust" and part is not None and not part.is_unallocated:
        if disk.is_system:
            win.banners.show_notice(f"1-Click Adjust is locked on OS disk /dev/{disk.name}.", True)
            return True
        dlg_a = OneClickAdjustDialog(disk, part, win)
        if dlg_a.exec() == QDialog.DialogCode.Accepted:
            try:
                win.enqueue_ops(dlg_a.planned_ops())
            except DiskEngineError as exc:
                win.banners.show_notice(str(exc), True)
        return True
    if action_key == "rebuild_mbr":
        from megaparted.ui.dialogs_advanced import RebuildMbrDialog
        RebuildMbrDialog(disk, win).exec()
        return True
    if part is not None and not part.is_unallocated:
        return _handle_advanced_part_action(win, action_key, disk, part)
    return False


def _handle_advanced_part_action(
    win: MainWindow, key: str, disk: DiskInfo, part: PartitionInfo
) -> bool:
    from PyQt6.QtWidgets import QDialog

    from megaparted.core.errors import DiskEngineError
    from megaparted.core.ops_advanced_extra import (
        change_part_serial_uuid,
        change_part_type_id,
        defrag_partition,
        mount_or_unmount_part,
        set_part_active,
        set_part_hidden,
    )
    from megaparted.ui.dialogs_advanced import (
        AlignCheckDialog,
        MountpointDialog,
        SerialUuidDialog,
        TypeIdDialog,
    )

    try:
        if key == "align_check":
            AlignCheckDialog(part, win).exec()
            return True
        if key == "change_type_id":
            d = TypeIdDialog(disk, part, win)
            if d.exec() == QDialog.DialogCode.Accepted:
                msg = change_part_type_id(disk.name, part.name, d.type_code(), disk.pttype or "gpt")
                win.banners.show_notice(msg)
                win.start_scan()
            return True
        if key == "change_serial":
            d_s = SerialUuidDialog(part, win)
            if d_s.exec() == QDialog.DialogCode.Accepted:
                msg = change_part_serial_uuid(part.name, part.fstype or "", d_s.new_id())
                win.banners.show_notice(msg)
                win.start_scan()
            return True
        if key == "change_mount":
            d_m = MountpointDialog(part, win)
            if d_m.exec() == QDialog.DialogCode.Accepted:
                msg = mount_or_unmount_part(part.name, d_m.result_mountpoint())
                win.banners.show_notice(msg)
                win.start_scan()
            return True
        if key == "set_active":
            win.banners.show_notice(set_part_active(disk.name, part.name))
            win.start_scan()
            return True
        if key == "toggle_hidden":
            is_h = "hidden" in [f.lower() for f in part.flags]
            win.banners.show_notice(set_part_hidden(disk.name, part.name, not is_h))
            win.start_scan()
            return True
        if key == "defrag":
            mp = part.mountpoints[0] if part.mountpoints else ""
            win.banners.show_notice(defrag_partition(part.name, part.fstype or "", mp))
            return True
        if key == "convert_fs":
            win.banners.show_notice(
                "Linux has no safe in-place NTFS<->FAT32 converter; back up and Format Partition."
            )
            return True
        if key == "convert_primary_logical":
            win.banners.show_notice(
                "Primary/Logical applies to legacy MBR slots; convert to GPT for up to 128 primary."
            )
            return True
    except DiskEngineError as exc:
        win.banners.show_notice(str(exc), True)
        return True
    return False
