"""AOMEI v11.0 Backup & Restore, Clone Settings & Migrate OS dialogs."""

from __future__ import annotations

import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.errors import DiskEngineError
from megaparted.core.models import DiskInfo, format_int_id
from megaparted.core.ops_backup import (
    backup_device_image,
    compute_clone_layout,
    restore_device_image,
)
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE


class _BackupWorker(QThread):
    prog = pyqtSignal(int, str)
    done = pyqtSignal(bool, str)

    def __init__(
        self, mode: str, dev: str, fstype: str | None, img: str,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._mode, self._dev, self._fs, self._img = mode, dev, fstype, img
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            def cb(p: int, m: str) -> None:
                self.prog.emit(p, m)
            if self._mode == "restore":
                msg = restore_device_image(self._img, self._dev, self._cancel, cb)
            else:
                msg = backup_device_image(self._dev, self._fs, self._img, self._cancel, cb)
            self.done.emit(True, msg)
        except Exception as exc:
            self.done.emit(False, str(exc))


class BackupRestoreDialog(ThemedDialog):
    """AOMEI v11.0 Disk/Partition Backup & Restore wizard backed by partclone/dd + zstd."""

    def __init__(
        self, disks: list[DiskInfo], initial_mode: str = "backup_part",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Backup & Restore (zstd)", width=620, parent=parent)
        self._worker: _BackupWorker | None = None
        self.did_mutate = False
        self.add_header(
            "Disk & Partition Backup / Restore",
            "Create compressed .img.zst backups or restore images to non-OS targets.",
            icon_key="backup",
        )

        self.tabs = QTabWidget()
        # Tab 0: Backup
        b_tab = QWidget()
        bl = QVBoxLayout(b_tab)
        self.combo_src = QComboBox()
        for d in disks:
            self.combo_src.addItem(f"Disk /dev/{d.name} ({d.size_human})", (d.name, None))
            for s in d.layout:
                if not s.is_unallocated:
                    self.combo_src.addItem(
                        f"  Part /dev/{s.name} ({(s.fstype or 'RAW').upper()} · {s.size_human})",
                        (s.name, s.fstype),
                    )
        bl.addWidget(QLabel("Source Disk or Partition (Read-Only):"))
        bl.addWidget(self.combo_src)
        self.edit_out = QLineEdit(str(Path.home() / "megaparted-backup.img.zst"))
        row_o = QHBoxLayout()
        row_o.addWidget(self.edit_out, 1)
        bo = QPushButton("Save As...")
        bo.clicked.connect(self._pick_save)
        row_o.addWidget(bo)
        bl.addWidget(QLabel("Output Compressed Image (.img.zst):"))
        bl.addLayout(row_o)
        self.tabs.addTab(b_tab, "Backup")

        # Tab 1: Restore
        r_tab = QWidget()
        rl = QVBoxLayout(r_tab)
        self.edit_in = QLineEdit()
        self.edit_in.setPlaceholderText("Select .img.zst backup file...")
        row_i = QHBoxLayout()
        row_i.addWidget(self.edit_in, 1)
        bi = QPushButton("Browse...")
        bi.clicked.connect(self._pick_open)
        row_i.addWidget(bi)
        rl.addWidget(QLabel("Source Backup Image (.img.zst):"))
        rl.addLayout(row_i)
        self.combo_tgt = QComboBox()
        for d in disks:
            if d.is_system:
                continue
            self.combo_tgt.addItem(f"Disk /dev/{d.name} ({d.size_human})", d.name)
            for s in d.layout:
                if not s.is_unallocated:
                    self.combo_tgt.addItem(f"  Part /dev/{s.name} ({s.size_human})", s.name)
        rl.addWidget(QLabel("Target Non-OS Disk or Partition:"))
        rl.addWidget(self.combo_tgt)
        self.tabs.addTab(r_tab, "Restore")
        if initial_mode == "restore_image":
            self.tabs.setCurrentIndex(1)
        self.body.addWidget(self.tabs)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.body.addWidget(self.pbar)
        self.lbl_status = QLabel("Ready.")
        self.lbl_status.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_status)

        self.btn_go = self.add_footer("Start", "Close")
        self.btn_go.clicked.disconnect()
        self.btn_go.clicked.connect(self._start)

    def _pick_save(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(
            self, "Save Backup Image", self.edit_out.text(), "*.zst"
        )
        if fp:
            self.edit_out.setText(fp)

    def _pick_open(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Open Backup Image", str(Path.home()), "*.zst")
        if fp:
            self.edit_in.setText(fp)

    def _start(self) -> None:
        self.btn_go.setEnabled(False)
        if self.tabs.currentIndex() == 0:
            dev, fs = self.combo_src.currentData()
            self._worker = _BackupWorker(
                "backup", str(dev), fs, self.edit_out.text().strip(), self
            )
        else:
            dev = str(self.combo_tgt.currentData() or "")
            if not dev:
                self.lbl_status.setText("No non-OS restore target available.")
                self.btn_go.setEnabled(True)
                return
            self._worker = _BackupWorker(
                "restore", dev, None, self.edit_in.text().strip(), self
            )
        self._worker.prog.connect(lambda p, m: (self.pbar.setValue(p), self.lbl_status.setText(m)))
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_done(self, ok: bool, msg: str) -> None:
        if ok and self.tabs.currentIndex() == 1:
            self.did_mutate = True
        self.btn_go.setEnabled(True)
        self.lbl_status.setText(msg)

    def _cleanup_before_close(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        return True


class CloneSettingsDialog(ThemedDialog):
    """AOMEI Clone Disk Settings (Without resizing / Fit / Edit + 4K align + Sector-by-sector)."""

    def __init__(
        self, source: DiskInfo, target: DiskInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__("Clone Settings", width=580, parent=parent)
        self._src, self._tgt = source, target
        self.add_header(
            f"Clone Layout Settings: /dev/{source.name} -> /dev/{target.name}",
            f"Source: {source.size_human} -> Target: {target.size_human}",
            icon_key="clone",
        )
        self.rad_same = QRadioButton("Clone without resizing partitions")
        self.rad_fit = QRadioButton("Fit partitions to entire disk (recommended)")
        self.rad_edit = QRadioButton("Edit partitions on this disk")
        self.rad_fit.setChecked(True)
        for r in (self.rad_same, self.rad_fit, self.rad_edit):
            r.toggled.connect(self._refresh)
            self.body.addWidget(r)

        opts = QHBoxLayout()
        self.chk_4k = QCheckBox("Optimize SSD 4K Alignment")
        self.chk_4k.setChecked(True)
        self.chk_s2s = QCheckBox("Sector-by-sector clone")
        opts.addWidget(self.chk_4k)
        opts.addWidget(self.chk_s2s)
        self.body.addLayout(opts)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Partition", "FS", "Source MB", "Target MB"])
        if h := self.tree.header():
            h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setMinimumHeight(140)
        self.body.addWidget(self.tree)
        self.lbl_err = QLabel("")
        self.lbl_err.setWordWrap(True)
        self.lbl_err.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        self.lbl_err.hide()
        self.body.addWidget(self.lbl_err)
        self._btn_apply = self.add_footer("Apply Settings", "Cancel")
        self._refresh()

    def selected_mode(self) -> str:
        if self.rad_same.isChecked():
            return "without_resizing"
        if self.rad_edit.isChecked():
            return "edit_custom"
        return "fit_entire_disk"

    def _refresh(self) -> None:
        self.tree.clear()
        self.lbl_err.hide()
        self._btn_apply.setEnabled(True)
        try:
            rows = compute_clone_layout(self._src, self._tgt.size, self.selected_mode())
        except DiskEngineError as exc:
            self.lbl_err.setText(exc.message)
            self.lbl_err.show()
            self._btn_apply.setEnabled(False)
            return
        for r in rows:
            self.tree.addTopLevelItem(
                QTreeWidgetItem([
                    str(r["name"]), str(r["fstype"]).upper(),
                    format_int_id(int(r["old_size_mb"])),
                    format_int_id(int(r["new_size_mb"])),
                ])
            )


class MigrateOsDialog(ThemedDialog):
    """AOMEI Migrate OS to SSD/HDD wizard selecting OS source & non-OS destination."""

    def __init__(self, disks: list[DiskInfo], parent: QWidget | None = None) -> None:
        super().__init__("Migrate OS to SSD / HDD", width=560, parent=parent)
        self._os = next((d for d in disks if d.is_system), disks[0] if disks else None)
        self._targets = [d for d in disks if not d.is_system]
        src_s = f"/dev/{self._os.name} ({self._os.size_human})" if self._os else "None"
        self.add_header(
            "Migrate OS to SSD / HDD",
            f"Detected OS Disk: {src_s} · Select an unmounted non-OS destination drive.",
            icon_key="windows",
        )
        self.combo_tgt = QComboBox()
        for d in self._targets:
            self.combo_tgt.addItem(f"/dev/{d.name} - {d.model or 'Drive'} ({d.size_human})", d.name)
        self.body.addWidget(QLabel("Target Non-OS SSD / HDD:"))
        self.body.addWidget(self.combo_tgt)
        self.chk_4k = QCheckBox("Align partitions for SSD (4K / 2048 sectors)")
        self.chk_4k.setChecked(True)
        self.body.addWidget(self.chk_4k)
        self.add_footer("Continue to Clone", "Cancel")

    def selected_disks(self) -> tuple[DiskInfo | None, DiskInfo | None]:
        tname = str(self.combo_tgt.currentData() or "")
        tgt = next((d for d in self._targets if d.name == tname), None)
        return self._os, tgt
