"""AOMEI Boot Repair & PhotoRec Data Recovery dialogs."""

from __future__ import annotations

import contextlib
import subprocess
import tempfile
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from megaparted.core.models import DiskInfo
from megaparted.core.ops_boot_repair import (
    build_photorec_argv,
    repair_boot_entry,
    scan_os_boot_entries,
)
from megaparted.core.tool_caps import find_tool
from megaparted.ui.dialogs_base import ThemedDialog


class BootRepairDialog(ThemedDialog):
    """AOMEI Boot Repair diagnosing EFI/GRUB2/Windows partitions with safe GRUB2 EFI repair."""

    def __init__(self, disks: list[DiskInfo], parent: QWidget | None = None) -> None:
        super().__init__("Boot Repair", width=620, parent=parent)
        self._findings = scan_os_boot_entries(disks)
        self.add_header(
            "Boot Repair (UEFI / GRUB2 / Windows)",
            "Diagnose EFI System, GRUB2 Linux, and Windows boot partitions.",
            icon_key="boot_repair",
        )
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Partition", "OS / Type", "Details"])
        if h := self.tree.header():
            h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tree.setMinimumHeight(130)
        for f in self._findings:
            self.tree.addTopLevelItem(QTreeWidgetItem([f"/dev/{f.part}", f.os_type, f.details]))
        if self.tree.topLevelItemCount() > 0:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.body.addWidget(self.tree)

        bar = QHBoxLayout()
        b_diag = QPushButton("Diagnose Boot")
        b_diag.setObjectName("primaryBtn")
        b_diag.clicked.connect(lambda: self._run("check"))
        b_fix = QPushButton("Repair GRUB2 EFI")
        b_fix.clicked.connect(lambda: self._run("grub_efi"))
        bar.addWidget(b_diag)
        bar.addWidget(b_fix)
        bar.addStretch(1)
        self.body.addLayout(bar)

        self.out = QTextEdit()
        self.out.setReadOnly(True)
        self.out.setMinimumHeight(140)
        self.out.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 12px;")
        self.body.addWidget(self.out)
        self.add_footer("Close", "")

    def _run(self, mode: str) -> None:
        idx = self.tree.indexOfTopLevelItem(self.tree.currentItem())
        if idx < 0 or idx >= len(self._findings):
            self.out.setPlainText("No boot partition selected.")
            return
        try:
            self.out.setPlainText(repair_boot_entry(self._findings[idx], mode))
        except Exception as exc:
            self.out.setPlainText(str(exc))


class _PhotoRecWorker(QThread):
    """Non-blocking cancellable QThread worker running PhotoRec file carving."""

    finishedMsg = pyqtSignal(str)

    def __init__(self, argv: list[str], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._argv = argv
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        proc: subprocess.Popen[str] | None = None
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as out_f:
            try:
                proc = subprocess.Popen(
                    self._argv, stdout=out_f, stderr=subprocess.STDOUT, text=True
                )
                while proc.poll() is None:
                    if self._cancel.is_set():
                        with contextlib.suppress(OSError):
                            proc.terminate()
                        try:
                            proc.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            with contextlib.suppress(OSError):
                                proc.kill()
                        self.finishedMsg.emit("PhotoRec carving cancelled by operator.")
                        return
                    with contextlib.suppress(subprocess.TimeoutExpired):
                        proc.wait(timeout=0.2)
                out_f.seek(0)
                txt = out_f.read(16384).strip() or f"PhotoRec finished (exit {proc.returncode})."
                self.finishedMsg.emit(txt)
            except OSError as exc:
                self.finishedMsg.emit(f"Failed to run PhotoRec: {exc}")
            finally:
                if proc is not None and proc.poll() is None:
                    with contextlib.suppress(OSError):
                        proc.kill()


class DataRecoveryDialog(ThemedDialog):
    """AOMEI Recover Data dialog powered by PhotoRec non-destructive file carving."""

    def __init__(self, disks: list[DiskInfo], parent: QWidget | None = None) -> None:
        super().__init__("Recover Data (PhotoRec)", width=600, parent=parent)
        self._worker: _PhotoRecWorker | None = None
        self.add_header(
            "Recover Data",
            "Carve deleted files read-only via PhotoRec into a folder on another drive.",
            icon_key="large_files",
        )
        self.combo_dev = QComboBox()
        for d in disks:
            self.combo_dev.addItem(f"Disk /dev/{d.name} ({d.size_human})", d.name)
            for s in d.layout:
                if not s.is_unallocated:
                    self.combo_dev.addItem(f"  Part /dev/{s.name} ({s.size_human})", s.name)
        self.body.addWidget(QLabel("Source Disk / Partition to Scan:"))
        self.body.addWidget(self.combo_dev)

        self.edit_out = QLineEdit(str(Path("/tmp/megaparted-recovered")))
        row = QHBoxLayout()
        row.addWidget(self.edit_out, 1)
        b_br = QPushButton("Browse")
        b_br.clicked.connect(self._browse)
        row.addWidget(b_br)
        self.body.addWidget(QLabel("Output Recovery Directory (use a different drive):"))
        self.body.addLayout(row)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(130)
        self.log.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 12px;")
        self.body.addWidget(self.log)

        self.btn_go = self.add_footer("Start Carving", "Close")
        self.btn_go.clicked.disconnect()
        self.btn_go.clicked.connect(self._run_photorec)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Output Folder", self.edit_out.text())
        if d:
            self.edit_out.setText(d)

    def _run_photorec(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.log.append("Stopping PhotoRec...")
            return
        if not find_tool("photorec"):
            self.log.append("Install package 'testdisk' (photorec) to carve deleted files.")
            return
        dev = str(self.combo_dev.currentData() or "")
        raw_out = self.edit_out.text().strip()
        if not dev or not raw_out:
            self.log.append("Select a valid source device and output directory.")
            return
        try:
            out_p = Path(raw_out).resolve()
            out_p.mkdir(parents=True, exist_ok=True)
            argv = build_photorec_argv(dev, out_p)
        except Exception as exc:
            self.log.append(str(exc))
            return
        self.log.append(f"$ {' '.join(argv)}")
        self.btn_go.setText("Stop Carving")
        self._worker = _PhotoRecWorker(argv, self)
        self._worker.finishedMsg.connect(self._on_finished)
        self._worker.start()

    def _on_finished(self, text: str) -> None:
        self.log.append(text)
        self.btn_go.setText("Start Carving")

    def _cleanup_before_close(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        return True
