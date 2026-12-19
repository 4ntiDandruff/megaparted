"""Async QThread workers for disk scanning and sequential virtual-resolved queue execution."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from megaparted.core.errors import ERR_PRIVILEGE_REQUIRED, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.models import OpResult, QueuedOp
from megaparted.core.ops_advanced import (
    allocate_free_space_task,
    convert_partition_table_task,
    merge_partitions_task,
    set_partition_flags_task,
    split_partition_task,
)
from megaparted.core.ops_partition import (
    change_label_task,
    create_partition_and_identify,
    delete_partition_task,
    format_partition_task,
    wipe_and_init_table,
)
from megaparted.core.ops_resize import move_and_resize_partition_task, resize_partition_task
from megaparted.core.ops_wipe import wipe_block_device
from megaparted.core.safety import check_sudo_ready
from megaparted.core.scanner import read_disk_temps_fast, scan_all_disks
from megaparted.core.virtual_engine import is_virtual_part_name

NON_CANCELLABLE_OPS: frozenset[str] = frozenset(
    {"resize", "move", "split", "merge", "allocate", "convert_pt", "wipe_init"}
)


def _resolve_part(name: str | None, virt_map: dict[str, str]) -> str:
    raw = str(name or "")
    if is_virtual_part_name(raw):
        resolved = virt_map.get(raw)
        if not resolved:
            raise DiskEngineError(
                ERR_TOOL_FAILED, f"Virtual partition {raw} was not created by a prior step."
            )
        return resolved
    return raw


def execute_staged_op(op: QueuedOp, virt_map: dict[str, str]) -> str:
    """Dispatch a single QueuedOp while resolving virtual partition IDs across chained ops."""
    p = op.params
    if op.op_type == "format":
        part = _resolve_part(op.partition, virt_map)
        if bool(p.get("wipe_before", False)):
            wipe_block_device(part, "zero")
        return format_partition_task(part, str(p.get("fs_type", "")), str(p.get("label", "")))
    if op.op_type == "create":
        new_part, msg = create_partition_and_identify(
            op.disk,
            int(p.get("start_b", 0)),
            int(p.get("size_mb", 0)),
            str(p.get("fs_type", "")),
            str(p.get("label", "")),
            p.get("max_end_b"),
        )
        vid = str(p.get("virtual_id") or "")
        if vid:
            virt_map[vid] = new_part
        return msg
    if op.op_type == "resize":
        part = _resolve_part(op.partition, virt_map)
        return resize_partition_task(op.disk, part, int(p.get("new_size_mb", 0)))
    if op.op_type == "move":
        part = _resolve_part(op.partition, virt_map)
        return move_and_resize_partition_task(
            op.disk, part, int(p.get("new_start_b", 0)), int(p.get("new_size_mb", 0))
        )
    if op.op_type == "split":
        part = _resolve_part(op.partition, virt_map)
        new_part, msg = split_partition_task(
            op.disk,
            part,
            int(p.get("keep_size_mb", 0)),
            str(p.get("new_fs", "ext4")),
            str(p.get("new_label", "")),
        )
        vid = str(p.get("virtual_id") or "")
        if vid:
            virt_map[vid] = new_part
        return msg
    if op.op_type == "merge":
        part = _resolve_part(op.partition, virt_map)
        donor_raw = str(p.get("donor", ""))
        donor = (
            "Unallocated"
            if donor_raw == "Unallocated"
            else _resolve_part(donor_raw, virt_map)
        )
        return merge_partitions_task(
            op.disk,
            part,
            donor,
            int(p.get("gap_start_b", 0)),
            int(p.get("gap_end_b", 0)),
            str(p.get("merge_folder", "")),
        )
    if op.op_type == "allocate":
        part = _resolve_part(op.partition, virt_map)
        donor = _resolve_part(str(p.get("donor", "")), virt_map)
        return allocate_free_space_task(op.disk, donor, part, int(p.get("alloc_mb", 0)))
    if op.op_type == "label":
        part = _resolve_part(op.partition, virt_map)
        return change_label_task(part, str(p.get("fs_type", "")), str(p.get("new_label", "")))
    if op.op_type == "flags":
        part = _resolve_part(op.partition, virt_map)
        return set_partition_flags_task(op.disk, part, [str(f) for f in (p.get("flags") or [])])
    if op.op_type == "delete":
        part = _resolve_part(op.partition, virt_map)
        return delete_partition_task(part)
    if op.op_type == "wipe_init":
        return wipe_and_init_table(
            op.disk, str(p.get("pttype", "gpt")), bool(p.get("zero_fill", False))
        )
    if op.op_type == "convert_pt":
        return convert_partition_table_task(op.disk, str(p.get("target_pttype", "")))
    raise DiskEngineError(ERR_TOOL_FAILED, f"Unknown operation type: {op.op_type}")


def execute_queued_op(op: QueuedOp) -> str:
    """Single-op adapter preserving backwards compatibility for stateless callers."""
    return execute_staged_op(op, {})


class ScanWorker(QThread):
    """Background worker that checks root/sudo readiness and scans physical disks."""

    scanFinished = pyqtSignal(list, str)
    scanFailed = pyqtSignal(str)

    def __init__(
        self,
        scanner_fn: Callable[[], list] = scan_all_disks,
        sudo_check_fn: Callable[[], None] = check_sudo_ready,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._scanner_fn = scanner_fn
        self._sudo_check_fn = sudo_check_fn

    def run(self) -> None:
        priv_msg = ""
        try:
            self._sudo_check_fn()
        except DiskEngineError as exc:
            priv_msg = exc.message if exc.code == ERR_PRIVILEGE_REQUIRED else str(exc)
        try:
            disks = self._scanner_fn()
            if self._scanner_fn is scan_all_disks:
                read_disk_temps_fast(disks, timeout=1.5)
            self.scanFinished.emit(disks, priv_msg)
        except DiskEngineError as exc:
            self.scanFailed.emit(str(exc))
        except Exception as exc:
            self.scanFailed.emit(f"[{ERR_TOOL_FAILED}] Failed to scan disks: {exc}")


class QueueWorker(QThread):
    """Background worker executing staged ops sequentially with virtual ID resolution."""

    stepStarted = pyqtSignal(int, int, str)
    stepCancelAllowed = pyqtSignal(bool)
    logLine = pyqtSignal(str)
    stepFinished = pyqtSignal(int, object)
    queueFinished = pyqtSignal(list)

    def __init__(
        self,
        ops: list[QueuedOp],
        executor: Callable[[QueuedOp], str] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._ops = list(ops)
        self._custom_executor = executor
        self._cancel_requested = threading.Event()

    def request_cancel(self) -> None:
        """Request clean stop before starting the next queued step."""
        self._cancel_requested.set()

    def run(self) -> None:
        total = len(self._ops)
        results: list[OpResult] = []
        virt_map: dict[str, str] = {}
        stop_reason: str | None = None
        stopped_at: int | None = None

        for idx, op in enumerate(self._ops):
            if self._cancel_requested.is_set():
                stop_reason = "Cancelled by operator before execution"
                stopped_at = idx - 1
                break
            self.stepCancelAllowed.emit(op.op_type not in NON_CANCELLABLE_OPS)
            self.stepStarted.emit(idx + 1, total, op.desc)
            self.logLine.emit(f"[*] ({idx + 1}/{total}) {op.desc}")
            try:
                msg = (
                    self._custom_executor(op)
                    if self._custom_executor is not None
                    else execute_staged_op(op, virt_map)
                )
                res = OpResult(op_id=op.op_id, status="ok", message=msg, error_code=None)
                results.append(res)
                self.logLine.emit(f"[+] {msg}")
                self.stepFinished.emit(idx + 1, res)
            except DiskEngineError as exc:
                res = OpResult(
                    op_id=op.op_id, status="failed", message=exc.message, error_code=exc.code
                )
                results.append(res)
                self.logLine.emit(f"[!] Failed [{exc.code}]: {exc.message}")
                self.stepFinished.emit(idx + 1, res)
                stop_reason = "Cancelled because a previous operation failed"
                stopped_at = idx
                break
            except Exception as exc:
                res = OpResult(
                    op_id=op.op_id, status="failed", message=str(exc), error_code=ERR_TOOL_FAILED
                )
                results.append(res)
                self.logLine.emit(f"[!] Failed [{ERR_TOOL_FAILED}]: {exc}")
                self.stepFinished.emit(idx + 1, res)
                stop_reason = "Cancelled because a previous operation failed"
                stopped_at = idx
                break

        if stopped_at is not None and stop_reason:
            for rem in self._ops[stopped_at + 1 :]:
                cancel_res = OpResult(
                    op_id=rem.op_id, status="cancelled", message=stop_reason, error_code=None
                )
                results.append(cancel_res)
                self.logLine.emit(f"[-] Cancelled: {rem.desc}")

        self.queueFinished.emit(results)
