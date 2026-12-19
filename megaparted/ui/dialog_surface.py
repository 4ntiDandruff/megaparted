"""Upgraded AOMEI Disk Surface Test dialog: dense 20x10 block grid, Quick Check & status cards."""

from __future__ import annotations

import time

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPaintEvent
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import (
    DiskInfo,
    SurfaceTestProgress,
    format_bytes,
    format_dec_id,
)
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE
from megaparted.workers.diag_worker import SurfaceTestWorker


class _SurfaceGridWidget(QWidget):
    """AOMEI-style dense 20x10 solid matte block grid for read-only surface scan."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._states = [0] * 200
        self.setMinimumHeight(186)

    def set_states(self, states: list[int]) -> None:
        self._states = list(states)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PALETTE["bg_subtle"]))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 10, 10)
        pad, cols, rows, gap = 10, 20, 10, 3
        cw = max(6.0, (self.width() - 2 * pad - gap * (cols - 1)) / cols)
        ch = max(6.0, (self.height() - 2 * pad - gap * (rows - 1)) / rows)
        colors = {0: "#CBD5E1", 1: PALETTE["success"], 2: PALETTE["danger"]}
        for idx, st in enumerate(self._states[: cols * rows]):
            r, c = divmod(idx, cols)
            p.setBrush(QColor(colors.get(st, "#CBD5E1")))
            p.drawRoundedRect(QRectF(pad + c * (cw + gap), pad + r * (ch + gap), cw, ch), 2.5, 2.5)
        p.end()


class SurfaceTestDialog(ThemedDialog):
    """AOMEI Disk Surface Test with dense grid, block-size legend, Quick Check & elapsed timers."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Disk Surface Test - /dev/{disk.name}", width=600, parent=parent)
        self._disk = disk
        self._worker: SurfaceTestWorker | None = None
        self._started_at: float = 0.0
        block_b = max(1, disk.size // 200)
        self.add_header(
            f"Disk Surface Test - /dev/{disk.name}",
            f"{disk.model or 'Storage'} ({disk.size_human}) · Read-only bad sector scan.",
            icon_key="surface",
        )

        # Legend row (= XX MB/block, Normal, Damaged)
        leg = QHBoxLayout()
        leg.setSpacing(12)
        leg.addWidget(QLabel(f"1 Block = {format_bytes(block_b)}"))
        leg.addStretch(1)
        for name, col in (
            ("Normal", PALETTE["success"]),
            ("Damaged", PALETTE["danger"]),
            ("Pending", "#CBD5E1"),
        ):
            dot = QFrame()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(f"background-color: {col}; border-radius: 3px;")
            leg.addWidget(dot)
            leg.addWidget(QLabel(name))
        self.body.addLayout(leg)

        self.grid = _SurfaceGridWidget()
        self.body.addWidget(self.grid)

        # 4-metric status strip matching AOMEI Surface Test
        st_row = QHBoxLayout()
        st_row.setSpacing(8)
        self.lbl_bad_count = self._stat_box(st_row, "Bad Sector", "0")
        self.lbl_checked = self._stat_box(st_row, "Checked", "0%")
        self.lbl_elapsed = self._stat_box(st_row, "Elapsed", "00:00")
        self.lbl_remaining = self._stat_box(st_row, "Speed", "-")
        self.body.addLayout(st_row)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(0)
        self.body.addWidget(self.pbar)

        self.lbl_stats = QLabel("Ready to scan.")
        self.lbl_stats.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_stats)

        row = QHBoxLayout()
        self.chk_quick = QCheckBox("Quick Check")
        row.addWidget(self.chk_quick)
        row.addStretch(1)
        self.btn_cancel = QPushButton("Close")
        self.btn_cancel.setMinimumSize(90, 42)
        self.btn_cancel.clicked.connect(self._on_cancel_or_close)
        self.btn_start = QPushButton("Start")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_start.setMinimumSize(96, 42)
        self.btn_start.clicked.connect(self._start_scan)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_start)
        self.body.addLayout(row)

    def _stat_box(self, lay: QHBoxLayout, cap: str, val: str) -> QLabel:
        box = QFrame()
        box.setObjectName("targetCard")
        vl = QVBoxLayout(box)
        vl.setContentsMargins(10, 6, 10, 6)
        vl.setSpacing(2)
        c = QLabel(cap)
        c.setObjectName("mutedLabel")
        v = QLabel(val)
        v.setStyleSheet("font-size: 13px; font-weight: 700;")
        vl.addWidget(c)
        vl.addWidget(v)
        lay.addWidget(box, 1)
        return v

    def _start_scan(self) -> None:
        self.btn_start.setEnabled(False)
        self.btn_cancel.setText("Cancel Scan")
        self.pbar.setValue(0)
        self._started_at = time.monotonic()
        max_blk = (
            min(262144, max(4096, (self._disk.size // 4096) // 10))
            if self.chk_quick.isChecked() else None
        )
        self._worker = SurfaceTestWorker(self._disk.name, max_blocks=max_blk, parent=self)
        self._worker.progressUpdated.connect(self._on_progress)
        self._worker.testFailed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, snap: SurfaceTestProgress) -> None:
        self.grid.set_states(snap.block_states)
        self.pbar.setValue(int(snap.percent))
        elapsed = int(max(0.0, time.monotonic() - self._started_at)) if self._started_at else 0
        self.lbl_bad_count.setText(str(snap.bad_blocks))
        self.lbl_checked.setText(f"{format_dec_id(snap.percent, 1)}%")
        self.lbl_elapsed.setText(f"{elapsed // 60:02d}:{elapsed % 60:02d}")
        self.lbl_remaining.setText(f"{format_dec_id(snap.speed_mbs, 1)} MB/s")
        if snap.finished:
            self.lbl_stats.setText(f"{snap.summary} ({format_dec_id(snap.speed_mbs, 1)} MB/s)")
            self.btn_start.setEnabled(True)
            self.btn_cancel.setText("Close")
        else:
            self.lbl_stats.setText(f"Scanning /dev/{self._disk.name}...")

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
