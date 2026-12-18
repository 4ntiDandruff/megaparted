"""Non-blocking QThread workers for disk scanning and sequential queue execution."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QThread, pyqtSignal

from megaparted.core.errors import ERR_PRIVILEGE_REQUIRED, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.models import OpResult, QueuedOp
from megaparted.core.ops_partition import (
    change_label_task,
    create_partition_task,
    delete_partition_task,
    format_partition_task,
    wipe_and_init_table,
)
from megaparted.core.ops_resize import resize_partition_task
from megaparted.core.safety import check_sudo_ready
from megaparted.core.scanner import scan_all_disks


def execute_queued_op(op: QueuedOp) -> str:
    """Dispatch a single QueuedOp to the corresponding core disk engine operation."""
    p = op.params
    if op.op_type == "format":
        return format_partition_task(
            str(op.partition), str(p["fs_type"]), str(p.get("label", ""))
        )
    if op.op_type == "create":
        return create_partition_task(
            op.disk,
            int(p["start_b"]),
            int(p["size_mb"]),
            str(p["fs_type"]),
            str(p.get("label", "")),
            int(p["max_end_b"]) if p.get("max_end_b") is not None else None,
        )
    if op.op_type == "resize":
        return resize_partition_task(op.disk, str(op.partition), int(p["new_size_mb"]))
    if op.op_type == "label":
        return change_label_task(
            str(op.partition), str(p["fs_type"]), str(p.get("new_label", ""))
        )
    if op.op_type == "delete":
        return delete_partition_task(str(op.partition))
    if op.op_type == "wipe_init":
        return wipe_and_init_table(
            op.disk, str(p.get("pttype", "gpt")), bool(p.get("zero_fill", False))
        )
    raise DiskEngineError(ERR_TOOL_FAILED, f"Tipe operasi tidak dikenali: {op.op_type}")


class ScanWorker(QThread):
    """Background worker that checks sudo readiness and scans physical disks."""

    scanFinished = pyqtSignal(list, str)
    scanFailed = pyqtSignal(str)

    def __init__(
        self,
        scanner_fn: Callable[[], list] = scan_all_disks,
        sudo_check_fn: Callable[[], None] = check_sudo_ready,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._scanner_fn = scanner_fn
        self._sudo_check_fn = sudo_check_fn

    def run(self) -> None:
        priv_msg = ""
        try:
            self._sudo_check_fn()
        except DiskEngineError as exc:
            if exc.code == ERR_PRIVILEGE_REQUIRED:
                priv_msg = exc.message
            else:
                priv_msg = str(exc)
        try:
            disks = self._scanner_fn()
            self.scanFinished.emit(disks, priv_msg)
        except DiskEngineError as exc:
            self.scanFailed.emit(str(exc))
        except Exception as exc:
            self.scanFailed.emit(f"[{ERR_TOOL_FAILED}] Gagal memindai disk: {exc}")


class QueueWorker(QThread):
    """Background worker executing queued ops sequentially with fail-fast partial reporting."""

    stepStarted = pyqtSignal(int, int, str)
    logLine = pyqtSignal(str)
    stepFinished = pyqtSignal(int, object)
    queueFinished = pyqtSignal(list)

    def __init__(
        self,
        ops: list[QueuedOp],
        executor: Callable[[QueuedOp], str] = execute_queued_op,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._ops = list(ops)
        self._executor = executor

    def run(self) -> None:
        total = len(self._ops)
        results: list[OpResult] = []
        failed_at: int | None = None

        for idx, op in enumerate(self._ops):
            self.stepStarted.emit(idx + 1, total, op.desc)
            self.logLine.emit(f"[*] ({idx + 1}/{total}) {op.desc}")
            try:
                msg = self._executor(op)
                res = OpResult(op_id=op.op_id, status="ok", message=msg, error_code=None)
                results.append(res)
                self.logLine.emit(f"[+] {msg}")
                self.stepFinished.emit(idx + 1, res)
            except DiskEngineError as exc:
                res = OpResult(
                    op_id=op.op_id, status="failed", message=exc.message, error_code=exc.code
                )
                results.append(res)
                self.logLine.emit(f"[!] Gagal [{exc.code}]: {exc.message}")
                self.stepFinished.emit(idx + 1, res)
                failed_at = idx
                break
            except Exception as exc:
                res = OpResult(
                    op_id=op.op_id,
                    status="failed",
                    message=str(exc),
                    error_code=ERR_TOOL_FAILED,
                )
                results.append(res)
                self.logLine.emit(f"[!] Gagal [{ERR_TOOL_FAILED}]: {exc}")
                self.stepFinished.emit(idx + 1, res)
                failed_at = idx
                break

        if failed_at is not None:
            for rem in self._ops[failed_at + 1 :]:
                cancel_res = OpResult(
                    op_id=rem.op_id,
                    status="cancelled",
                    message="Dibatalkan karena operasi sebelumnya gagal",
                    error_code=None,
                )
                results.append(cancel_res)
                self.logLine.emit(f"[-] Dibatalkan: {rem.desc}")

        self.queueFinished.emit(results)
