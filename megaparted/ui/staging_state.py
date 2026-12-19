"""Pure state controller for AOMEI virtual staging, Undo/Redo/Discard, and single-op removal."""

from __future__ import annotations

from megaparted.core.errors import DiskEngineError
from megaparted.core.models import DiskInfo, QueuedOp
from megaparted.core.virtual_engine import simulate_layout, validate_staged_op


class StagingController:
    """Manages real disks, staged pending ops, simulated layout, and Undo/Redo history."""

    def __init__(self) -> None:
        self.real_disks: list[DiskInfo] = []
        self.sim_disks: list[DiskInfo] = []
        self.pending_ops: list[QueuedOp] = []
        self._undo_stack: list[list[QueuedOp]] = []
        self._redo_stack: list[list[QueuedOp]] = []
        self._last_removed: tuple[int, QueuedOp] | None = None

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def set_real_disks(self, disks: list[DiskInfo]) -> None:
        """Replace underlying hardware snapshot and recompute simulated view."""
        self.real_disks = list(disks)
        self.recompute()

    def recompute(self) -> None:
        """Re-apply pending ops onto real_disks; clear stale queue if hardware diverged."""
        try:
            self.sim_disks = simulate_layout(self.real_disks, self.pending_ops)
        except DiskEngineError:
            self.pending_ops.clear()
            self.sim_disks = list(self.real_disks)

    def enqueue(self, op: QueuedOp) -> None:
        """Validate op on current staged layout and push onto Undo history."""
        sim = validate_staged_op(self.real_disks, self.pending_ops, op)
        self._undo_stack.append(list(self.pending_ops))
        self._redo_stack.clear()
        self.pending_ops.append(op)
        self._last_removed = None
        self.sim_disks = sim

    def enqueue_many(self, ops: list[QueuedOp]) -> None:
        """Atomically validate and stage a batch of ops as a single Undo snapshot."""
        if not ops:
            return
        candidate = list(self.pending_ops)
        sim = self.sim_disks
        for op in ops:
            sim = validate_staged_op(self.real_disks, candidate, op)
            candidate.append(op)
        self._undo_stack.append(list(self.pending_ops))
        self._redo_stack.clear()
        self.pending_ops = candidate
        self._last_removed = None
        self.sim_disks = sim

    def undo(self) -> bool:
        """Step back one staging state in Undo history."""
        if not self._undo_stack:
            return False
        self._redo_stack.append(list(self.pending_ops))
        self.pending_ops = self._undo_stack.pop()
        self._last_removed = None
        self.recompute()
        return True

    def redo(self) -> bool:
        """Step forward one staging state in Redo history."""
        if not self._redo_stack:
            return False
        self._undo_stack.append(list(self.pending_ops))
        self.pending_ops = self._redo_stack.pop()
        self._last_removed = None
        self.recompute()
        return True

    def discard_all(self) -> bool:
        """Clear all staged pending operations while preserving Undo recovery."""
        if not self.pending_ops:
            return False
        self._undo_stack.append(list(self.pending_ops))
        self._redo_stack.clear()
        self.pending_ops.clear()
        self._last_removed = None
        self.recompute()
        return True

    def remove_op(self, op_id: str) -> QueuedOp | None:
        """Remove a single op if later staged ops do not depend on it."""
        idx = next((i for i, o in enumerate(self.pending_ops) if o.op_id == op_id), -1)
        if idx < 0:
            return None
        candidate = self.pending_ops[:idx] + self.pending_ops[idx + 1 :]
        sim = simulate_layout(self.real_disks, candidate)
        self._undo_stack.append(list(self.pending_ops))
        self._redo_stack.clear()
        removed = self.pending_ops.pop(idx)
        self._last_removed = (idx, removed)
        self.sim_disks = sim
        return removed

    def undo_remove(self) -> bool:
        """Restore the most recently removed single pending op at its original index."""
        if self._last_removed is None:
            return False
        idx, op = self._last_removed
        candidate = list(self.pending_ops)
        candidate.insert(min(idx, len(candidate)), op)
        sim = simulate_layout(self.real_disks, candidate)
        self.pending_ops = candidate
        self._last_removed = None
        self.sim_disks = sim
        return True

    def clear_after_apply(self) -> None:
        """Reset pending queue and history stacks after physical Apply completes."""
        self.pending_ops.clear()
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._last_removed = None
