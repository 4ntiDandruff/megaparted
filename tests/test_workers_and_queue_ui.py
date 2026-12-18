"""Tests for async ScanWorker, QueueWorker partial failure, and QueuePanel Undo flow."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QApplication

from megaparted.core.errors import (
    ERR_DEVICE_BUSY,
    ERR_PRIVILEGE_REQUIRED,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo, OpResult, QueuedOp
from megaparted.ui.main_window import MainWindow
from megaparted.workers.task_worker import QueueWorker, ScanWorker

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        app.setStyle("Fusion")
    return app  # type: ignore[return-value]


def _make_op(oid: str, op_type: str = "label", disk: str = "sdb", part: str = "sdb1") -> QueuedOp:
    return QueuedOp(
        op_id=oid,
        op_type=op_type,  # type: ignore[arg-type]
        disk=disk,
        partition=part,
        desc=f"{op_type} /dev/{part}",
        params={"fs_type": "ext4", "new_label": "LBL"},
    )


def test_queue_worker_success_and_partial_failure(qt_app: QApplication) -> None:
    ops = [
        _make_op("1", "label", "sdb", "sdb1"),
        _make_op("2", "format", "sdb", "sdb2"),
        _make_op("3", "label", "sdc", "sdc1"),
    ]
    executed: list[str] = []

    def fake_exec(op: QueuedOp) -> str:
        executed.append(op.op_id)
        if op.op_id == "2":
            raise DiskEngineError(ERR_DEVICE_BUSY, "Device sedang digunakan")
        return f"OK {op.op_id}"

    captured: list[OpResult] = []
    worker = QueueWorker(ops, executor=fake_exec)
    worker.queueFinished.connect(lambda res: captured.extend(res))
    worker.start()
    assert worker.wait(3000) is True
    qt_app.processEvents()

    assert executed == ["1", "2"]
    assert [r.status for r in captured] == ["ok", "failed", "cancelled"]
    assert captured[1].error_code == ERR_DEVICE_BUSY


def test_scan_worker_reports_privilege_error_without_crashing(qt_app: QApplication) -> None:
    def fail_sudo() -> None:
        raise DiskEngineError(ERR_PRIVILEGE_REQUIRED, "Sudo NOPASSWD tidak aktif")

    sample = [DiskInfo(name="sdb", path="/dev/sdb", size=10**9, size_human="953.7 MB")]
    got: list[tuple[list[DiskInfo], str]] = []
    worker = ScanWorker(scanner_fn=lambda: sample, sudo_check_fn=fail_sudo)
    worker.scanFinished.connect(lambda disks, msg: got.append((disks, msg)))
    worker.start()
    assert worker.wait(3000) is True
    qt_app.processEvents()

    assert len(got) == 1
    assert len(got[0][0]) == 1
    assert "NOPASSWD" in got[0][1]


def test_queue_panel_instant_delete_undo_and_partial_fail_refresh(qt_app: QApplication) -> None:
    op1 = _make_op("a1", "label", "sdb", "sdb1")
    op2 = _make_op("a2", "label", "sdb", "sdb2")
    op_conflict = _make_op("a3", "label", "sdb", "sdb1")

    def fake_exec(op: QueuedOp) -> str:
        if op.op_id == "a2":
            raise DiskEngineError(ERR_DEVICE_BUSY, "Target sibuk")
        return "Sukses"

    win = MainWindow(auto_scan=False, op_executor=fake_exec)
    assert win.enqueue_op(op1) is True
    assert win.enqueue_op(op2) is True
    # Conflict blocked and banner shown
    assert win.enqueue_op(op_conflict) is False
    assert win.privilege_banner.isHidden() is False

    # Instant delete + inline Undo restores exact order
    win.remove_op_by_id("a1")
    assert [o.op_id for o in win.pending_ops] == ["a2"]
    assert win.queue_panel.undo_bar.isHidden() is False
    win.queue_panel._on_undo_clicked()
    assert [o.op_id for o in win.pending_ops] == ["a1", "a2"]
    assert win.queue_panel.undo_bar.isHidden() is True

    # Instant clear + inline Undo restores all items
    win.clear_queue()
    assert win.pending_ops == []
    win.queue_panel._on_undo_clicked()
    assert [o.op_id for o in win.pending_ops] == ["a1", "a2"]

    # Non-blocking QueueWorker execution stops on partial failure, clears queue, refreshes scan
    with patch.object(win, "request_scan") as mock_scan:
        win.start_queue_execution(show_modal=False)
        assert win._queue_worker is not None
        assert win._queue_worker.wait(3000) is True
        qt_app.processEvents()
        assert win.pending_ops == []
        assert win._busy is False
        assert ERR_DEVICE_BUSY in win.lbl_banner.text()
        mock_scan.assert_called_once()
    win.close()
