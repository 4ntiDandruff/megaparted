"""AOMEI Tools dialogs: Make Bootable Media, Extend Wizard, Users & Groups & HW/Win11 Readiness."""

from __future__ import annotations

import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtGui import QBrush, QColor
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.ops_users import (
    check_hw_win11_readiness,
    list_local_users_groups,
    write_iso_to_usb,
)
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE


class _IsoWorker(QThread):
    prog = pyqtSignal(int, str)
    done = pyqtSignal(bool, str)

    def __init__(self, iso: str, disk: DiskInfo, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._iso, self._disk = iso, disk
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            def cb(p: int, m: str) -> None:
                self.prog.emit(p, m)

            msg = write_iso_to_usb(self._iso, self._disk, self._cancel, cb)
            self.done.emit(True, msg)
        except Exception as exc:
            self.done.emit(False, str(exc))


class BootableMediaDialog(ThemedDialog):
    """AOMEI Make Bootable Media dialog writing an ISO image directly to a non-OS USB drive."""

    def __init__(self, disks: list[DiskInfo], parent: QWidget | None = None) -> None:
        super().__init__("Make Bootable Media", width=560, parent=parent)
        self._usb_disks = [d for d in disks if not d.is_system]
        self._worker: _IsoWorker | None = None
        self.did_mutate = False
        self.add_header(
            "Make Bootable USB Media",
            "Write a Linux or Windows recovery ISO directly to a removable non-OS USB drive.",
            icon_key="usb",
        )
        self.edit_iso = QLineEdit()
        self.edit_iso.setPlaceholderText("Select bootable .iso image...")
        row = QHBoxLayout()
        row.addWidget(self.edit_iso, 1)
        b_br = QPushButton("Browse...")
        b_br.clicked.connect(self._pick_iso)
        row.addWidget(b_br)
        self.body.addWidget(QLabel("Source ISO File:"))
        self.body.addLayout(row)

        self.combo_usb = QComboBox()
        for d in self._usb_disks:
            tag = "USB" if d.is_usb else "Disk"
            lbl = f"[{tag}] /dev/{d.name} - {d.model or 'Drive'} ({d.size_human})"
            self.combo_usb.addItem(lbl, d.name)
        self.body.addWidget(QLabel("Target Non-OS USB Drive:"))
        self.body.addWidget(self.combo_usb)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.body.addWidget(self.pbar)
        self.lbl_status = QLabel("All data on the selected USB drive will be overwritten.")
        self.lbl_status.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_status)

        self.btn_go = self.add_footer("Write ISO", "Close", danger=True)
        self.btn_go.clicked.disconnect()
        self.btn_go.clicked.connect(self._start)

    def _pick_iso(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Select ISO Image", str(Path.home()), "*.iso")
        if fp:
            self.edit_iso.setText(fp)

    def _start(self) -> None:
        dname = str(self.combo_usb.currentData() or "")
        disk = next((d for d in self._usb_disks if d.name == dname), None)
        if disk is None:
            self.lbl_status.setText("No eligible non-OS USB drive selected.")
            return
        self.btn_go.setEnabled(False)
        self._worker = _IsoWorker(self.edit_iso.text().strip(), disk, self)
        self._worker.prog.connect(lambda p, m: (self.pbar.setValue(p), self.lbl_status.setText(m)))
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_done(self, ok: bool, msg: str) -> None:
        if ok:
            self.did_mutate = True
        self.btn_go.setEnabled(True)
        self.lbl_status.setText(msg)

    def _cleanup_before_close(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        return True


class ExtendWizardDialog(ThemedDialog):
    """AOMEI Extend Partition Wizard selecting a non-OS partition to expand via 1-Click Adjust."""

    def __init__(self, disks: list[DiskInfo], parent: QWidget | None = None) -> None:
        super().__init__("Extend Partition Wizard", width=540, parent=parent)
        self._pairs: list[tuple[DiskInfo, PartitionInfo]] = []
        self.add_header(
            "Extend Partition Wizard",
            "Choose a partition to expand by borrowing free space from neighbors or gaps.",
            icon_key="expand",
        )
        self.combo = QComboBox()
        for d in disks:
            if d.is_system:
                continue
            for seg in d.layout:
                if not seg.is_unallocated:
                    idx = len(self._pairs)
                    self._pairs.append((d, seg))
                    self.combo.addItem(
                        f"/dev/{seg.name} ({seg.size_human}) [{d.name}]",
                        idx,
                    )
        self.body.addWidget(QLabel("Target Partition to Extend:"))
        self.body.addWidget(self.combo)
        self.add_footer("Next -> Adjust Space", "Cancel")

    def selected_target(self) -> tuple[DiskInfo | None, PartitionInfo | None]:
        idx = self.combo.currentData()
        if isinstance(idx, int) and 0 <= idx < len(self._pairs):
            return self._pairs[idx]
        return None, None


class UsersGroupsDialog(ThemedDialog):
    """AOMEI Local Users & Groups viewer showing Linux human/admin accounts & memberships."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Users and Groups", width=640, parent=parent)
        self.add_header(
            "Local Users & Groups",
            "Inspect local Linux user accounts, UIDs, home directories & group memberships.",
            icon_key="users",
        )
        tree = QTreeWidget()
        tree.setColumnCount(5)
        tree.setHeaderLabels(["User", "UID", "Home", "Shell", "Groups"])
        if h := tree.header():
            h.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        tree.setMinimumHeight(200)
        for u in list_local_users_groups():
            tree.addTopLevelItem(
                QTreeWidgetItem([
                    str(u["user"]), str(u["uid"]), str(u["home"]), str(u["shell"]), str(u["groups"])
                ])
            )
        self.body.addWidget(tree)
        self.add_footer("Close", "")


class ReadinessDialog(ThemedDialog):
    """AOMEI Hardware & Windows 11 Update Readiness Checker (CPU, RAM, Disk, UEFI, SB, TPM 2.0)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Hardware & Windows 11 Readiness Checker", width=620, parent=parent)
        checks = check_hw_win11_readiness()
        passed = sum(1 for c in checks if c["ok"])
        self.add_header(
            "Hardware & Windows 11 Readiness Checker",
            f"Summary: {passed} / {len(checks)} hardware requirements met on this host.",
            icon_key="checklist",
        )
        tree = QTreeWidget()
        tree.setColumnCount(3)
        tree.setHeaderLabels(["Requirement", "Status", "Detected Hardware"])
        if h := tree.header():
            h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tree.setMinimumHeight(210)
        for c in checks:
            it = QTreeWidgetItem([str(c["item"]), str(c["status"]), str(c["detail"])])
            col = PALETTE["success"] if c["ok"] else (
                PALETTE["warning"] if c["status"] == "Caution" else PALETTE["danger"]
            )
            it.setForeground(1, QBrush(QColor(col)))
            tree.addTopLevelItem(it)
        self.body.addWidget(tree)
        self.add_footer("Close", "")
