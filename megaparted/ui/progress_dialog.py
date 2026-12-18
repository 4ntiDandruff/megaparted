"""Single physical-apply confirmation dialog and non-blocking execution progress dialog."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import OpResult, QueuedOp
from megaparted.ui.dialogs_base import MatteDialog
from megaparted.ui.theme import COLORS


class ConfirmApplyDialog(MatteDialog):
    """Single safety gate modal summarizing all queued physical disk operations."""

    def __init__(self, ops: list[QueuedOp], parent: QWidget | None = None) -> None:
        super().__init__("Konfirmasi Eksekusi Fisik", parent, width=480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        lead = QLabel(
            f"Operasi berikut akan segera diterapkan ke perangkat keras "
            f"(<b style='color:{COLORS['danger_ink']};'>{len(ops)} langkah</b>):",
            self,
        )
        lead.setWordWrap(True)
        layout.addWidget(lead)

        summary_box = QTextEdit(self)
        summary_box.setReadOnly(True)
        summary_box.setMaximumHeight(180)
        summary_box.setPlainText(
            "\n".join(f"{idx + 1}. {op.desc}" for idx, op in enumerate(ops))
        )
        layout.addWidget(summary_box)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Batal", self)
        btn_cancel.clicked.connect(self.reject)
        btn_apply = QPushButton("Terapkan ke Disk", self)
        btn_apply.setObjectName("dangerBtn")
        btn_apply.clicked.connect(self.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_apply)
        layout.addLayout(btns)


class ProgressDialog(MatteDialog):
    """Non-blocking progress and live log dialog driven by QueueWorker signals."""

    def __init__(self, total: int, parent: QWidget | None = None) -> None:
        super().__init__("Mengeksekusi Operasi Disk", parent, width=520)
        self.setModal(True)
        self._finished = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.lbl_step = QLabel("Menyiapkan antrean operasi...", self)
        self.lbl_step.setStyleSheet(f"color: {COLORS['ink']}; font-size: 13px; font-weight: 600;")
        self.lbl_step.setWordWrap(True)
        layout.addWidget(self.lbl_step)

        self.bar = QProgressBar(self)
        self.bar.setRange(0, max(1, total))
        self.bar.setValue(0)
        layout.addWidget(self.bar)

        self.log_view = QTextEdit(self)
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(180)
        layout.addWidget(self.log_view)

        self.lbl_summary = QLabel("", self)
        self.lbl_summary.setWordWrap(True)
        layout.addWidget(self.lbl_summary)

        btns = QHBoxLayout()
        btns.addStretch()
        self.btn_close = QPushButton("Tutup", self)
        self.btn_close.setObjectName("primaryBtn")
        self.btn_close.setEnabled(False)
        self.btn_close.clicked.connect(self.accept)
        btns.addWidget(self.btn_close)
        layout.addLayout(btns)

    def on_step_started(self, idx: int, total: int, desc: str) -> None:
        self.lbl_step.setText(f"Memproses ({idx}/{total}): {desc}")

    def on_log_line(self, line: str) -> None:
        self.log_view.append(line)

    def on_step_finished(self, completed: int, _res: OpResult) -> None:
        self.bar.setValue(completed)

    def on_queue_finished(self, results: list[OpResult]) -> None:
        self._finished = True
        ok_n = sum(1 for r in results if r.status == "ok")
        fail_n = sum(1 for r in results if r.status == "failed")
        cancel_n = sum(1 for r in results if r.status == "cancelled")

        if fail_n == 0:
            self.lbl_step.setText("Semua operasi selesai dengan sukses.")
            self.lbl_summary.setStyleSheet(
                f"color: {COLORS['success']}; font-size: 13px; font-weight: 700;"
            )
            self.lbl_summary.setText(f"Ringkasan: {ok_n} Berhasil")
        else:
            first_fail = next(r for r in results if r.status == "failed")
            self.lbl_step.setText("Eksekusi berhenti karena terjadi kesalahan.")
            self.lbl_summary.setStyleSheet(
                f"color: {COLORS['danger_ink']}; font-size: 13px; font-weight: 700;"
            )
            self.lbl_summary.setText(
                f"Ringkasan: {ok_n} Berhasil, {fail_n} Gagal [{first_fail.error_code}], "
                f"{cancel_n} Dibatalkan"
            )
        self.btn_close.setEnabled(True)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if not self._finished:
            event.ignore()
            return
        super().closeEvent(event)

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape and not self._finished:
            return
        super().keyPressEvent(event)
