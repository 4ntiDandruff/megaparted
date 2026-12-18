"""AOMEI-style Disk Clone and Partition Clone dialogs with live progress & safe Cancel."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo, format_dec_id
from megaparted.core.ops_clone import CloneProgress
from megaparted.core.tool_caps import ToolCapabilities
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.theme import PALETTE
from megaparted.workers.v04_worker import CloneWorker


class CloneDiskDialog(ThemedDialog):
    """Clone an entire physical disk (including OS disk as source) to a non-OS target disk."""

    def __init__(
        self, src_disk: DiskInfo, all_disks: list[DiskInfo], parent: QWidget | None = None
    ) -> None:
        super().__init__(f"Clone Disk - /dev/{src_disk.name}", width=540, parent=parent)
        self._src = src_disk
        self._worker: CloneWorker | None = None
        self.did_mutate = False

        self.add_header(
            f"Clone Disk /dev/{src_disk.name}",
            f"Source: {src_disk.model or 'Storage'} ({src_disk.size_human}). "
            "All existing data on the selected target disk will be overwritten.",
        )

        self.body.addWidget(QLabel("Target Disk (Non-OS, capacity >= source)"))
        self.combo_dst = QComboBox()
        for d in all_disks:
            if d.name == src_disk.name or d.is_system or d.size < src_disk.size:
                continue
            self.combo_dst.addItem(
                f"/dev/{d.name} - {d.model or 'Storage'} ({d.size_human})", d.name
            )
        self.body.addWidget(self.combo_dst)

        row_r = QHBoxLayout()
        row_r.addWidget(QLabel("Bad-Sector Retries (ddrescue -r):"), 1)
        self.spin_retries = QSpinBox()
        self.spin_retries.setRange(0, 3)
        self.spin_retries.setValue(2)
        self.spin_retries.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spin_retries.setMinimumWidth(104)
        row_r.addWidget(self.spin_retries)
        self.body.addLayout(row_r)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(0)
        self.body.addWidget(self.pbar)

        self.lbl_status = QLabel(
            "Ready to clone. Backup GPT header is auto-adjusted when target is larger."
            if self.combo_dst.count() > 0
            else "No eligible non-OS target disk (>= source size) detected."
        )
        self.lbl_status.setObjectName("mutedLabel")
        self.lbl_status.setWordWrap(True)
        self.body.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.setMinimumHeight(44)
        self.btn_close.setMinimumWidth(90)
        self.btn_close.clicked.connect(self._on_cancel_or_close)
        self.btn_start = QPushButton("Start Clone")
        self.btn_start.setObjectName("dangerBtn")
        self.btn_start.setMinimumHeight(44)
        self.btn_start.setMinimumWidth(116)
        self.btn_start.setEnabled(self.combo_dst.count() > 0)
        self.btn_start.clicked.connect(self._start)
        btns.addWidget(self.btn_close)
        btns.addWidget(self.btn_start)
        self.body.addLayout(btns)

    def _start(self) -> None:
        dst = str(self.combo_dst.currentData() or "")
        if not dst:
            return
        self.btn_start.setEnabled(False)
        self.combo_dst.setEnabled(False)
        self.btn_close.setText("Cancel")
        self.pbar.setValue(0)
        self.lbl_status.setText(f"Cloning /dev/{self._src.name} -> /dev/{dst}...")
        self._worker = CloneWorker(
            kind="disk",
            src=self._src.name,
            dst_disk=dst,
            retries=self.spin_retries.value(),
            parent=self,
        )
        self._worker.progressUpdated.connect(self._on_progress)
        self._worker.cloneFailed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, snap: CloneProgress) -> None:
        self.pbar.setValue(int(snap.percent))
        if snap.finished:
            self.did_mutate = not snap.cancelled
            col = PALETTE["warning"] if snap.cancelled else PALETTE["success"]
            self.lbl_status.setStyleSheet(f"color: {col}; font-weight: 700;")
            self.lbl_status.setText(snap.summary)
            self.btn_close.setText("Close")
            self.btn_start.setEnabled(True)
            self.combo_dst.setEnabled(True)
        else:
            self.lbl_status.setText(
                f"{snap.mode} · {format_dec_id(snap.percent, 1)}% · "
                f"{format_dec_id(snap.speed_mbs, 1)} MB/s · "
                f"Rescued: {snap.rescued_human} · Bad areas: {snap.bad_areas}"
            )

    def _on_failed(self, err: str) -> None:
        self.lbl_status.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        self.lbl_status.setText(err)
        self.btn_close.setText("Close")
        self.btn_start.setEnabled(True)
        self.combo_dst.setEnabled(True)

    def _on_cancel_or_close(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self.lbl_status.setText("Cancelling clone...")
            return
        self.accept()

    def closeEvent(self, event) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)


class ClonePartitionDialog(ThemedDialog):
    """Clone a partition into a non-OS partition or unallocated gap (Smart or Rescue mode)."""

    def __init__(
        self,
        src_part: PartitionInfo,
        all_disks: list[DiskInfo],
        caps: ToolCapabilities,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Clone Partition - /dev/{src_part.name}", width=540, parent=parent)
        self._src = src_part
        self._worker: CloneWorker | None = None
        self.did_mutate = False

        fs_lbl = (src_part.fstype or "RAW").upper()
        self.add_header(
            f"Clone Partition /dev/{src_part.name}",
            f"Source: {fs_lbl} ({src_part.size_human}). Target space will be overwritten.",
        )

        self.body.addWidget(QLabel("Target Non-OS Partition or Unallocated Space (>= source)"))
        self.combo_dst = QComboBox()
        for d in all_disks:
            if d.is_system or not d.pttype:
                continue
            for seg in d.layout:
                if seg.size < src_part.size:
                    continue
                if seg.is_unallocated:
                    self.combo_dst.addItem(
                        f"/dev/{d.name} Unallocated ({seg.size_human})",
                        (d.name, (seg.start_b, seg.end_b)),
                    )
                elif seg.name != src_part.name and not seg.is_virtual:
                    self.combo_dst.addItem(
                        f"/dev/{seg.name} - {(seg.fstype or 'RAW').upper()} ({seg.size_human})",
                        (d.name, seg.name),
                    )
        self.body.addWidget(self.combo_dst)

        self.body.addWidget(QLabel("Clone Method"))
        self.combo_mode = QComboBox()
        if caps.partclone_for(src_part.fstype):
            self.combo_mode.addItem("Smart Clone (Used blocks only - partclone)", "smart")
        if caps.ddrescue:
            self.combo_mode.addItem(
                "Sector-by-Sector Rescue (Bad-sector safe - ddrescue)", "rescue"
            )
        self.body.addWidget(self.combo_mode)

        self.chk_uuid = QCheckBox("Regenerate filesystem UUID on target (prevents mount clash)")
        self.chk_uuid.setChecked(True)
        self.body.addWidget(self.chk_uuid)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(0)
        self.body.addWidget(self.pbar)

        can_run = self.combo_dst.count() > 0 and self.combo_mode.count() > 0
        self.lbl_status = QLabel(
            "Ready to clone partition."
            if can_run
            else "No eligible non-OS target space (>= source size) or clone binary found."
        )
        self.lbl_status.setObjectName("mutedLabel")
        self.lbl_status.setWordWrap(True)
        self.body.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.setMinimumHeight(44)
        self.btn_close.setMinimumWidth(90)
        self.btn_close.clicked.connect(self._on_cancel_or_close)
        self.btn_start = QPushButton("Start Clone")
        self.btn_start.setObjectName("dangerBtn")
        self.btn_start.setMinimumHeight(44)
        self.btn_start.setMinimumWidth(116)
        self.btn_start.setEnabled(can_run)
        self.btn_start.clicked.connect(self._start)
        btns.addWidget(self.btn_close)
        btns.addWidget(self.btn_start)
        self.body.addLayout(btns)

    def _start(self) -> None:
        data = self.combo_dst.currentData()
        if not data:
            return
        dst_disk, dst_target = data
        self.btn_start.setEnabled(False)
        self.combo_dst.setEnabled(False)
        self.btn_close.setText("Cancel")
        self.pbar.setValue(0)
        self._worker = CloneWorker(
            kind="partition",
            src=self._src.name,
            dst_disk=dst_disk,
            dst_target=dst_target,
            mode=str(self.combo_mode.currentData() or "rescue"),
            regen_uuid=self.chk_uuid.isChecked(),
            parent=self,
        )
        self._worker.progressUpdated.connect(self._on_progress)
        self._worker.cloneFailed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, snap: CloneProgress) -> None:
        self.pbar.setValue(int(snap.percent))
        if snap.finished:
            self.did_mutate = not snap.cancelled
            col = PALETTE["warning"] if snap.cancelled else PALETTE["success"]
            self.lbl_status.setStyleSheet(f"color: {col}; font-weight: 700;")
            self.lbl_status.setText(snap.summary)
            self.btn_close.setText("Close")
            self.btn_start.setEnabled(True)
            self.combo_dst.setEnabled(True)
        else:
            self.lbl_status.setText(
                f"{snap.mode} · {format_dec_id(snap.percent, 1)}% · "
                f"{format_dec_id(snap.speed_mbs, 1)} MB/s"
            )

    def _on_failed(self, err: str) -> None:
        self.lbl_status.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        self.lbl_status.setText(err)
        self.btn_close.setText("Close")
        self.btn_start.setEnabled(True)
        self.combo_dst.setEnabled(True)

    def _on_cancel_or_close(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self.lbl_status.setText("Cancelling clone...")
            return
        self.accept()

    def closeEvent(self, event) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)
