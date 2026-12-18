"""AOMEI Partition Recovery wizard backed by TestDisk scan and safe restore."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from megaparted.core.models import DiskInfo
from megaparted.core.ops_recovery import RecoveredPartition, restore_lost_partition
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.theme import PALETTE
from megaparted.workers.v04_worker import AsyncTaskWorker, RecoveryScanWorker


class PartitionRecoveryDialog(ThemedDialog):
    """Scan a disk for deleted/lost partitions via TestDisk and restore selected entries."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Partition Recovery - /dev/{disk.name}", width=640, parent=parent)
        self._disk = disk
        self._scan_worker: RecoveryScanWorker | None = None
        self._restore_worker: AsyncTaskWorker | None = None
        self.did_mutate = False

        self.add_header(
            f"Partition Recovery Wizard: /dev/{disk.name}",
            f"{disk.model or 'Storage'} ({disk.size_human}). Scans filesystem signatures "
            "read-only via TestDisk and restores partition entries without formatting data.",
        )

        self.lbl_status = QLabel("Click 'Quick Search' to scan for deleted partitions.")
        self.lbl_status.setObjectName("mutedLabel")
        self.lbl_status.setWordWrap(True)
        self.body.addWidget(self.lbl_status)

        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setMinimumHeight(210)
        self.tree.setHeaderLabels(
            ["File System", "Label", "Size", "Start Sector", "End Sector", "Status"]
        )
        hdr = self.tree.header()
        assert hdr is not None
        for c, w in ((0, 86), (1, 98), (2, 76), (3, 96), (4, 96)):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
            hdr.resizeSection(c, w)
        hdr.setStretchLastSection(True)
        self.tree.currentItemChanged.connect(self._on_row_changed)
        self.body.addWidget(self.tree)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.setMinimumHeight(44)
        self.btn_close.setMinimumWidth(90)
        self.btn_close.clicked.connect(self._on_close)
        row.addWidget(self.btn_close)

        self.btn_scan = QPushButton("Quick Search")
        self.btn_scan.setObjectName("primaryBtn")
        self.btn_scan.setMinimumHeight(44)
        self.btn_scan.setMinimumWidth(120)
        self.btn_scan.clicked.connect(self._start_scan)
        row.addWidget(self.btn_scan)

        self.btn_restore = QPushButton("Restore Selected")
        self.btn_restore.setObjectName("dangerBtn")
        self.btn_restore.setMinimumHeight(44)
        self.btn_restore.setMinimumWidth(140)
        self.btn_restore.setEnabled(False)
        self.btn_restore.clicked.connect(self._restore_selected)
        row.addWidget(self.btn_restore)
        self.body.addLayout(row)

    def _start_scan(self) -> None:
        self.btn_scan.setEnabled(False)
        self.btn_restore.setEnabled(False)
        self.btn_close.setText("Cancel Scan")
        self.tree.clear()
        self.lbl_status.setStyleSheet(f"color: {PALETTE['text_secondary']};")
        self.lbl_status.setText(f"Scanning /dev/{self._disk.name} with TestDisk...")
        self._scan_worker = RecoveryScanWorker(self._disk.name, self)
        self._scan_worker.scanFinished.connect(self._on_scan_done)
        self._scan_worker.scanFailed.connect(self._on_failed)
        self._scan_worker.start()

    def _on_scan_done(self, found: list[RecoveredPartition]) -> None:
        self.btn_scan.setEnabled(True)
        self.btn_close.setText("Close")
        self.tree.clear()
        lost_count = 0
        for cand in found:
            status = "Already Active" if cand.already_present else "Lost - Recoverable"
            if not cand.already_present:
                lost_count += 1
            item = QTreeWidgetItem(
                [
                    cand.fstype.upper(),
                    cand.label or "-",
                    cand.size_human,
                    str(cand.start_sector),
                    str(cand.end_sector),
                    status,
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, cand)
            self.tree.addTopLevelItem(item)
        self.lbl_status.setText(
            f"Scan complete: {len(found)} signature(s) found ({lost_count} recoverable lost)."
        )

    def _on_row_changed(self, cur: QTreeWidgetItem | None, _prev: QTreeWidgetItem | None) -> None:
        cand: RecoveredPartition | None = (
            cur.data(0, Qt.ItemDataRole.UserRole) if cur is not None else None
        )
        can_restore = (
            cand is not None and not cand.already_present and not self._disk.is_system
        )
        self.btn_restore.setEnabled(can_restore)

    def _restore_selected(self) -> None:
        cur = self.tree.currentItem()
        if cur is None:
            return
        cand: RecoveredPartition | None = cur.data(0, Qt.ItemDataRole.UserRole)
        if cand is None or cand.already_present:
            return
        self.btn_restore.setEnabled(False)
        self.btn_scan.setEnabled(False)
        self.lbl_status.setText("Restoring partition entry...")
        self._restore_worker = AsyncTaskWorker(
            lambda: restore_lost_partition(self._disk.name, cand), self
        )
        self._restore_worker.succeeded.connect(self._on_restored)
        self._restore_worker.failed.connect(self._on_failed)
        self._restore_worker.start()

    def _on_restored(self, msg: str) -> None:
        self.did_mutate = True
        self.lbl_status.setStyleSheet(f"color: {PALETTE['success']}; font-weight: 700;")
        self.lbl_status.setText(msg)
        self.btn_scan.setEnabled(True)

    def _on_failed(self, err: str) -> None:
        self.lbl_status.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        self.lbl_status.setText(err)
        self.btn_scan.setEnabled(True)
        self.btn_close.setText("Close")

    def _on_close(self) -> None:
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.cancel()
            self.lbl_status.setText("Cancelling scan...")
            return
        self.accept()

    def closeEvent(self, event) -> None:
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.cancel()
            self._scan_worker.wait(3000)
        if self._restore_worker and self._restore_worker.isRunning():
            self._restore_worker.wait(3000)
        super().closeEvent(event)
