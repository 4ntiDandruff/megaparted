"""Async QThread workers for Disk/Partition Clone, Partition Recovery, and Windows Tools."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from megaparted.core.errors import ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.ops_clone import clone_disk_task, clone_partition_task
from megaparted.core.ops_recovery import scan_lost_partitions


class CloneWorker(QThread):
    """Background worker executing Disk Clone or Partition Clone with live progress & Cancel."""

    progressUpdated = pyqtSignal(object)
    cloneFailed = pyqtSignal(str)

    def __init__(
        self,
        kind: str,
        src: str,
        dst_disk: str,
        dst_target: str | tuple[int, int] = "",
        mode: str = "smart",
        retries: int = 2,
        regen_uuid: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._kind = kind
        self._src = src
        self._dst_disk = dst_disk
        self._dst_target = dst_target
        self._mode = mode
        self._retries = retries
        self._regen_uuid = regen_uuid
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Signal the active ddrescue/partclone process to stop cleanly."""
        self._cancel_event.set()

    def run(self) -> None:
        try:
            if self._kind == "disk":
                clone_disk_task(
                    self._src, self._dst_disk,
                    on_progress=self.progressUpdated.emit,
                    cancel_event=self._cancel_event,
                    retries=self._retries,
                )
            else:
                clone_partition_task(
                    self._src, self._dst_disk, self._dst_target, self._mode,
                    on_progress=self.progressUpdated.emit,
                    cancel_event=self._cancel_event,
                    regen_uuid=self._regen_uuid,
                )
        except DiskEngineError as exc:
            self.cloneFailed.emit(str(exc))
        except Exception as exc:
            self.cloneFailed.emit(f"[{ERR_TOOL_FAILED}] {exc}")


class RecoveryScanWorker(QThread):
    """Background worker running read-only TestDisk lost-partition scan."""

    scanFinished = pyqtSignal(list)
    scanFailed = pyqtSignal(str)

    def __init__(self, disk: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._disk = disk
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Terminate an in-progress TestDisk scan."""
        self._cancel_event.set()

    def run(self) -> None:
        try:
            found = scan_lost_partitions(self._disk, self._cancel_event)
            self.scanFinished.emit(found)
        except DiskEngineError as exc:
            self.scanFailed.emit(str(exc))
        except Exception as exc:
            self.scanFailed.emit(f"[{ERR_TOOL_FAILED}] {exc}")


class AsyncTaskWorker(QThread):
    """Generic one-shot background QThread runner for UEFI, chntpw, BitLocker, and Restore."""

    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn: Callable[[], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            self.succeeded.emit(self._fn())
        except DiskEngineError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"[{ERR_TOOL_FAILED}] {exc}")
