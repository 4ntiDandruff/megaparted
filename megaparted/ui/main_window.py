"""Main 3-zone AOMEI Partition Assistant window with Virtual Staging Engine & Light Matte UI."""

from __future__ import annotations

import subprocess
from collections.abc import Callable

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QMainWindow, QSplitter, QVBoxLayout, QWidget

from megaparted import __version__
from megaparted.core.errors import DiskEngineError
from megaparted.core.models import DiskInfo, OpResult, PartitionInfo, QueuedOp
from megaparted.core.safety import build_pkexec_relaunch_argv
from megaparted.ui.action_sidebar import ActionSidebar
from megaparted.ui.context_menu import build_context_menu
from megaparted.ui.dialogs_base import ConfirmApplyDialog, PropertiesDialog
from megaparted.ui.dialogs_diag import (
    CheckPartitionDialog,
    SmartHealthDialog,
    SurfaceTestDialog,
)
from megaparted.ui.disk_map import StackedDiskMapWidget
from megaparted.ui.op_prompts import prompt_staged_action
from megaparted.ui.progress_dialog import ExecutionProgressDialog
from megaparted.ui.staging_state import StagingController
from megaparted.ui.theme import build_stylesheet
from megaparted.ui.top_toolbar import StatusBannerArea, TopToolbar
from megaparted.ui.volume_table import VolumeTableWidget
from megaparted.workers.task_worker import QueueWorker, ScanWorker


