"""Main 3-zone AOMEI Partition Assistant window with Virtual Staging Engine & Light Matte UI."""

from __future__ import annotations

import subprocess
from collections.abc import Callable

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QApplication, QDialog, QMainWindow, QSplitter

from megaparted import __version__
from megaparted.core.errors import DiskEngineError
from megaparted.core.models import DiskInfo, OpResult, PartitionInfo, QueuedOp
from megaparted.core.safety import build_pkexec_relaunch_argv
from megaparted.core.tool_caps import probe_capabilities
from megaparted.ui.action_sidebar import ActionSidebar
from megaparted.ui.context_menu import build_context_menu
from megaparted.ui.dialogs_base import ConfirmApplyDialog
from megaparted.ui.disk_map import StackedDiskMapWidget
from megaparted.ui.icons import app_icon
from megaparted.ui.menu_router import handle_multi_op_dialog
from megaparted.ui.op_prompts import prompt_staged_action, run_immediate_action
from megaparted.ui.progress_dialog import ExecutionProgressDialog
from megaparted.ui.staging_state import StagingController
from megaparted.ui.status_bar import BottomStatusBar, build_and_wire_window
from megaparted.ui.theme import build_stylesheet
from megaparted.ui.top_toolbar import StatusBannerArea, TopToolbar
from megaparted.ui.volume_table import VolumeTableWidget
from megaparted.workers.task_worker import QueueWorker, ScanWorker


