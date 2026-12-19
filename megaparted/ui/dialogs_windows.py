"""Windows Servicing Tools dialog: UEFI Boot Manager, chntpw SAM Reset, and BitLocker Unlock."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo
from megaparted.core.ops_windows import (
    BitLockerSession,
    WindowsUserEntry,
    list_windows_sam_users,
    lock_bitlocker_session,
    reset_windows_user_password,
    unlock_bitlocker_partition,
)
from megaparted.core.tool_caps import ToolCapabilities
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.tab_uefi import UefiBootTab
from megaparted.ui.theme import PALETTE
from megaparted.workers.v04_worker import AsyncTaskWorker


class WindowsToolsDialog(ThemedDialog):
    """Unified 3-tab Windows Bench Servicing Toolbox (UEFI, SAM Password Reset, BitLocker)."""

    def __init__(
        self, all_disks: list[DiskInfo], caps: ToolCapabilities,
        parent: QWidget | None = None, initial_tab: int = 0,
    ) -> None:
        super().__init__("Windows Servicing Tools", width=740, parent=parent)
        self._disks, self._caps = all_disks, caps
        self._worker: AsyncTaskWorker | None = None
        self._bl_session: BitLockerSession | None = None
        self.add_header(
            "Windows Bench Servicing Tools",
            "Manage UEFI NVRAM entries, reset offline Windows SAM passwords (with automatic "
            "atomic hive backups), or unlock BitLocker partitions read-only/read-write.",
        )
        self.tabs = QTabWidget()
        self.tab_uefi = UefiBootTab(caps.efibootmgr)
        self.tabs.addTab(self.tab_uefi, "UEFI Boot Manager")
        self.tabs.addTab(self._build_sam_tab(), "Windows Password Reset")
        self.tabs.addTab(self._build_bitlocker_tab(), "BitLocker Unlock")
        self.tabs.setCurrentIndex(max(0, min(2, initial_tab)))
        self.body.addWidget(self.tabs)
        self.add_footer("Close", "")

    def _build_sam_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        lay.addWidget(QLabel("Select Non-OS Windows NTFS Partition"))
        top = QHBoxLayout()
        self.combo_sam = QComboBox()
        for d in self._disks:
            if d.is_system:
                continue
            for seg in d.layout:
                if not seg.is_unallocated and (seg.fstype or "").lower() == "ntfs":
                    lbl = f" ({seg.label})" if seg.label else ""
                    self.combo_sam.addItem(f"/dev/{seg.name}{lbl} - {seg.size_human}", seg.name)
        top.addWidget(self.combo_sam, 1)

        self.btn_scan_sam = QPushButton("Scan SAM Users")
        self.btn_scan_sam.setObjectName("primaryBtn")
        self.btn_scan_sam.setMinimumHeight(40)
        self.btn_scan_sam.setEnabled(self._caps.chntpw and self.combo_sam.count() > 0)
        self.btn_scan_sam.clicked.connect(self._scan_sam)
        top.addWidget(self.btn_scan_sam)
        lay.addLayout(top)

        self.tree_sam = QTreeWidget()
        self.tree_sam.setRootIsDecorated(False)
        self.tree_sam.setAlternatingRowColors(True)
        self.tree_sam.setMinimumHeight(160)
        self.tree_sam.setHeaderLabels(["RID (Hex)", "Username", "Role", "Lock Status"])
        hdr = self.tree_sam.header()
        assert hdr is not None
        for col in (0, 1, 2):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setStretchLastSection(True)
        self.tree_sam.currentItemChanged.connect(lambda *_: self._sync_sam_btn())
        lay.addWidget(self.tree_sam)

        opts = QHBoxLayout()
        self.chk_clear_pw = QCheckBox("Clear (blank) password")
        self.chk_clear_pw.setChecked(True)
        self.chk_unlock_acc = QCheckBox("Unlock && enable account")
        self.chk_unlock_acc.setChecked(True)
        opts.addWidget(self.chk_clear_pw)
        opts.addWidget(self.chk_unlock_acc)
        opts.addStretch(1)
        self.btn_reset_sam = QPushButton("Apply Account Reset")
        self.btn_reset_sam.setObjectName("dangerBtn")
        self.btn_reset_sam.setMinimumHeight(40)
        self.btn_reset_sam.setEnabled(False)
        self.btn_reset_sam.clicked.connect(self._reset_sam)
        opts.addWidget(self.btn_reset_sam)
        lay.addLayout(opts)

        self.lbl_sam = QLabel(
            "Atomic backup SAM.bak_YYYYMMDD_HHMMSS is created automatically before writing."
            if self._caps.chntpw
            else "chntpw is not installed (install package 'chntpw')."
        )
        self.lbl_sam.setObjectName("mutedLabel")
        self.lbl_sam.setWordWrap(True)
        lay.addWidget(self.lbl_sam)
        return w

    def _build_bitlocker_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        lay.addWidget(QLabel("Select BitLocker-Encrypted Partition"))
        self.combo_bl = QComboBox()
        for d in self._disks:
            for seg in d.layout:
                if not seg.is_unallocated and not seg.is_virtual:
                    fs = (seg.fstype or "RAW").upper()
                    self.combo_bl.addItem(f"/dev/{seg.name} - {fs} ({seg.size_human})", seg.name)
        lay.addWidget(self.combo_bl)

        self.combo_bl_mode = QComboBox()
        self.combo_bl_mode.addItem("48-Digit Recovery Key (XXXXXX-XXXXXX-...)", False)
        self.combo_bl_mode.addItem("BitLocker User Password", True)
        lay.addWidget(self.combo_bl_mode)

        self.edit_bl_secret = QLineEdit()
        self.edit_bl_secret.setPlaceholderText("123456-234567-345678-456789-567890-678901-789012-890123")
        lay.addWidget(self.edit_bl_secret)

        self.chk_bl_ro = QCheckBox("Mount decrypted volume Read-Only (safest for data salvage)")
        self.chk_bl_ro.setChecked(True)
        lay.addWidget(self.chk_bl_ro)

        row = QHBoxLayout()
        self.btn_bl_unlock = QPushButton("Unlock && Mount")
        self.btn_bl_unlock.setObjectName("primaryBtn")
        self.btn_bl_unlock.setMinimumHeight(40)
        self.btn_bl_unlock.setEnabled(self._caps.dislocker and self.combo_bl.count() > 0)
        self.btn_bl_unlock.clicked.connect(self._unlock_bl)
        self.btn_bl_lock = QPushButton("Lock && Unmount")
        self.btn_bl_lock.setMinimumHeight(40)
        self.btn_bl_lock.setEnabled(False)
        self.btn_bl_lock.clicked.connect(self._lock_bl)
        row.addWidget(self.btn_bl_unlock)
        row.addWidget(self.btn_bl_lock)
        row.addStretch(1)
        lay.addLayout(row)

        self.lbl_bl = QLabel(
            "Enter the 48-digit Recovery Key to mount decrypted files cleanly under /tmp."
            if self._caps.dislocker
            else "dislocker is not installed (install package 'dislocker')."
        )
        self.lbl_bl.setObjectName("mutedLabel")
        self.lbl_bl.setWordWrap(True)
        lay.addWidget(self.lbl_bl)
        lay.addStretch(1)
        return w

    def _run_task(
        self, fn: Callable[[], Any], on_ok: Callable[[Any], None], on_err: Callable[[str], None]
    ) -> None:
        if self._worker and self._worker.isRunning():
            return
        self._worker = AsyncTaskWorker(fn, self)
        self._worker.succeeded.connect(on_ok)
        self._worker.failed.connect(on_err)
        self._worker.start()

    def _sync_sam_btn(self) -> None:
        self.btn_reset_sam.setEnabled(self.tree_sam.currentItem() is not None)

    def _scan_sam(self) -> None:
        part = str(self.combo_sam.currentData() or "")
        if not part:
            return
        self.btn_scan_sam.setEnabled(False)
        self.btn_reset_sam.setEnabled(False)
        self.lbl_sam.setText(f"Scanning SAM hive on /dev/{part}...")
        self._run_task(lambda: list_windows_sam_users(part), self._on_sam_users, self._on_sam_err)

    def _on_sam_users(self, users: list[WindowsUserEntry]) -> None:
        self.tree_sam.clear()
        for u in users:
            item = QTreeWidgetItem(
                [
                    f"0x{u.rid}", u.username,
                    "ADMIN" if u.is_admin else "User",
                    "Locked" if u.is_locked else "Active",
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, u)
            self.tree_sam.addTopLevelItem(item)
        if self.tree_sam.topLevelItemCount() > 0:
            self.tree_sam.setCurrentItem(self.tree_sam.topLevelItem(0))
        self.btn_scan_sam.setEnabled(self._caps.chntpw and self.combo_sam.count() > 0)
        self._sync_sam_btn()
        self.lbl_sam.setStyleSheet(f"color: {PALETTE['success']}; font-weight: 600;")
        self.lbl_sam.setText(f"Loaded {len(users)} local Windows account(s). Select one to reset.")

    def _reset_sam(self) -> None:
        part = str(self.combo_sam.currentData() or "")
        cur = self.tree_sam.currentItem()
        u: WindowsUserEntry | None = cur.data(0, Qt.ItemDataRole.UserRole) if cur else None
        if not part or u is None:
            return
        if not self.chk_clear_pw.isChecked() and not self.chk_unlock_acc.isChecked():
            self._set_lbl(self.lbl_sam, "Select at least one reset option.", PALETTE["warning"])
            return
        self.btn_reset_sam.setEnabled(False)
        self.lbl_sam.setText(f"Backing up SAM and resetting '{u.username}'...")
        self._run_task(
            lambda: reset_windows_user_password(
                part, u.rid, self.chk_clear_pw.isChecked(), self.chk_unlock_acc.isChecked()
            ),
            self._on_sam_reset_ok,
            self._on_sam_err,
        )
    def _on_sam_reset_ok(self, msg: str) -> None:
        self._sync_sam_btn()
        self._set_lbl(self.lbl_sam, msg, PALETTE["success"])
    def _on_sam_err(self, err: str) -> None:
        self.btn_scan_sam.setEnabled(self._caps.chntpw and self.combo_sam.count() > 0)
        self._sync_sam_btn()
        self._set_lbl(self.lbl_sam, err, PALETTE["danger"])

    def _unlock_bl(self) -> None:
        part = str(self.combo_bl.currentData() or "")
        secret = self.edit_bl_secret.text().strip()
        if not part or not secret:
            self._set_lbl(self.lbl_bl, "Enter recovery key or password.", PALETTE["warning"])
            return
        use_pw, ro = bool(self.combo_bl_mode.currentData()), self.chk_bl_ro.isChecked()
        self.btn_bl_unlock.setEnabled(False)
        self.lbl_bl.setText(f"Unlocking /dev/{part} via dislocker...")
        self._run_task(
            lambda: unlock_bitlocker_partition(part, secret, use_pw, ro),
            self._on_bl_unlocked,
            self._on_bl_err,
        )
    def _on_bl_err(self, err: str) -> None:
        self.btn_bl_unlock.setEnabled(self._caps.dislocker and self.combo_bl.count() > 0)
        self._set_lbl(self.lbl_bl, err, PALETTE["danger"])
    def _on_bl_unlocked(self, session: BitLockerSession) -> None:
        self._bl_session = session
        self.btn_bl_unlock.setEnabled(False)
        self.btn_bl_lock.setEnabled(True)
        self._set_lbl(
            self.lbl_bl,
            f"Unlocked! Files mounted at: {session.mount_dir}",
            PALETTE["success"],
        )

    def _lock_bl(self) -> None:
        if self._bl_session is None:
            return
        sess = self._bl_session
        self._run_task(
            lambda: lock_bitlocker_session(sess),
            self._on_bl_locked,
            lambda err: self._set_lbl(self.lbl_bl, err, PALETTE["danger"]),
        )
    def _on_bl_locked(self, msg: str) -> None:
        self._bl_session = None
        self.btn_bl_unlock.setEnabled(True)
        self.btn_bl_lock.setEnabled(False)
        self._set_lbl(self.lbl_bl, msg, PALETTE["success"])
    def _set_lbl(self, lbl: QLabel, text: str, color: str) -> None:
        lbl.setStyleSheet(f"color: {color}; font-weight: 600;")
        lbl.setText(text)
    def _cleanup_before_close(self) -> bool:
        self.tab_uefi.shutdown_worker()
        if self._worker and self._worker.isRunning():
            self._worker.wait(2500)
        return True
