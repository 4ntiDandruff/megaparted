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
from megaparted.core.tool_caps import ToolCapabilities, probe_capabilities
from megaparted.ui.action_sidebar import ActionSidebar
from megaparted.ui.context_menu import build_context_menu
from megaparted.ui.dialogs_base import ConfirmApplyDialog
from megaparted.ui.disk_map import StackedDiskMapWidget
from megaparted.ui.op_prompts import prompt_staged_action, run_immediate_action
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
        op_executor: Callable[[QueuedOp], str] | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle(f"MegaParted {__version__} - Partition Assistant")
        self.resize(1300, 790)
        self.setMinimumSize(1020, 620)
        app = QApplication.instance()
        if isinstance(app, QApplication) and not app.styleSheet():
            app.setStyleSheet(build_stylesheet())

        self._scanner_fn, self._sudo_check_fn, self._op_executor = (
            scanner_fn, sudo_check_fn, op_executor
        )
        self.caps: ToolCapabilities = probe_capabilities()
        self.staging = StagingController()
        self._selected_disk: str | None = None
        self._selected_part: PartitionInfo | None = None
        self._priv_ok, self._busy = True, False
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
        tb = self.toolbar
        for sig, slot in (
            (tb.applyClicked, self.apply_queue),
            (tb.undoClicked, self.undo_staging),
            (tb.redoClicked, self.redo_staging),
            (tb.discardClicked, self.discard_staging),
            (tb.refreshClicked, self.start_scan),
            (tb.cloneClicked, self._handle_toolbar_clone),
            (tb.recoverClicked, lambda: self.handle_action("recover_part")),
            (tb.winToolsClicked, lambda: self.handle_action("win_tools")),
            (tb.healthClicked, lambda: self.handle_action("smart_health")),
            (tb.surfaceClicked, lambda: self.handle_action("surface_test")),
            (tb.checkClicked, lambda: self.handle_action("check_fs")),
        ):
            sig.connect(slot)
        root.addWidget(tb)

        self.banners = StatusBannerArea()
        self.banners.pkexecRequested.connect(self._relaunch_pkexec)
        root.addWidget(self.banners)

        hs, vs = QSplitter(Qt.Orientation.Horizontal), QSplitter(Qt.Orientation.Vertical)
        self.sidebar = ActionSidebar()
        self.sidebar.actionTriggered.connect(self.handle_action)
        self.sidebar.removeOpRequested.connect(self.remove_queued_op)
        self.sidebar.undoDeleteRequested.connect(self.undo_remove_op)
        self.volume_table, self.disk_map = VolumeTableWidget(), StackedDiskMapWidget()
        for view in (self.volume_table, self.disk_map):
            view.selectionChanged.connect(self._on_selection_changed)
            view.contextMenuRequested.connect(self._show_context_menu)
            vs.addWidget(view)
        vs.setSizes([360, 320])
        hs.addWidget(self.sidebar)
        hs.addWidget(vs)
        hs.setSizes([270, 990])
        root.addWidget(hs, 1)

    def _relaunch_pkexec(self) -> None:
        try:
            subprocess.Popen(build_pkexec_relaunch_argv())
            QApplication.quit()
        except OSError as exc:
            self.banners.show_notice(f"Failed to launch pkexec: {exc}", True)

    def load_disks(self, disks: list[DiskInfo], priv_msg: str = "") -> None:
        """Load freshly scanned physical disks and recompute virtual preview."""
        self.staging.set_real_disks(disks)
        self._priv_ok = not bool(priv_msg)
        self.banners.set_privilege_warning(priv_msg)
        if not self._selected_disk and self.staging.sim_disks:
            self._selected_disk, self._selected_part = self.staging.sim_disks[0].name, None
        self._sync_all_views()
        self.toolbar.lbl_status.setText(f"{len(disks)} disk(s) detected")

    def start_scan(self) -> None:
        """Launch asynchronous ScanWorker to refresh physical hardware layout."""
        if self._busy:
            return
        self._busy = True
        self.toolbar.update_state(
            len(self.staging.pending_ops), self.staging.can_undo, self.staging.can_redo,
            True, status_text="Scanning disks...", caps=self.caps,
        )
        kw: dict[str, object] = {"parent": self}
        if self._scanner_fn:
            kw["scanner_fn"] = self._scanner_fn
        if self._sudo_check_fn:
            kw["sudo_check_fn"] = self._sudo_check_fn
        sw = ScanWorker(**kw)  # type: ignore[arg-type]
        sw.scanFinished.connect(self._on_scan_finished)
        sw.scanFailed.connect(self._on_scan_failed)
        self._scan_worker = sw
        sw.start()

    def _on_scan_finished(self, disks: list[DiskInfo], priv_msg: str) -> None:
        self._busy = False
        self.load_disks(disks, priv_msg)

    def _on_scan_failed(self, err: str) -> None:
        self._busy = False
        self.banners.show_notice(err, True)
        self._sync_all_views()

    def _find_selected(self) -> tuple[DiskInfo | None, PartitionInfo | None]:
        disk = next((d for d in self.staging.sim_disks if d.name == self._selected_disk), None)
        if disk is None or self._selected_part is None:
            return disk, None
        sp = self._selected_part
        for seg in disk.layout:
            if (seg.is_unallocated, seg.start_b, seg.name) == (
                sp.is_unallocated, sp.start_b, sp.name
            ):
                return disk, seg
        return disk, None

    def _update_toolbar(self, disk: DiskInfo | None, part: PartitionInfo | None) -> None:
        self.toolbar.update_state(
            len(self.staging.pending_ops), self.staging.can_undo, self.staging.can_redo,
            self._busy, has_disk=disk is not None,
            has_part=part is not None and not part.is_unallocated and not part.is_virtual,
            caps=self.caps,
        )

    def _sync_all_views(self) -> None:
        disk, part = self._find_selected()
        self._selected_disk = disk.name if disk else None
        self._selected_part = part
        sim = self.staging.sim_disks
        self.volume_table.set_disks(sim, self._selected_disk, self._selected_part)
        self.disk_map.set_disks(sim, self._selected_disk, self._selected_part)
        self.sidebar.set_context(disk, part, self._priv_ok, self._busy, self.caps)
        self.sidebar.set_queue(self.staging.pending_ops, self._busy)
        self._update_toolbar(disk, part)

    def _on_selection_changed(self, disk_name: str, part: PartitionInfo | None) -> None:
        self._selected_disk, self._selected_part = disk_name, part
        disk, matched = self._find_selected()
        self.volume_table.select_item(disk_name, matched)
        self.disk_map.set_selection(disk_name, matched)
        self.sidebar.set_context(disk, matched, self._priv_ok, self._busy, self.caps)
        self._update_toolbar(disk, matched)

    def _show_context_menu(self, disk_name: str, part: PartitionInfo | None, pos: QPoint) -> None:
        self._on_selection_changed(disk_name, part)
        d, m = self._find_selected()
        menu = build_context_menu(
            self, d, m, self._priv_ok, self._busy, self.handle_action, self.caps
        )
        menu.exec(pos)

    def enqueue_op(self, op: QueuedOp) -> bool:
        try:
            self.staging.enqueue(op)
        except DiskEngineError as exc:
            self.banners.show_notice(str(exc), True)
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
            self.banners.show_notice(f"Cannot remove op (dependent steps): {exc.message}", True)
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
            self.banners.show_notice(str(exc), True)

    def _handle_toolbar_clone(self) -> None:
        disk, part = self._find_selected()
        if part is not None and not part.is_unallocated and not part.is_virtual:
            self.handle_action("clone_part")
        elif disk is not None:
            self.handle_action("clone_disk")

    def handle_action(self, action_key: str) -> None:
        if self._busy:
            return
        disk, part = self._find_selected()
        handled, rescan = run_immediate_action(
            self, action_key, disk, part, self.staging.real_disks, self.caps
        )
        if handled:
            if rescan:
                self.start_scan()
            return
        if disk is None:
            return
        op, msg = prompt_staged_action(self, action_key, disk, part, self.staging.pending_ops)
        if msg:
            self.banners.show_notice(msg, True)
        elif op is not None:
            self.enqueue_op(op)

    def apply_queue(
        self, executor: Callable[[QueuedOp], str] | None = None, show_modal: bool = True
    ) -> None:
        if not self.staging.pending_ops or self._busy:
            return
        if show_modal:
            res_code = ConfirmApplyDialog(self.staging.pending_ops, self).exec()
            if res_code != QDialog.DialogCode.Accepted:
                return
        self._busy = True
        self._sync_all_views()
        d = ExecutionProgressDialog(len(self.staging.pending_ops), self)
        w = QueueWorker(
            self.staging.pending_ops,
            executor=executor if executor is not None else self._op_executor,
            parent=self,
        )
        self._progress_dlg, self._queue_worker = d, w
        d.cancelRequested.connect(w.request_cancel)
        w.stepStarted.connect(d.on_step_started)
        w.stepCancelAllowed.connect(d.set_cancel_allowed)
        w.logLine.connect(d.append_log)
        w.stepFinished.connect(d.on_step_finished)
        w.queueFinished.connect(self._on_queue_finished)
        w.start()
        if show_modal:
            d.exec()

    def _on_queue_finished(self, results: list[OpResult]) -> None:
        if self._progress_dlg is not None:
            self._progress_dlg.on_queue_finished(results)
        self._busy = False
        self.staging.clear_after_apply()
        failed = [r for r in results if r.status == "failed"]
        msg = (
            f"Apply stopped with error [{failed[0].error_code}]: {failed[0].message}"
            if failed
            else f"Applied {len(results)} operation(s) successfully."
        )
        self.banners.show_notice(msg, bool(failed))
        self.start_scan()

    def closeEvent(self, event) -> None:
        if self._queue_worker and self._queue_worker.isRunning():
            self.banners.show_notice("Operation in progress - wait before closing.", True)
            event.ignore()
            return
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.wait(2500)
        super().closeEvent(event)