class MainWindow(QMainWindow):
    """3-zone AOMEI-style Linux Partition Manager window."""

    toolbar: TopToolbar
    banners: StatusBannerArea
    main_splitter: QSplitter
    sidebar: ActionSidebar
    volume_table: VolumeTableWidget
    disk_map: StackedDiskMapWidget
    status_bar: BottomStatusBar

    def __init__(
        self, auto_scan: bool = True, scanner_fn: Callable[[], list] | None = None,
        sudo_check_fn: Callable[[], None] | None = None,
        op_executor: Callable[[QueuedOp], str] | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle(f"MegaParted {__version__} - Partition Assistant")
        self.setWindowIcon(app_icon())
        self.resize(1320, 810)
        self.setMinimumSize(1040, 640)
        if isinstance(app := QApplication.instance(), QApplication) and not app.styleSheet():
            app.setStyleSheet(build_stylesheet())

        self._scanner_fn, self._sudo_check_fn, self._op_executor = (
            scanner_fn, sudo_check_fn, op_executor
        )
        self.caps, self.staging = probe_capabilities(), StagingController()
        self.prefs: dict[str, str] = {"size_unit": "Auto (GB/MB)", "temp_unit": "Celsius (C)"}
        self._selected_disk: str | None = None
        self._selected_part: PartitionInfo | None = None
        self._priv_ok, self._busy = True, False
        self._scan_worker: ScanWorker | None = None
        self._queue_worker: QueueWorker | None = None
        self._progress_dlg: ExecutionProgressDialog | None = None

        self._shortcuts = build_and_wire_window(self)
        if auto_scan:
            self.start_scan()

    def _relaunch_pkexec(self) -> None:
        try:
            subprocess.Popen(build_pkexec_relaunch_argv())
            QApplication.quit()
        except OSError as exc:
            self.banners.show_notice(f"Failed to launch pkexec: {exc}", True)

    def load_disks(self, disks: list[DiskInfo], priv_msg: str = "") -> None:
        self.staging.set_real_disks(disks)
        self._priv_ok = not bool(priv_msg)
        self.banners.set_privilege_warning(priv_msg)
        if not self._selected_disk and self.staging.sim_disks:
            self._selected_disk, self._selected_part = self.staging.sim_disks[0].name, None
        self._sync_all_views()

    def start_scan(self) -> None:
        if self._busy:
            return
        self.toolbar.close_popovers()
        self._busy = True
        self._sync_chrome(*self._find_selected())
        kw: dict[str, object] = {"parent": self}
        if self._scanner_fn:
            kw["scanner_fn"] = self._scanner_fn
        if self._sudo_check_fn:
            kw["sudo_check_fn"] = self._sudo_check_fn
        self._scan_worker = sw = ScanWorker(**kw)  # type: ignore[arg-type]
        sw.scanFinished.connect(self._on_scan_finished)
        sw.scanFailed.connect(self._on_scan_failed)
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
        key = (sp.is_unallocated, sp.start_b, sp.name)
        for seg in disk.layout:
            if (seg.is_unallocated, seg.start_b, seg.name) == key:
                return disk, seg
        return disk, None

    def _sync_chrome(self, disk: DiskInfo | None, part: PartitionInfo | None) -> None:
        self.toolbar.update_state(
            len(self.staging.pending_ops), self.staging.can_undo, self.staging.can_redo,
            self._busy, has_disk=disk is not None,
            has_part=part is not None and not part.is_unallocated and not part.is_virtual,
            caps=self.caps,
        )
        self.status_bar.update_state(
            disk, part, len(self.staging.sim_disks),
            len(self.staging.pending_ops), self._priv_ok, self._busy,
        )

    def _sync_all_views(self) -> None:
        disk, part = self._find_selected()
        self._selected_disk, self._selected_part = (disk.name if disk else None), part
        sim, tu = self.staging.sim_disks, self.prefs.get("temp_unit", "C")
        self.volume_table.set_disks(sim, self._selected_disk, part, temp_unit=tu)
        self.disk_map.set_disks(sim, self._selected_disk, part, temp_unit=tu)
        self.sidebar.set_context(disk, part, self._priv_ok, self._busy, self.caps, temp_unit=tu)
        self.sidebar.set_queue(self.staging.pending_ops, self._busy)
        self._sync_chrome(disk, part)

    def _on_selection_changed(self, disk_name: str, part: PartitionInfo | None) -> None:
        self.toolbar.close_popovers()
        self._selected_disk, self._selected_part = disk_name, part
        disk, matched = self._find_selected()
        tu = self.prefs.get("temp_unit", "C")
        self.volume_table.select_item(disk_name, matched)
        self.disk_map.set_selection(disk_name, matched)
        self.sidebar.set_context(disk, matched, self._priv_ok, self._busy, self.caps, temp_unit=tu)
        self._sync_chrome(disk, matched)

    def _on_item_activated(self, disk_name: str, part: PartitionInfo | None) -> None:
        self._on_selection_changed(disk_name, part)
        disk, matched = self._find_selected()
        if disk is None or self._busy:
            return
        if matched is not None and matched.is_unallocated and not disk.is_system and self._priv_ok:
            self.handle_action("create")
        else:
            self.handle_action("properties")

    def _on_delete_shortcut(self) -> None:
        disk, part = self._find_selected()
        if (
            disk and part and not part.is_unallocated
            and not disk.is_system and self._priv_ok and not self._busy
        ):
            self.handle_action("delete")

    def _show_context_menu(self, disk_name: str, part: PartitionInfo | None, pos: QPoint) -> None:
        self._on_selection_changed(disk_name, part)
        d, m = self._find_selected()
        build_context_menu(
            self, d, m, self._priv_ok, self._busy, self.handle_action, self.caps
        ).exec(pos)

    def enqueue_op(self, op: QueuedOp) -> bool:
        return self.enqueue_ops([op])

    def enqueue_ops(self, ops: list[QueuedOp]) -> bool:
        try:
            self.staging.enqueue_many(ops)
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
            rem = self.staging.remove_op(op_id)
        except DiskEngineError as exc:
            self.banners.show_notice(f"Cannot remove op (dependent steps): {exc.message}", True)
            return
        if rem:
            self.sidebar.show_undo_banner(rem.desc)
            self._sync_all_views()

    def undo_remove_op(self) -> None:
        try:
            if not self._busy and self.staging.undo_remove():
                self._sync_all_views()
        except DiskEngineError as exc:
            self.banners.show_notice(str(exc), True)

    def _handle_toolbar_clone(self) -> None:
        d, p = self._find_selected()
        if p and not p.is_unallocated and not p.is_virtual:
            self.handle_action("clone_part")
        elif d:
            self.handle_action("clone_disk")

    def _handle_wizard_click(self, key: str) -> None:
        self._handle_toolbar_clone() if key == "clone" else self.handle_action(key)

    def handle_action(self, action_key: str) -> None:
        if self._busy:
            return
        if action_key == "properties" or handle_multi_op_dialog(self, action_key):
            if action_key == "properties":
                self.sidebar.show_inspector()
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
        elif op:
            self.enqueue_op(op)

    def apply_queue(
        self, executor: Callable[[QueuedOp], str] | None = None, show_modal: bool = True
    ) -> None:
        if not self.staging.pending_ops or self._busy:
            return
        if show_modal:
            ok = ConfirmApplyDialog(self.staging.pending_ops, self).exec()
            if ok != QDialog.DialogCode.Accepted:
                return
        self._busy = True
        self._sync_all_views()
        exec_fn = executor if executor is not None else self._op_executor
        d = ExecutionProgressDialog(len(self.staging.pending_ops), self)
        w = QueueWorker(self.staging.pending_ops, executor=exec_fn, parent=self)
        self._progress_dlg, self._queue_worker = d, w
        d.attach_worker(w, self._on_queue_finished)
        w.start()
        if show_modal:
            d.exec()

    def _on_queue_finished(self, results: list[OpResult]) -> None:
        if self._progress_dlg:
            self._progress_dlg.on_queue_finished(results)
        self._busy = False
        self.staging.clear_after_apply()
        fail = next((r for r in results if r.status == "failed"), None)
        msg = (
            f"Apply stopped [{fail.error_code}]: {fail.message}"
            if fail
            else f"Applied {len(results)} operation(s) successfully."
        )
        self.banners.show_notice(msg, fail is not None)
        self.start_scan()

    def closeEvent(self, event) -> None:
        if self._queue_worker and self._queue_worker.isRunning():
            self.banners.show_notice("Operation in progress - wait before closing.", True)
            event.ignore()
            return
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.wait(2500)
        super().closeEvent(event)