class MainWindow(QMainWindow):
    """3-zone AOMEI-style Linux Partition Manager window."""

    def __init__(
        self,
        auto_scan: bool = True,
        scanner_fn: Callable[[], list] | None = None,
        sudo_check_fn: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle(f"MegaParted {__version__} - Partition Assistant")
        self.resize(1260, 780)
        self.setMinimumSize(980, 620)
        app = QApplication.instance()
        if isinstance(app, QApplication) and not app.styleSheet():
            app.setStyleSheet(build_stylesheet())

        self._scanner_fn = scanner_fn
        self._sudo_check_fn = sudo_check_fn
        self.staging = StagingController()
        self._selected_disk: str | None = None
        self._selected_part: PartitionInfo | None = None
        self._priv_ok: bool = True
        self._busy: bool = False
        self._scan_worker: ScanWorker | None = None
        self._queue_worker: QueueWorker | None = None
        self._progress_dlg: ExecutionProgressDialog | None = None

        self._build_ui()
        if auto_scan:
            self.start_scan()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self.toolbar = TopToolbar()
        for sig, slot in (
            (self.toolbar.applyClicked, self.apply_queue),
            (self.toolbar.undoClicked, self.undo_staging),
            (self.toolbar.redoClicked, self.redo_staging),
            (self.toolbar.discardClicked, self.discard_staging),
            (self.toolbar.refreshClicked, self.start_scan),
            (self.toolbar.healthClicked, lambda: self.handle_action("smart_health")),
            (self.toolbar.surfaceClicked, lambda: self.handle_action("surface_test")),
            (self.toolbar.checkClicked, lambda: self.handle_action("check_fs")),
        ):
            sig.connect(slot)
        root.addWidget(self.toolbar)

        self.banners = StatusBannerArea()
        self.banners.pkexecRequested.connect(self._relaunch_pkexec)
        root.addWidget(self.banners)

        h_split = QSplitter(Qt.Orientation.Horizontal)
        self.sidebar = ActionSidebar()
        self.sidebar.actionTriggered.connect(self.handle_action)
        self.sidebar.removeOpRequested.connect(self.remove_queued_op)
        self.sidebar.undoDeleteRequested.connect(self.undo_remove_op)
        h_split.addWidget(self.sidebar)

        v_split = QSplitter(Qt.Orientation.Vertical)
        self.volume_table = VolumeTableWidget()
        self.volume_table.selectionChanged.connect(self._on_selection_changed)
        self.volume_table.contextMenuRequested.connect(self._show_context_menu)

        self.disk_map = StackedDiskMapWidget()
        self.disk_map.selectionChanged.connect(self._on_selection_changed)
        self.disk_map.contextMenuRequested.connect(self._show_context_menu)

        v_split.addWidget(self.volume_table)
        v_split.addWidget(self.disk_map)
        v_split.setSizes([360, 320])
        h_split.addWidget(v_split)
        h_split.setSizes([270, 960])
        root.addWidget(h_split, 1)

    def _relaunch_pkexec(self) -> None:
        try:
            subprocess.Popen(build_pkexec_relaunch_argv())
            QApplication.quit()
        except OSError as exc:
            self.banners.show_notice(f"Failed to launch pkexec: {exc}", is_error=True)

    def load_disks(self, disks: list[DiskInfo], priv_msg: str = "") -> None:
        """Load freshly scanned physical disks and recompute virtual preview."""
        self.staging.set_real_disks(disks)
        self._priv_ok = not bool(priv_msg)
        self.banners.set_privilege_warning(priv_msg)
        if not self._selected_disk and self.staging.sim_disks:
            self._selected_disk = self.staging.sim_disks[0].name
            self._selected_part = None
        self._sync_all_views()

    def start_scan(self) -> None:
        """Launch asynchronous ScanWorker to refresh physical hardware layout."""
        if self._busy:
            return
        self._busy = True
        self.toolbar.update_state(
            len(self.staging.pending_ops), self.staging.can_undo, self.staging.can_redo,
            True, status_text="Scanning disks...",
        )
        kwargs: dict[str, object] = {"parent": self}
        if self._scanner_fn is not None:
            kwargs["scanner_fn"] = self._scanner_fn
        if self._sudo_check_fn is not None:
            kwargs["sudo_check_fn"] = self._sudo_check_fn
        self._scan_worker = ScanWorker(**kwargs)  # type: ignore[arg-type]
        self._scan_worker.scanFinished.connect(self._on_scan_finished)
        self._scan_worker.scanFailed.connect(self._on_scan_failed)
        self._scan_worker.start()

    def _on_scan_finished(self, disks: list[DiskInfo], priv_msg: str) -> None:
        self._busy = False
        self.load_disks(disks, priv_msg)
        self.toolbar.lbl_status.setText(f"{len(disks)} disk(s) detected")

    def _on_scan_failed(self, err: str) -> None:
        self._busy = False
        self.banners.show_notice(err, is_error=True)
        self._sync_all_views()

    def _find_selected(self) -> tuple[DiskInfo | None, PartitionInfo | None]:
        disk = next((d for d in self.staging.sim_disks if d.name == self._selected_disk), None)
        if disk is None:
            return None, None
        if self._selected_part is None:
            return disk, None
        for seg in disk.layout:
            if (
                seg.is_unallocated == self._selected_part.is_unallocated
                and seg.start_b == self._selected_part.start_b
                and seg.name == self._selected_part.name
            ):
                return disk, seg
        return disk, None

    def _sync_all_views(self) -> None:
        disk, part = self._find_selected()
        self._selected_disk = disk.name if disk else None
        self._selected_part = part
        sim = self.staging.sim_disks
        self.volume_table.set_disks(sim, self._selected_disk, self._selected_part)
        self.disk_map.set_disks(sim, self._selected_disk, self._selected_part)
        self.sidebar.set_context(disk, part, self._priv_ok, self._busy)
        self.sidebar.set_queue(self.staging.pending_ops, self._busy)
        self._update_toolbar(disk, part)

    def _on_selection_changed(self, disk_name: str, part: PartitionInfo | None) -> None:
        self._selected_disk, self._selected_part = disk_name, part
        disk, matched = self._find_selected()
        self.volume_table.select_item(disk_name, matched)
        self.disk_map.set_selection(disk_name, matched)
        self.sidebar.set_context(disk, matched, self._priv_ok, self._busy)
        self._update_toolbar(disk, matched)

    def _update_toolbar(self, disk: DiskInfo | None, part: PartitionInfo | None) -> None:
        self.toolbar.update_state(
            len(self.staging.pending_ops), self.staging.can_undo, self.staging.can_redo,
            self._busy, has_disk=disk is not None,
            has_part=part is not None and not part.is_unallocated and not part.is_virtual,
        )

    def _show_context_menu(self, disk_name: str, part: PartitionInfo | None, pos: QPoint) -> None:
        self._on_selection_changed(disk_name, part)
        disk, matched = self._find_selected()
        menu = build_context_menu(
            self, disk, matched, self._priv_ok, self._busy, self.handle_action
        )
        menu.exec(pos)

    def enqueue_op(self, op: QueuedOp) -> bool:
        try:
            self.staging.enqueue(op)
        except DiskEngineError as exc:
            self.banners.show_notice(str(exc), is_error=True)
            return False
        self.sidebar.hide_undo_banner()
        self._sync_all_views()
        return True

    def undo_staging(self) -> None:
        if not self._busy and self.staging.undo():
            self._sync_all_views()

    def redo_staging(self) -> None:
        if not self._busy and self.staging.redo():
            self._sync_all_views()

    def discard_staging(self) -> None:
        if not self._busy and self.staging.discard_all():
            self.sidebar.hide_undo_banner()
            self._sync_all_views()

    def remove_queued_op(self, op_id: str) -> None:
        if self._busy:
            return
        try:
            removed = self.staging.remove_op(op_id)
        except DiskEngineError as exc:
            self.banners.show_notice(
                f"Cannot remove op (later ops depend on it): {exc.message}", True
            )
            return
        if removed is not None:
            self.sidebar.show_undo_banner(removed.desc)
            self._sync_all_views()

    def undo_remove_op(self) -> None:
        if self._busy:
            return
        try:
            if self.staging.undo_remove():
                self._sync_all_views()
        except DiskEngineError as exc:
            self.banners.show_notice(str(exc), is_error=True)

    def handle_action(self, action_key: str) -> None:
        disk, part = self._find_selected()
        if disk is None or self._busy:
            return
        imm = {
            "properties": lambda: PropertiesDialog(disk, part, self).exec(),
            "smart_health": lambda: SmartHealthDialog(disk, self).exec(),
            "surface_test": lambda: SurfaceTestDialog(disk, self).exec(),
        }
        if action_key in imm:
            imm[action_key]()
            return
        if action_key == "check_fs" and part is not None and not part.is_unallocated:
            CheckPartitionDialog(disk, part, self).exec()
            return
        op, msg = prompt_staged_action(self, action_key, disk, part, self.staging.pending_ops)
        if msg:
            self.banners.show_notice(msg, is_error=True)
        elif op is not None:
            self.enqueue_op(op)

    def apply_queue(self, executor: Callable[[QueuedOp], str] | None = None) -> None:
        if not self.staging.pending_ops or self._busy:
            return
        if ConfirmApplyDialog(self.staging.pending_ops, self).exec() != QDialog.DialogCode.Accepted:
            return
        self._busy = True
        self._sync_all_views()
        self._progress_dlg = ExecutionProgressDialog(len(self.staging.pending_ops), self)
        self._queue_worker = QueueWorker(self.staging.pending_ops, executor=executor, parent=self)
        w, d = self._queue_worker, self._progress_dlg
        d.cancelRequested.connect(w.request_cancel)
        w.stepStarted.connect(d.on_step_started)
        w.stepCancelAllowed.connect(d.set_cancel_allowed)
        w.logLine.connect(d.append_log)
        w.stepFinished.connect(d.on_step_finished)
        w.queueFinished.connect(self._on_queue_finished)
        self._queue_worker.start()
        self._progress_dlg.exec()

    def _on_queue_finished(self, results: list[OpResult]) -> None:
        if self._progress_dlg is not None:
            self._progress_dlg.on_queue_finished(results)
        self._busy = False
        self.staging.clear_after_apply()
        failed = [r for r in results if r.status == "failed"]
        if failed:
            self.banners.show_notice(
                f"Apply stopped with error [{failed[0].error_code}]: {failed[0].message}", True
            )
        else:
            self.banners.show_notice(f"Applied {len(results)} operation(s) successfully.", False)
        self.start_scan()

    def closeEvent(self, event) -> None:
        for w in (self._scan_worker, self._queue_worker):
            if w is not None and w.isRunning():
                w.wait(2500)
        super().closeEvent(event)
