"""Async QThread workers for immediate diagnostics: SMART Health, Check FS, and Surface Test."""

from __future__ import annotations

import threading

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from megaparted.core.errors import ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.ops_diagnostics import (
    check_filesystem_task,
    read_smart_health,
    run_surface_test,
)


class SmartWorker(QThread):
    """Background worker loading S.M.A.R.T. health telemetry for a disk."""

    smartReady = pyqtSignal(object)
    smartFailed = pyqtSignal(str)

    def __init__(self, disk: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._disk = disk

    def run(self) -> None:
        try:
            self.smartReady.emit(read_smart_health(self._disk))
        except DiskEngineError as exc:
            self.smartFailed.emit(str(exc))
        except Exception as exc:
            self.smartFailed.emit(f"[{ERR_TOOL_FAILED}] {exc}")


class FsCheckWorker(QThread):
    """Background worker running filesystem check or repair."""

    checkFinished = pyqtSignal(object)
    checkFailed = pyqtSignal(str)

    def __init__(
        self, partition: str, fstype: str, repair: bool = False, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._partition = partition
        self._fstype = fstype
        self._repair = repair

    def run(self) -> None:
        try:
            self.checkFinished.emit(
                check_filesystem_task(self._partition, self._fstype, self._repair)
            )
        except DiskEngineError as exc:
            self.checkFailed.emit(str(exc))
        except Exception as exc:
            self.checkFailed.emit(f"[{ERR_TOOL_FAILED}] {exc}")


class SurfaceTestWorker(QThread):
    """Background worker streaming read-only surface bad-block scan progress."""

    progressUpdated = pyqtSignal(object)
    testFailed = pyqtSignal(str)

    def __init__(
        self, disk: str, max_blocks: int | None = None, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._disk = disk
        self._max_blocks = max_blocks
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Signal the active badblocks process to terminate cleanly."""
        self._cancel_event.set()

    def run(self) -> None:
        try:
            run_surface_test(
                self._disk,
                on_progress=self.progressUpdated.emit,
                cancel_event=self._cancel_event,
                max_blocks=self._max_blocks,
            )
        except DiskEngineError as exc:
            self.testFailed.emit(str(exc))
        except Exception as exc:
            self.testFailed.emit(f"[{ERR_TOOL_FAILED}] {exc}")
