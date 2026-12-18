"""Immediate diagnostic dialogs: S.M.A.R.T. Disk Health, Check Partition, and Surface Test."""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QPainter, QPaintEvent
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from megaparted.core.models import (
    DiskInfo,
    FsCheckResult,
    PartitionInfo,
    SmartHealthInfo,
    SurfaceTestProgress,
)
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.theme import PALETTE
from megaparted.workers.diag_worker import FsCheckWorker, SmartWorker, SurfaceTestWorker


class SmartHealthDialog(ThemedDialog):
    """Read-only S.M.A.R.T. health telemetry viewer (allowed on active OS disks)."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Disk Health (S.M.A.R.T.) - /dev/{disk.name}", width=580, parent=parent)
        self.add_header(f"/dev/{disk.name}", disk.model or "Physical Storage Device")

        self.lbl_banner = QLabel("Reading S.M.A.R.T. telemetry...")
        self.lbl_banner.setStyleSheet(
            f"background-color: {PALETTE['bg_subtle']}; border-radius: 8px; "
            "padding: 10px; font-weight: 700;"
        )
        self.body.addWidget(self.lbl_banner)

        self.lbl_metrics = QLabel("")
        self.lbl_metrics.setObjectName("mutedLabel")
        self.lbl_metrics.setWordWrap(True)
        self.body.addWidget(self.lbl_metrics)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Attribute", "Value", "Status"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setMinimumHeight(220)
        hdr = self.tree.header()
        assert hdr is not None
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.body.addWidget(self.tree)

        self.add_footer("Close", "")
        self._worker = SmartWorker(disk.name, self)
        self._worker.smartReady.connect(self._on_ready)
        self._worker.smartFailed.connect(self._on_failed)
        self._worker.start()

    def _on_ready(self, info: SmartHealthInfo) -> None:
        if info.health_passed is True:
            bg, fg = PALETTE["success_soft"], PALETTE["success"]
        elif info.health_passed is False:
            bg, fg = PALETTE["danger_soft"], PALETTE["danger"]
        else:
            bg, fg = PALETTE["warning_soft"], PALETTE["warning"]
        self.lbl_banner.setText(f"Health Status: {info.summary}")
        self.lbl_banner.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 8px; "
            "padding: 10px; font-weight: 700;"
        )
        temp_s = f"{info.temperature_c} C" if info.temperature_c is not None else "-"
        poh_s = f"{info.power_on_hours:,} hrs" if info.power_on_hours is not None else "-"
        wear_s = f"{info.wear_percent}%" if info.wear_percent is not None else "-"
        self.lbl_metrics.setText(
            f"Serial: {info.serial}   |   Temperature: {temp_s}   |   "
            f"Power-On Hours: {poh_s}   |   Wear Used: {wear_s}"
        )
        self.tree.clear()
        for attr, val, status in info.attributes:
            self.tree.addTopLevelItem(QTreeWidgetItem([attr, val, status]))

    def _on_failed(self, err: str) -> None:
        self.lbl_banner.setText(err)
        self.lbl_banner.setStyleSheet(
            f"background-color: {PALETTE['danger_soft']}; color: {PALETTE['danger']}; "
            "border-radius: 8px; padding: 10px;"
        )

    def closeEvent(self, event) -> None:
        if self._worker.isRunning():
            self._worker.wait(2000)
        super().closeEvent(event)


class CheckPartitionDialog(ThemedDialog):
    """Immediate Check & Repair Filesystem dialog (read-only check allowed on OS disk)."""

    def __init__(
        self, disk: DiskInfo, part: PartitionInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__(f"Check Partition - /dev/{part.name}", width=540, parent=parent)
        self._part = part
        self._worker: FsCheckWorker | None = None
        fs = (part.fstype or "RAW").upper()
        self.add_header(
            f"Check Partition /dev/{part.name}",
            f"File System: {fs} ({part.size_human}). "
            + ("Active OS disk: read-only check only." if disk.is_system else "Choose check mode."),
        )

        self.chk_repair = QCheckBox("Automatically fix filesystem errors (unmounts partition)")
        self.chk_repair.setEnabled(not disk.is_system and fs != "BTRFS")
        self.body.addWidget(self.chk_repair)

        self.lbl_result = QLabel("Click Start to inspect filesystem integrity.")
        self.lbl_result.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_result)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(170)
        self.log.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 12px;")
        self.body.addWidget(self.log)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.setMinimumHeight(44)
        self.btn_close.clicked.connect(self.accept)
        self.btn_start = QPushButton("Start Check")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_start.setMinimumHeight(44)
        self.btn_start.clicked.connect(self._start_check)
        row.addWidget(self.btn_close)
        row.addWidget(self.btn_start)
        self.body.addLayout(row)

    def _start_check(self) -> None:
        self.btn_start.setEnabled(False)
        self.chk_repair.setEnabled(False)
        self.lbl_result.setText("Checking filesystem...")
        self.log.clear()
        self._worker = FsCheckWorker(
            self._part.name, self._part.fstype or "", self.chk_repair.isChecked(), self
        )
        self._worker.checkFinished.connect(self._on_done)
        self._worker.checkFailed.connect(self._on_fail)
        self._worker.start()

    def _on_done(self, res: FsCheckResult) -> None:
        bg = PALETTE["success_soft"] if res.ok else PALETTE["danger_soft"]
        fg = PALETTE["success"] if res.ok else PALETTE["danger"]
        self.lbl_result.setText(res.summary)
        self.lbl_result.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 8px; "
            "padding: 8px; font-weight: 700;"
        )
        self.log.setPlainText(res.output)
        self.btn_start.setEnabled(True)

    def _on_fail(self, err: str) -> None:
        self.lbl_result.setText(err)
        self.lbl_result.setStyleSheet(
            f"background-color: {PALETTE['danger_soft']}; color: {PALETTE['danger']}; "
            "border-radius: 8px; padding: 8px;"
        )
        self.btn_start.setEnabled(True)

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2000)
        super().closeEvent(event)


class _SurfaceGridWidget(QWidget):
    """AOMEI-style 20x10 solid matte block grid showing read-only surface test results."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._states = [0] * 200
        self.setMinimumHeight(180)

    def set_states(self, states: list[int]) -> None:
        self._states = list(states)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setPen(Qt.PenStyle.NoPen)
        cols, rows, gap = 20, 10, 4
        cw = max(6, (self.width() - gap * (cols - 1)) // cols)
        ch = max(6, (self.height() - gap * (rows - 1)) // rows)
        colors = {0: "#CBD5E1", 1: PALETTE["success"], 2: PALETTE["danger"]}
        for idx, st in enumerate(self._states[: cols * rows]):
            r, c = divmod(idx, cols)
            p.setBrush(QColor(colors.get(st, "#CBD5E1")))
            p.drawRoundedRect(QRect(c * (cw + gap), r * (ch + gap), cw, ch), 3, 3)
        p.end()


class SurfaceTestDialog(ThemedDialog):
    """Read-only Disk Surface Test dialog with live 200-block grid and safe Cancel."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Disk Surface Test - /dev/{disk.name}", width=560, parent=parent)
        self._disk = disk
        self._worker: SurfaceTestWorker | None = None
        self.add_header(
            f"Read-Only Surface Test: /dev/{disk.name}",
            f"{disk.model or 'Storage'} ({disk.size_human}). Scans blocks read-only via badblocks.",
        )

        self.grid = _SurfaceGridWidget()
        self.body.addWidget(self.grid)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(0)
        self.body.addWidget(self.pbar)

        self.lbl_stats = QLabel("Ready to scan. Green = Healthy, Red = Bad Sector.")
        self.lbl_stats.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_stats)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = QPushButton("Close")
        self.btn_cancel.setMinimumHeight(44)
        self.btn_cancel.clicked.connect(self._on_cancel_or_close)
        self.btn_start = QPushButton("Start")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_start.setMinimumHeight(44)
        self.btn_start.clicked.connect(self._start_scan)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_start)
        self.body.addLayout(row)

    def _start_scan(self) -> None:
        self.btn_start.setEnabled(False)
        self.btn_cancel.setText("Cancel Scan")
        self.pbar.setValue(0)
        self._worker = SurfaceTestWorker(self._disk.name, parent=self)
        self._worker.progressUpdated.connect(self._on_progress)
        self._worker.testFailed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, snap: SurfaceTestProgress) -> None:
        self.grid.set_states(snap.block_states)
        self.pbar.setValue(int(snap.percent))
        if snap.finished:
            self.lbl_stats.setText(f"{snap.summary} ({snap.speed_mbs:.1f} MB/s)")
            self.btn_start.setEnabled(True)
            self.btn_cancel.setText("Close")
        else:
            self.lbl_stats.setText(
                f"{snap.percent:.1f}%  |  Speed: {snap.speed_mbs:.1f} MB/s  |  "
                f"Bad Blocks: {snap.bad_blocks}"
            )

    def _on_failed(self, err: str) -> None:
        self.lbl_stats.setText(err)
        self.btn_start.setEnabled(True)
        self.btn_cancel.setText("Close")

    def _on_cancel_or_close(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.lbl_stats.setText("Cancelling surface test...")
            return
        self.accept()

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)
