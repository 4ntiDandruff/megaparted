"""Light Matte borderless progress dialog for sequential Apply queue execution."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QWidget,
)

from megaparted.core.models import OpResult
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.theme import PALETTE


class ExecutionProgressDialog(ThemedDialog):
    """Non-blocking progress and live log viewer for QueueWorker apply cycles."""

    cancelRequested = pyqtSignal()

    def __init__(self, total_steps: int, parent: QWidget | None = None) -> None:
        super().__init__("Applying Pending Operations", width=560, parent=parent)
        self._total = max(1, total_steps)
        self._done = False

        self.lbl_title = QLabel("Applying Pending Operations...")
        self.lbl_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.body.addWidget(self.lbl_title)

        self.lbl_step = QLabel(f"Step 0 / {self._total}")
        self.lbl_step.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_step)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, self._total)
        self.pbar.setValue(0)
        self.body.addWidget(self.pbar)

        self.lbl_cancel_note = QLabel("")
        self.lbl_cancel_note.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_cancel_note)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(200)
        self.log.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 12px;")
        self.body.addWidget(self.log)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = QPushButton("Cancel Remaining")
        self.btn_cancel.setMinimumHeight(44)
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.btn_close = QPushButton("Close")
        self.btn_close.setObjectName("primaryBtn")
        self.btn_close.setMinimumHeight(44)
        self.btn_close.setEnabled(False)
        self.btn_close.clicked.connect(self.accept)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_close)
        self.body.addLayout(row)

    def on_step_started(self, idx: int, total: int, desc: str) -> None:
        self.lbl_step.setText(f"Step {idx} / {total}: {desc}")
        self.pbar.setRange(0, max(1, total))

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
        self.pbar.setValue(idx)

    def on_queue_finished(self, results: list[OpResult]) -> None:
        self._done = True
        self.btn_cancel.setEnabled(False)
        self.btn_close.setEnabled(True)
        self.lbl_cancel_note.setText("")

        ok_cnt = sum(1 for r in results if r.status == "ok")
        fail_cnt = sum(1 for r in results if r.status == "failed")
        canc_cnt = sum(1 for r in results if r.status == "cancelled")

        if fail_cnt == 0 and canc_cnt == 0:
            self.lbl_title.setText("All Operations Completed Successfully")
            self.lbl_title.setStyleSheet(
                f"font-size: 16px; font-weight: 700; color: {PALETTE['success']};"
            )
        else:
            self.lbl_title.setText(
                f"Completed with Warnings ({ok_cnt} OK, {fail_cnt} Failed, {canc_cnt} Cancelled)"
            )
            self.lbl_title.setStyleSheet(
                f"font-size: 16px; font-weight: 700; color: {PALETTE['danger']};"
            )
        self.pbar.setValue(self.pbar.maximum())

    def _on_cancel(self) -> None:
        self.btn_cancel.setEnabled(False)
        self.lbl_cancel_note.setText("Stopping after current step...")
        self.cancelRequested.emit()

    def reject(self) -> None:
        if self._done:
            super().reject()

    def attach_worker(self, worker, on_finished) -> None:
        """Bind QueueWorker lifecycle signals to this progress dialog."""
        self.cancelRequested.connect(worker.request_cancel)
        worker.stepStarted.connect(self.on_step_started)
        worker.stepCancelAllowed.connect(self.set_cancel_allowed)
        worker.logLine.connect(self.append_log)
        worker.stepFinished.connect(self.on_step_finished)
        worker.queueFinished.connect(on_finished)
