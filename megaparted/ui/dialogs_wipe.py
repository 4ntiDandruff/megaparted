"""AOMEI Wipe suite dialogs: 4-Method Wipe, Shred Files & SSD Secure Erase."""

from __future__ import annotations

import threading

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo
from megaparted.core.ops_wipe import (
    WIPE_METHODS,
    probe_ssd_erase_cap,
    shred_paths,
    ssd_secure_erase,
    wipe_block_device,
)
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.icons import render_svg_pixmap
from megaparted.ui.palette import PALETTE


def _pip_row(icon_name: str, count: int, active_col: str) -> QWidget:
    w = QWidget()
    hl = QHBoxLayout(w)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.setSpacing(2)
    for i in range(4):
        lb = QLabel()
        lb.setPixmap(render_svg_pixmap(icon_name, active_col if i < count else "#CBD5E1", 13))
        hl.addWidget(lb)
    return w


class _WipeWorker(QThread):
    prog = pyqtSignal(int, str)
    done = pyqtSignal(bool, str)

    def __init__(
        self, dev: str, method: str, passes: int, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._dev, self._method, self._passes = dev, method, passes
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            msg = wipe_block_device(
                self._dev, self._method, self._passes, self._cancel,
                self.prog.emit,
            )
            self.done.emit(True, msg)
        except Exception as exc:
            self.done.emit(False, str(exc))


class WipeMethodDialog(ThemedDialog):
    """AOMEI 4-method Wipe dialog with Safety shields, Speed bolts & DoD 1-7 pass selector."""

    def __init__(self, target_label: str, dev_name: str, parent: QWidget | None = None) -> None:
        super().__init__(f"Wipe {target_label}", width=560, parent=parent)
        self._dev = dev_name
        self._worker: _WipeWorker | None = None
        self.did_mutate = False
        self.method_radios: dict[str, QRadioButton] = {}

        self.add_header(
            f"Wipe {target_label}",
            "Choose a wiping method. All data on this target will be permanently destroyed.",
            icon_key="wipe",
        )

        for idx, spec in enumerate(WIPE_METHODS.values()):
            card = QFrame()
            card.setObjectName("targetCard")
            hl = QHBoxLayout(card)
            hl.setContentsMargins(10, 8, 10, 8)
            rad = QRadioButton(spec.title)
            rad.setStyleSheet("font-weight: 700;")
            if idx == 0:
                rad.setChecked(True)
            self.method_radios[spec.key] = rad

            vl = QVBoxLayout()
            vl.setSpacing(2)
            vl.addWidget(rad)
            sub = QLabel(spec.subtitle)
            sub.setObjectName("mutedLabel")
            vl.addWidget(sub)
            hl.addLayout(vl, 1)

            if spec.key == "dod":
                self.spin_dod = QSpinBox()
                self.spin_dod.setRange(1, 7)
                self.spin_dod.setValue(3)
                self.spin_dod.setSuffix(" pass")
                hl.addWidget(self.spin_dod)

            meta = QVBoxLayout()
            meta.setSpacing(2)
            r1 = QHBoxLayout()
            r1.addWidget(QLabel("Safety:"))
            r1.addWidget(_pip_row("shield", spec.safety, PALETTE["success"]))
            r2 = QHBoxLayout()
            r2.addWidget(QLabel("Speed: "))
            r2.addWidget(_pip_row("bolt", spec.speed, PALETTE["accent"]))
            meta.addLayout(r1)
            meta.addLayout(r2)
            hl.addLayout(meta)
            self.body.addWidget(card)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.body.addWidget(self.pbar)
        self.lbl_status = QLabel("Select method and click Wipe Now.")
        self.lbl_status.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_status)

        self.btn_go = self.add_footer("Wipe Now", "Close", danger=True)
        self.btn_go.clicked.disconnect()
        self.btn_go.clicked.connect(self._start)

    def selected_method(self) -> tuple[str, int]:
        for k, r in self.method_radios.items():
            if r.isChecked():
                passes = self.spin_dod.value() if k == "dod" else WIPE_METHODS[k].default_passes
                return k, passes
        return "zero", 1

    def _start(self) -> None:
        m, passes = self.selected_method()
        self.btn_go.setEnabled(False)
        self._worker = _WipeWorker(self._dev, m, passes, self)
        self._worker.prog.connect(lambda p, s: (self.pbar.setValue(p), self.lbl_status.setText(s)))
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


