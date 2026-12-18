"""Immediate diagnostic dialogs: S.M.A.R.T. Disk Health, Check Partition, and Surface Test."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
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
    format_dec_id,
)
from megaparted.ui.dialogs_base import MetricCard, ThemedDialog, fmt_int
from megaparted.ui.theme import PALETTE
from megaparted.workers.diag_worker import FsCheckWorker, SmartWorker, SurfaceTestWorker


class SmartHealthDialog(ThemedDialog):
    """Read-only S.M.A.R.T. health telemetry viewer (allowed on active OS disks)."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Disk Health (S.M.A.R.T.) - /dev/{disk.name}", width=620, parent=parent)
        self._disk_model = disk.model or "Physical Storage Device"
        self.add_header(f"/dev/{disk.name}", self._disk_model)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_health = MetricCard("Health Status", "Reading...")
        self.card_temp = MetricCard("Temperature", "-")
        self.card_poh = MetricCard("Power-On Hours", "-")
        self.card_wear = MetricCard("Wear Used", "-")
        for c in (self.card_health, self.card_temp, self.card_poh, self.card_wear):
            cards.addWidget(c, 1)
        self.body.addLayout(cards)

        self.lbl_serial = QLabel("Reading S.M.A.R.T. telemetry...")
        self.lbl_serial.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_serial)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Attribute", "Value", "Status"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setMinimumHeight(230)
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
            self.card_health.set_value("PASSED", PALETTE["success_soft"], PALETTE["success"])
        elif info.health_passed is False:
            self.card_health.set_value("FAILED", PALETTE["danger_soft"], PALETTE["danger"])
        else:
            self.card_health.set_value("UNKNOWN", PALETTE["warning_soft"], PALETTE["warning"])

        t = info.temperature_c
        t_fg = (
            PALETTE["danger"] if (t or 0) >= 70
            else (PALETTE["warning"] if (t or 0) >= 55 else None)
        )
        self.card_temp.set_value(f"{t} C" if t is not None else "-", fg=t_fg)
        poh_s = f"{fmt_int(info.power_on_hours)} hrs" if info.power_on_hours is not None else "-"
        self.card_poh.set_value(poh_s)
        w = info.wear_percent
        w_fg = (
            PALETTE["danger"] if (w or 0) >= 90
            else (PALETTE["warning"] if (w or 0) >= 70 else PALETTE["success"])
        )
        w_col = w_fg if w is not None else None
        self.card_wear.set_value(f"{w}%" if w is not None else "-", fg=w_col)

        self.lbl_serial.setText(f"Serial: {info.serial}   ·   Summary: {info.summary}")
        self.tree.clear()
        for attr, val, status in info.attributes:
            item = QTreeWidgetItem([attr, val, status])
            item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tree.addTopLevelItem(item)
    def _on_failed(self, err: str) -> None:
        self.card_health.set_value("ERROR", PALETTE["danger_soft"], PALETTE["danger"])
        self.lbl_serial.setText(err)
        self.lbl_serial.setStyleSheet(f"color: {PALETTE['danger']}; font-size: 12px;")
    def _cleanup_before_close(self) -> bool:
        if self._worker.isRunning():
            self._worker.wait(2000)
        return True


class CheckPartitionDialog(ThemedDialog):
    """Immediate Check & Repair Filesystem dialog (read-only check allowed on OS disk)."""

    def __init__(
        self, disk: DiskInfo, part: PartitionInfo, parent: QWidget | None = None
    ) -> None:
        super().__init__(f"Check Partition - /dev/{part.name}", width=540, parent=parent)
        self._part = part
        self._worker: FsCheckWorker | None = None
        self.did_mutate = False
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
        self.btn_close.setMinimumSize(90, 44)
        self.btn_close.clicked.connect(self.accept)
        self.btn_start = QPushButton("Start Check")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_start.setMinimumSize(96, 44)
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
        if self.chk_repair.isChecked():
            self.did_mutate = True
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

    def _cleanup_before_close(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2000)
        return True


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
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PALETTE["bg_subtle"]))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 10, 10)
        pad, cols, rows, gap = 10, 20, 10, 4
        cw = max(6.0, (self.width() - 2 * pad - gap * (cols - 1)) / cols)
        ch = max(6.0, (self.height() - 2 * pad - gap * (rows - 1)) / rows)
        colors = {0: "#CBD5E1", 1: PALETTE["success"], 2: PALETTE["danger"]}
        for idx, st in enumerate(self._states[: cols * rows]):
            r, c = divmod(idx, cols)
            p.setBrush(QColor(colors.get(st, "#CBD5E1")))
            p.drawRoundedRect(QRectF(pad + c * (cw + gap), pad + r * (ch + gap), cw, ch), 3, 3)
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

        self.lbl_stats = QLabel("Ready to scan · Gray: Untested · Green: Healthy · Red: Bad")
        self.lbl_stats.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_stats)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = QPushButton("Close")
        self.btn_cancel.setMinimumSize(90, 44)
        self.btn_cancel.clicked.connect(self._on_cancel_or_close)
        self.btn_start = QPushButton("Start")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_start.setMinimumSize(96, 44)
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
            self.lbl_stats.setText(f"{snap.summary} ({format_dec_id(snap.speed_mbs, 1)} MB/s)")
            self.btn_start.setEnabled(True)
            self.btn_cancel.setText("Close")
        else:
            self.lbl_stats.setText(
                f"{format_dec_id(snap.percent, 1)}% · "
                f"Speed: {format_dec_id(snap.speed_mbs, 1)} MB/s · "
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

    def _cleanup_before_close(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        return True
