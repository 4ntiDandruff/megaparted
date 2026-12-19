"""AOMEI 2-column UEFI BIOS Boot Options Manager with 7-icon middle toolbar & Backup/Restore."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.ops_uefi import (
    EfiBootEntry,
    EfiBootState,
    delete_uefi_entry,
    export_uefi_state_json,
    parse_uefi_backup_json,
    read_uefi_entries,
    reboot_to_uefi_firmware,
    set_uefi_boot_order,
    set_uefi_next_boot,
    toggle_uefi_entry_active,
)
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.palette import PALETTE
from megaparted.workers.v04_worker import AsyncTaskWorker


class UefiBootTab(QWidget):
    """AOMEI 2-column UEFI Manager: Left Boot Order | Middle 7-Icon Bar | Right Details."""

    def __init__(self, available: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._available = available
        self._state: EfiBootState | None = None
        self._worker: AsyncTaskWorker | None = None
        self._post_banner = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        self.lbl_info = QLabel(
            "Loading UEFI NVRAM boot entries..."
            if available
            else "efibootmgr not installed or host booted in Legacy BIOS mode."
        )
        self.lbl_info.setWordWrap(True)
        lay.addWidget(self.lbl_info)

        # 2-column AOMEI split + middle 7-icon vertical toolbar
        mid = QHBoxLayout()
        mid.setSpacing(8)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["ID", "Boot Entry", "Status"])
        self.tree.setMinimumHeight(230)
        if hdr := self.tree.header():
            hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            hdr.resizeSection(0, 74)
            hdr.resizeSection(2, 108)
        self.tree.currentItemChanged.connect(self._on_sel_changed)
        mid.addWidget(self.tree, 3)

        # Middle vertical 7-icon toolbar matching AOMEI UEFI Manager
        tbar = QVBoxLayout()
        tbar.setSpacing(4)
        self.btn_up = self._tbtn("chevron_up", "Move Up in Boot Order", lambda: self._shift(-1))
        self.btn_down = self._tbtn("chevron_down", "Move Down", lambda: self._shift(1))
        self.btn_next = self._tbtn("bolt", "One-Time Boot Next", self._set_next)
        self.btn_toggle = self._tbtn("check", "Enable / Disable Entry", self._toggle_active)
        self.btn_del = self._tbtn("delete", "Delete Entry", self._delete_entry, PALETTE["danger"])
        self.btn_backup = self._tbtn("backup", "Backup UEFI Order (JSON)", self._backup_json)
        self.btn_restore = self._tbtn("recover", "Restore UEFI Order (JSON)", self._restore_json)
        self.btn_ref = self._tbtn("refresh", "Refresh UEFI Entries", self.refresh)
        self._item_btns = (self.btn_up, self.btn_down, self.btn_next, self.btn_toggle, self.btn_del)
        for b in (*self._item_btns, self.btn_backup, self.btn_restore, self.btn_ref):
            b.setEnabled(False)
            tbar.addWidget(b)
        self.btn_ref.setEnabled(available)
        self.btn_backup.setEnabled(available)
        self.btn_restore.setEnabled(available)
        tbar.addStretch(1)
        mid.addLayout(tbar)

        # Right Details card
        det = QFrame()
        det.setObjectName("targetCard")
        dl = QVBoxLayout(det)
        dl.setContentsMargins(12, 10, 12, 10)
        dl.setSpacing(6)
        dh = QLabel("BOOT ENTRY DETAILS")
        dh.setObjectName("sectionEyebrow")
        self.lbl_det_name = QLabel("Select a UEFI boot entry")
        self.lbl_det_name.setStyleSheet("font-size: 13px; font-weight: 700;")
        self.lbl_det_name.setWordWrap(True)
        self.lbl_det_path = QLabel("-")
        self.lbl_det_path.setObjectName("monoLabel")
        self.lbl_det_path.setWordWrap(True)
        dl.addWidget(dh)
        dl.addWidget(self.lbl_det_name)
        dl.addWidget(self.lbl_det_path)
        dl.addStretch(1)
        mid.addWidget(det, 2)
        lay.addLayout(mid)

        # Bottom UEFI Firmware option + Restart button
        foot = QHBoxLayout()
        self.chk_firmware = QCheckBox("Enter UEFI BIOS Firmware Setup on next reboot")
        self.btn_reboot = QPushButton("Reboot to Firmware")
        self.btn_reboot.setEnabled(available)
        self.btn_reboot.clicked.connect(self._reboot_firmware)
        foot.addWidget(self.chk_firmware, 1)
        foot.addWidget(self.btn_reboot)
        lay.addLayout(foot)

        if available:
            self.refresh()

    def _tbtn(
        self, icon: str, tip: str, slot: Callable[[], None], col: str = PALETTE["accent"]
    ) -> QToolButton:
        b = QToolButton()
        b.setIcon(make_icon(icon, col, 16))
        b.setIconSize(icon_size(16))
        b.setFixedSize(34, 32)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def _run_async(self, fn: Callable[[], Any], on_ok: Callable[[Any], None]) -> None:
        if self._worker and self._worker.isRunning():
            return
        self._worker = AsyncTaskWorker(fn, self)
        self._worker.succeeded.connect(on_ok)
        self._worker.failed.connect(self._on_error)
        self._worker.start()

    def refresh(self, banner_msg: str = "") -> None:
        if not self._available:
            return
        self._post_banner = banner_msg
        self._run_async(read_uefi_entries, self._on_loaded)

    def _on_loaded(self, state: EfiBootState) -> None:
        self._state = state
        self.tree.clear()
        by_id = {e.boot_num: e for e in state.entries}
        ordered = [by_id.pop(bid) for bid in state.order if bid in by_id] + list(by_id.values())
        for e in ordered:
            tags = ["Active" if e.active else "Disabled"]
            if e.is_current:
                tags.append("Current")
            if e.is_next:
                tags.append("Next")
            it = QTreeWidgetItem([f"Boot{e.boot_num}", e.label, ", ".join(tags)])
            it.setData(0, Qt.ItemDataRole.UserRole, e)
            self.tree.addTopLevelItem(it)
        order_txt = ", ".join(state.order) if state.order else "-"
        base = f"Cur: Boot{state.current or '-'} · Next: Boot{state.next_boot or '-'} · {order_txt}"
        msg = f"{self._post_banner} · {base}" if self._post_banner else base
        self._post_banner = ""
        self.lbl_info.setStyleSheet("")
        self.lbl_info.setText(msg)
        self._on_sel_changed()

    def _selected_entry(self) -> EfiBootEntry | None:
        cur = self.tree.currentItem()
        return cur.data(0, Qt.ItemDataRole.UserRole) if cur is not None else None

    def _on_sel_changed(self) -> None:
        e = self._selected_entry()
        has_sel = self._available and e is not None
        for b in self._item_btns:
            b.setEnabled(has_sel)
        if e is None:
            self.lbl_det_name.setText("Select a UEFI boot entry")
            self.lbl_det_path.setText("-")
        else:
            self.lbl_det_name.setText(f"Boot{e.boot_num} - {e.label}")
            self.lbl_det_path.setText(e.path_info or "(No firmware path reported)")

    def _shift(self, delta: int) -> None:
        e = self._selected_entry()
        if not e or not self._state or e.boot_num not in self._state.order:
            return
        order = list(self._state.order)
        idx = order.index(e.boot_num)
        nxt = idx + delta
        if 0 <= nxt < len(order):
            order[idx], order[nxt] = order[nxt], order[idx]
            self._run_async(lambda: set_uefi_boot_order(order), self._on_mutated)

    def _set_next(self) -> None:
        if e := self._selected_entry():
            self._run_async(lambda: set_uefi_next_boot(e.boot_num), self._on_mutated)

    def _toggle_active(self) -> None:
        if e := self._selected_entry():
            self._run_async(
                lambda: toggle_uefi_entry_active(e.boot_num, not e.active), self._on_mutated
            )

    def _delete_entry(self) -> None:
        e = self._selected_entry()
        if e and not e.is_current:
            self._run_async(lambda: delete_uefi_entry(e.boot_num), self._on_mutated)
        elif e and e.is_current:
            self._on_error("Cannot delete currently booted entry (BootCurrent).")

    def _backup_json(self) -> None:
        if not self._state:
            return
        fp, _ = QFileDialog.getSaveFileName(
            self, "Backup UEFI", str(Path.home() / "uefi-boot.json"), "*.json"
        )
        if fp:
            Path(fp).write_text(export_uefi_state_json(self._state), encoding="utf-8")
            self.lbl_info.setText(f"Backed up UEFI order to {fp}")

    def _restore_json(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self, "Restore UEFI", str(Path.home()), "*.json"
        )
        if fp:
            try:
                order = parse_uefi_backup_json(Path(fp).read_text(encoding="utf-8"))
                self._run_async(lambda: set_uefi_boot_order(order), self._on_mutated)
            except Exception as exc:
                self._on_error(str(exc))

    def _reboot_firmware(self) -> None:
        if not self.chk_firmware.isChecked():
            self._on_error("Check 'Enter UEFI BIOS Firmware Setup' before rebooting.")
            return
        try:
            self.lbl_info.setText(reboot_to_uefi_firmware())
        except Exception as exc:
            self._on_error(str(exc))

    def _on_mutated(self, msg: str) -> None:
        if self._worker is not None:
            self._worker.wait(1000)
        self.refresh(banner_msg=msg)

    def _on_error(self, err: str) -> None:
        self.lbl_info.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        self.lbl_info.setText(err)

    def shutdown_worker(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.wait(2500)