class ShredFilesDialog(ThemedDialog):
    """AOMEI Shred Files dialog destroying selected files/folders irreversibly."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Shred Files", width=560, parent=parent)
        self.add_header(
            "Shred Files & Folders",
            "Permanently overwrite and unlink files. Critical OS system roots are protected.",
            icon_key="shred",
        )
        bar = QHBoxLayout()
        b_f = QPushButton("Add Files")
        b_f.clicked.connect(self._add_files)
        b_d = QPushButton("Add Folder")
        b_d.clicked.connect(self._add_folder)
        b_c = QPushButton("Clear")
        self.spin_pass = QSpinBox()
        self.spin_pass.setRange(1, 7)
        self.spin_pass.setValue(3)
        self.spin_pass.setSuffix(" pass")
        for w in (b_f, b_d, b_c):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.spin_pass)
        self.body.addLayout(bar)

        self.list_paths = QListWidget()
        self.list_paths.setMinimumHeight(140)
        b_c.clicked.connect(self.list_paths.clear)
        self.body.addWidget(self.list_paths)
        self.lbl_status = QLabel("Add files or folders to shred permanently.")
        self.lbl_status.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_status)

        b_shred = self.add_footer("Shred Now", "Close", danger=True)
        b_shred.clicked.disconnect()
        b_shred.clicked.connect(self._run_shred)

    def _add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files to Shred")
        for f in files:
            self.list_paths.addItem(f)

    def _add_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Folder to Shred")
        if d:
            self.list_paths.addItem(d)

    def _run_shred(self) -> None:
        paths = [self.list_paths.item(i).text() for i in range(self.list_paths.count())]
        if not paths:
            return
        try:
            n = shred_paths(paths, passes=self.spin_pass.value())
            self.list_paths.clear()
            self.lbl_status.setText(f"Permanently shredded {n} file(s).")
        except Exception as exc:
            self.lbl_status.setText(str(exc))


class SsdSecureEraseDialog(ThemedDialog):
    """AOMEI SSD Secure Erase wizard (ATA hdparm / NVMe format, OS & USB blocked)."""

    def __init__(self, disks: list[DiskInfo], parent: QWidget | None = None) -> None:
        super().__init__("SSD Secure Erase", width=520, parent=parent)
        self._disks = [d for d in disks if not d.is_system]
        self.did_mutate = False
        self.add_header(
            "SSD Secure Erase",
            "Factory-reset non-OS NVMe or SATA SSDs to restore peak flash performance.",
            icon_key="ssd",
        )
        self.combo = QComboBox()
        for d in self._disks:
            self.combo.addItem(f"/dev/{d.name} - {d.model or 'SSD'} ({d.size_human})", d.name)
        self.combo.currentIndexChanged.connect(self._probe)
        self.body.addWidget(QLabel("Target Non-OS SSD:"))
        self.body.addWidget(self.combo)

        self.lbl_cap = QLabel("")
        self.lbl_cap.setWordWrap(True)
        self.lbl_cap.setStyleSheet(
            f"background-color: {PALETTE['bg_subtle']}; border-radius: 8px; padding: 10px;"
        )
        self.body.addWidget(self.lbl_cap)

        self.btn_erase = self.add_footer("Secure Erase", "Close", danger=True)
        self.btn_erase.clicked.disconnect()
        self.btn_erase.clicked.connect(self._do_erase)
        self._probe()

    def _current_disk(self) -> DiskInfo | None:
        name = str(self.combo.currentData() or "")
        return next((d for d in self._disks if d.name == name), None)

    def _probe(self) -> None:
        d = self._current_disk()
        if d is None:
            self.lbl_cap.setText("No eligible non-OS SSD detected.")
            self.btn_erase.setEnabled(False)
            return
        info = probe_ssd_erase_cap(d)
        self.lbl_cap.setText(f"Tool: {info['tool']} · Status: {info['reason']}")
        self.btn_erase.setEnabled(bool(info["supported"]))

    def _do_erase(self) -> None:
        d = self._current_disk()
        if d is None:
            return
        try:
            msg = ssd_secure_erase(d)
            self.did_mutate = True
            self.lbl_cap.setText(msg)
        except Exception as exc:
            self.lbl_cap.setText(str(exc))
