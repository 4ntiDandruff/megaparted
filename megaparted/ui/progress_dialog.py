"""AOMEI Operation Progress dialog: left Royal Blue panel, dual Current/Total bars & live log."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import OpResult

if TYPE_CHECKING:
    from megaparted.workers.task_worker import QueueWorker
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.icons import render_svg_pixmap
from megaparted.ui.palette import PALETTE


class ExecutionProgressDialog(ThemedDialog):
    """AOMEI-style Operation Progress modal with left graphic panel & dual progress bars."""

    cancelRequested = pyqtSignal()

    def __init__(self, total_steps: int, parent: QWidget | None = None) -> None:
        super().__init__("Operation Progress", width=650, parent=parent)
        self._total = max(1, total_steps)
        self._done = False

        split = QHBoxLayout()
        split.setSpacing(14)

        # Left AOMEI Royal Blue matte status graphic panel
        left = QFrame()
        left.setFixedWidth(164)
        left.setStyleSheet(
            f"QFrame {{ background-color: {PALETTE['dialog_header_blue']}; border-radius: 10px; }}"
        )
        ll = QVBoxLayout(left)
        ll.setContentsMargins(14, 18, 14, 18)
        ll.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(render_svg_pixmap("disk", "#FFFFFF", 48))
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_side_status = QLabel("Executing...")
        self.lbl_side_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_side_status.setStyleSheet("color: #FFFFFF; font-size: 14px; font-weight: 700;")
        self.lbl_side_count = QLabel(f"0 / {self._total} step(s)")
        self.lbl_side_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_side_count.setStyleSheet("color: #DCE7FF; font-size: 12px;")
        ll.addStretch(1)
        ll.addWidget(ic)
        ll.addWidget(self.lbl_side_status)
        ll.addWidget(self.lbl_side_count)
        ll.addStretch(1)
        split.addWidget(left)

        # Right panel: dual progress bars + log
        right = QVBoxLayout()
        right.setSpacing(8)
        self.lbl_title = QLabel("Applying Pending Operations...")
        self.lbl_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        right.addWidget(self.lbl_title)

        self.lbl_step = QLabel(f"Step 0 / {self._total}")
        self.lbl_step.setObjectName("mutedLabel")
        right.addWidget(self.lbl_step)

        right.addWidget(QLabel("Current Operation:"))
        self.pbar_current = QProgressBar()
        self.pbar_current.setRange(0, 100)
        self.pbar_current.setValue(0)
        right.addWidget(self.pbar_current)

        right.addWidget(QLabel("Total Progress:"))
        self.pbar = QProgressBar()
        self.pbar.setRange(0, self._total)
        self.pbar.setValue(0)
        right.addWidget(self.pbar)

        self.lbl_cancel_note = QLabel("")
        self.lbl_cancel_note.setObjectName("mutedLabel")
        right.addWidget(self.lbl_cancel_note)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(150)
        self.log.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 12px;")
        right.addWidget(self.log)
        split.addLayout(right, 1)
        self.body.addLayout(split)

        row = QHBoxLayout()
        self.chk_shutdown = QCheckBox("Shut down PC after completing")
        row.addWidget(self.chk_shutdown)
        row.addStretch(1)
        self.btn_cancel = QPushButton("Cancel Remaining")
        self.btn_cancel.setMinimumHeight(42)
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.btn_close = QPushButton("OK")
        self.btn_close.setObjectName("primaryBtn")
        self.btn_close.setMinimumHeight(42)
        self.btn_close.setMinimumWidth(88)
        self.btn_close.setEnabled(False)
        self.btn_close.clicked.connect(self.accept)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_close)
        self.body.addLayout(row)

    def on_step_started(self, idx: int, total: int, desc: str) -> None:
        self.lbl_step.setText(f"Step {idx} / {total}: {desc}")
        self.lbl_side_count.setText(f"{idx} / {total} step(s)")
        self.pbar.setRange(0, max(1, total))
        self.pbar_current.setRange(0, 0)

    def set_cancel_allowed(self, allowed: bool) -> None:
        """Lock Cancel button during in-place disk structure mutations."""
        if self._done:
            return
        self.btn_cancel.setEnabled(allowed)
        self.lbl_cancel_note.setText(
            ""
            if allowed
            else "Cancel locked while writing partition structure to protect data integrity."
        )

    def append_log(self, line: str) -> None:
        self.log.append(line)

    def on_step_finished(self, idx: int, _res: OpResult) -> None:
        self.pbar_current.setRange(0, 100)
        self.pbar_current.setValue(100)
        self.pbar.setValue(idx)

    def on_queue_finished(self, results: list[OpResult]) -> None:
        self._done = True
        self.btn_cancel.setEnabled(False)
        self.btn_close.setEnabled(True)
        self.lbl_cancel_note.setText("")
        self.pbar_current.setRange(0, 100)
        self.pbar_current.setValue(100)

        ok_cnt = sum(1 for r in results if r.status == "ok")
        fail_cnt = sum(1 for r in results if r.status == "failed")
        canc_cnt = sum(1 for r in results if r.status == "cancelled")

        if fail_cnt == 0 and canc_cnt == 0:
            self.lbl_side_status.setText("Completed")
            self.lbl_title.setText("All Operations Completed Successfully")
            self.lbl_title.setStyleSheet(
                f"font-size: 15px; font-weight: 700; color: {PALETTE['success']};"
            )
        else:
            self.lbl_side_status.setText("Finished")
            self.lbl_title.setText(
                f"Completed with Warnings ({ok_cnt} OK, {fail_cnt} Failed, {canc_cnt} Cancelled)"
            )
            self.lbl_title.setStyleSheet(
                f"font-size: 15px; font-weight: 700; color: {PALETTE['danger']};"
            )
        self.pbar.setValue(self.pbar.maximum())

    def _on_cancel(self) -> None:
        self.btn_cancel.setEnabled(False)
        self.lbl_cancel_note.setText("Stopping after current step...")
        self.cancelRequested.emit()

    def reject(self) -> None:
        if self._done:
            super().reject()

    def attach_worker(
        self, worker: QueueWorker, on_finished: Callable[[list[OpResult]], None]
    ) -> None:
        """Bind QueueWorker lifecycle signals to this progress dialog."""
        self.cancelRequested.connect(worker.request_cancel)
        worker.stepStarted.connect(self.on_step_started)
        worker.stepCancelAllowed.connect(self.set_cancel_allowed)
        worker.logLine.connect(self.append_log)
        worker.stepFinished.connect(self.on_step_finished)
        worker.queueFinished.connect(on_finished)
