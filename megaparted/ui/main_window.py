"""Single Drive Focus main window coordinator with async QThread workers & Undo queue."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from megaparted import __version__
from megaparted.core.errors import DiskEngineError
from megaparted.core.models import DiskInfo, OpResult, PartitionInfo, QueuedOp
from megaparted.core.queue_validator import validate_enqueue
from megaparted.ui.op_prompts import (
    build_delete_op,
    prompt_create_op,
    prompt_format_op,
    prompt_label_op,
    prompt_resize_op,
    prompt_wipe_init_op,
)
from megaparted.ui.progress_dialog import ConfirmApplyDialog, ProgressDialog
from megaparted.ui.sidebar_panel import SidebarPanel
from megaparted.ui.theme import COLORS, build_app_qss
from megaparted.ui.workspace_card import DriveWorkspacePanel
from megaparted.workers.task_worker import QueueWorker, ScanWorker, execute_queued_op


class MainWindow(QMainWindow):
    """Primary desktop window coordinating sidebar drives, workspace panel, queue, and workers."""

    def __init__(
        self,
        auto_scan: bool = True,
        op_executor: Callable[[QueuedOp], str] = execute_queued_op,
    ) -> None:
        super().__init__()
        self.setWindowTitle(f"MegaParted v{__version__} - Partition Assistant")
        self.resize(1160, 740)
        self.setMinimumSize(980, 640)
        self.disks: list[DiskInfo] = []
        self.selected_disk: DiskInfo | None = None
        self.selected_part: PartitionInfo | None = None
        self.pending_ops: list[QueuedOp] = []
        self._busy = False
        self._preserve_banner = False
        self._op_executor = op_executor
        self._scan_worker: ScanWorker | None = None
        self._queue_worker: QueueWorker | None = None
        self._progress_dlg: ProgressDialog | None = None

        self.setStyleSheet(build_app_qss())
        self._init_layout()
        if auto_scan:
            self.request_scan()

    def _init_layout(self) -> None:
        root = QWidget(self)
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)

        self.privilege_banner = QFrame(root)
        self.privilege_banner.setObjectName("privilegeBanner")
        pb_l = QHBoxLayout(self.privilege_banner)
        pb_l.setContentsMargins(16, 10, 16, 10)
        self.lbl_banner = QLabel("", self.privilege_banner)
        self.lbl_banner.setWordWrap(True)
        pb_l.addWidget(self.lbl_banner)
        self.privilege_banner.hide()
        outer.addWidget(self.privilege_banner)

        splitter = QSplitter(Qt.Orientation.Horizontal, root)
        splitter.setChildrenCollapsible(False)
        outer.addWidget(splitter, 1)

        self.sidebar = SidebarPanel(splitter)
        self.drive_list = self.sidebar.drive_list
        self.btn_refresh = self.sidebar.btn_refresh
        self.queue_panel = self.sidebar.queue_panel
        self.sidebar.refreshRequested.connect(self.request_scan)
        self.sidebar.diskClicked.connect(self.select_disk)
        self.queue_panel.removeRequested.connect(self.remove_op_by_id)
        self.queue_panel.clearRequested.connect(self.clear_queue)
        self.queue_panel.undoRequested.connect(self.restore_undo_snapshot)
        self.queue_panel.applyRequested.connect(self.on_apply_requested)
        splitter.addWidget(self.sidebar)

        self.workspace = DriveWorkspacePanel(splitter)
        self.workspace.partitionSelected.connect(self._on_partition_selected)
        for act in ("format", "create", "resize", "label", "delete"):
            sig = getattr(self.workspace, f"{act}Requested")
            sig.connect(lambda _c=False, a=act: self._trigger_part_action(a))
        self.workspace.wipeRequested.connect(self.on_wipe_disk_clicked)
        splitter.addWidget(self.workspace)
        splitter.setSizes([310, 820])

    def show_banner(self, message: str, is_error: bool = True) -> None:
        if not message:
            self.privilege_banner.hide()
            return
        bg = COLORS["danger_bg"] if is_error else COLORS["surface"]
        fg = COLORS["danger_ink"] if is_error else COLORS["ink"]
        qss = (
            f"QFrame#privilegeBanner {{ background-color: {bg}; "
            "border: none; border-radius: 14px; }"
        )
        self.privilege_banner.setStyleSheet(qss)
        self.lbl_banner.setStyleSheet(f"color: {fg}; font-size: 13px; font-weight: 600;")
        self.lbl_banner.setText(message)
        self.privilege_banner.show()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.sidebar.set_busy(busy)
        self.workspace.set_busy(busy)

    def request_scan(self, preserve_banner: bool = False) -> None:
        """Start a non-blocking ScanWorker unless one is already running."""
        if self._scan_worker is not None and self._scan_worker.isRunning():
            return
        self._preserve_banner = preserve_banner
        self.btn_refresh.setEnabled(False)
        worker = ScanWorker(parent=self)
        worker.scanFinished.connect(self._on_scan_finished)
        worker.scanFailed.connect(self._on_scan_failed)
        worker.finished.connect(worker.deleteLater)
        self._scan_worker = worker
        worker.start()

    def _on_scan_finished(self, disks: list[DiskInfo], privilege_msg: str) -> None:
        self._scan_worker = None
        self.btn_refresh.setEnabled(not self._busy)
        if privilege_msg:
            self.show_banner(privilege_msg, is_error=True)
        elif not self._preserve_banner:
            self.show_banner("")
        self._preserve_banner = False
        self.apply_scanned_disks(disks)

    def _on_scan_failed(self, err_msg: str) -> None:
        self._scan_worker = None
        self._preserve_banner = False
        self.btn_refresh.setEnabled(not self._busy)
        self.show_banner(err_msg, is_error=True)

    def apply_scanned_disks(self, disks: list[DiskInfo]) -> None:
        prev_disk = self.selected_disk.name if self.selected_disk else None
        prev_part = self.selected_part.name if self.selected_part else None
        self.disks = list(disks)
        self.sidebar.set_disks(self.disks)

        if not self.disks:
            self.selected_disk = None
            self.selected_part = None
            self.workspace.show_disk(None)
            return

        target = next((d for d in self.disks if d.name == prev_disk), None)
        if target is None:
            target = next((d for d in self.disks if d.is_usb and not d.is_system), self.disks[0])
        self.select_disk_by_name(target.name, prefer_part=prev_part)

    def _on_partition_selected(self, part: PartitionInfo) -> None:
        self.selected_part = part

    def select_disk_by_name(self, name: str, prefer_part: str | None = None) -> None:
        disk = self.sidebar.select_disk_by_name(name)
        if disk is not None:
            self.select_disk(disk, prefer_part=prefer_part)

    def select_disk(self, disk: DiskInfo, prefer_part: str | None = None) -> None:
        self.selected_disk = disk
        self.selected_part = self.workspace.show_disk(disk, prefer_part=prefer_part)

    def enqueue_op(self, op: QueuedOp) -> bool:
        try:
            validate_enqueue(self.pending_ops, op)
        except DiskEngineError as exc:
            self.show_banner(exc.message, is_error=True)
            return False
        self.pending_ops.append(op)
        self.show_banner("")
        self.queue_panel.set_ops(self.pending_ops)
        return True

    def remove_op_by_id(self, op_id: str) -> None:
        if self._busy:
            return
        for idx, op in enumerate(self.pending_ops):
            if op.op_id == op_id:
                removed = self.pending_ops.pop(idx)
                self.queue_panel.set_ops(self.pending_ops)
                self.queue_panel.show_undo_snapshot([(idx, removed)])
                return

    def clear_queue(self) -> None:
        if self._busy or not self.pending_ops:
            return
        snapshot = list(enumerate(self.pending_ops))
        self.pending_ops.clear()
        self.queue_panel.set_ops(self.pending_ops)
        self.queue_panel.show_undo_snapshot(snapshot)

    def restore_undo_snapshot(self, snapshot: list[tuple[int, QueuedOp]]) -> None:
        if self._busy:
            return
        trial = list(self.pending_ops)
        for idx, op in sorted(snapshot, key=lambda pair: pair[0]):
            try:
                validate_enqueue(trial, op)
            except DiskEngineError as exc:
                self.show_banner(exc.message, is_error=True)
                return
            trial.insert(min(idx, len(trial)), op)
        self.pending_ops = trial
        self.show_banner("")
        self.queue_panel.set_ops(self.pending_ops)

    def on_apply_requested(self) -> None:
        if self._busy or not self.pending_ops:
            return
        self.queue_panel.dismiss_undo()
        if ConfirmApplyDialog(self.pending_ops, self).exec():
            self.start_queue_execution()

    def start_queue_execution(self, show_modal: bool = True) -> None:
        ops = list(self.pending_ops)
        self.set_busy(True)
        dlg = ProgressDialog(len(ops), self)
        self._progress_dlg = dlg
        worker = QueueWorker(ops, executor=self._op_executor, parent=self)
        worker.stepStarted.connect(dlg.on_step_started)
        worker.logLine.connect(dlg.on_log_line)
        worker.stepFinished.connect(dlg.on_step_finished)
        worker.queueFinished.connect(dlg.on_queue_finished)
        worker.queueFinished.connect(self._on_queue_finished)
        worker.finished.connect(worker.deleteLater)
        self._queue_worker = worker
        worker.start()
        if show_modal:
            dlg.exec()

    def _on_queue_finished(self, results: list[OpResult]) -> None:
        self._queue_worker = None
        self.pending_ops.clear()
        self.queue_panel.set_ops(self.pending_ops)
        self.set_busy(False)
        failed = next((r for r in results if r.status == "failed"), None)
        if failed is not None:
            self.show_banner(f"Eksekusi berhenti [{failed.error_code}]: {failed.message}", True)
        else:
            self.show_banner("")
        self.request_scan(preserve_banner=failed is not None)

    def _trigger_part_action(self, action: str) -> None:
        disk, part = self.selected_disk, self.selected_part
        if not disk or not part:
            return
        op: QueuedOp | None = None
        if action == "create" and part.is_unallocated:
            op = prompt_create_op(disk, part, self)
        elif not part.is_unallocated:
            handlers = {
                "format": lambda: prompt_format_op(disk, part, self),
                "resize": lambda: prompt_resize_op(disk, part, self),
                "label": lambda: prompt_label_op(disk, part, self),
                "delete": lambda: build_delete_op(disk, part),
            }
            if fn := handlers.get(action):
                op = fn()
        if op is not None:
            self.enqueue_op(op)

    def on_wipe_disk_clicked(self) -> None:
        disk = self.selected_disk
        if disk and not disk.is_system and (op := prompt_wipe_init_op(disk, self)):
            self.enqueue_op(op)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._queue_worker is not None and self._queue_worker.isRunning():
            event.ignore()
            return
        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.wait(5000)
        super().closeEvent(event)
