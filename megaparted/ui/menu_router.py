"""Router for AOMEI 9-category ribbon popovers & top-right hamburger utility actions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QApplication, QComboBox, QFormLayout, QLabel

from megaparted import __version__
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE

if TYPE_CHECKING:
    from megaparted.ui.main_window import MainWindow


class SettingsDialog(ThemedDialog):
    """AOMEI-style general settings dialog (default size unit & temperature unit)."""

    def __init__(self, prefs: dict[str, str], parent=None) -> None:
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

    def __init__(self, parent=None) -> None:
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


# Map ribbon popover keys to existing or upcoming action keys
_ALIAS_MAP: dict[str, str] = {
    "wipe_disk": "wipe_init",
    "uefi_boot": "win_tools",
    "win_password": "win_tools",
    "bitlocker": "win_tools",
}


def route_category_action(win: MainWindow, action_key: str) -> None:
    """Dispatch an action clicked from one of the 9 AOMEI top category popovers."""
    mapped = _ALIAS_MAP.get(action_key, action_key)
    win.handle_action(mapped)


def open_settings_dialog(win: MainWindow) -> None:
    """Open Settings dialog and store updated display preferences on MainWindow."""
    dlg = SettingsDialog(win.prefs, win)
    if dlg.exec():
        win.prefs.update(dlg.result_prefs())
        win.banners.show_notice(
            f"Settings saved: unit={win.prefs['size_unit']}, temp={win.prefs['temp_unit']}."
        )


def copy_session_logs(win: MainWindow) -> None:
    """Copy current disk topology & pending queue snapshot to system clipboard."""
    lines = [f"MegaParted v{__version__} Session Log"]
    lines.append(f"Disks detected: {len(win.staging.sim_disks)}")
    for d in win.staging.sim_disks:
        lines.append(
            f"- /dev/{d.name} ({d.size_human}, {d.pttype or 'uninit'}, "
            f"OS={d.is_system}, parts={sum(1 for s in d.layout if not s.is_unallocated)})"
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

    disk, part = win._find_selected()
    if disk is None:
        return False
    if action_key == "quick_partition":
        dlg = QuickPartitionDialog(disk, win)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                for op in dlg.planned_ops():
                    win.enqueue_op(op)
            except DiskEngineError as exc:
                win.banners.show_notice(str(exc), True)
        return True
    if action_key == "one_click_adjust" and part is not None and not part.is_unallocated:
        dlg_a = OneClickAdjustDialog(disk, part, win)
        if dlg_a.exec() == QDialog.DialogCode.Accepted:
            try:
                for op in dlg_a.planned_ops():
                    win.enqueue_op(op)
            except DiskEngineError as exc:
                win.banners.show_notice(str(exc), True)
        return True
    return False
