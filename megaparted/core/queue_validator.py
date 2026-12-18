"""Deterministic queue conflict validator to prevent stale-geometry corruption."""

from __future__ import annotations

from megaparted.core.errors import ERR_QUEUE_CONFLICT, DiskEngineError
from megaparted.core.models import QueuedOp

GEOMETRY_OPS: frozenset[str] = frozenset({"create", "delete", "resize"})


def validate_enqueue(existing_ops: list[QueuedOp], new_op: QueuedOp) -> None:
    """Validate new_op against queued operations; raise ERR_QUEUE_CONFLICT on conflict."""
    for op in existing_ops:
        if op.disk != new_op.disk:
            continue

        if op.op_type == "wipe_init" or new_op.op_type == "wipe_init":
            raise DiskEngineError(
                ERR_QUEUE_CONFLICT,
                f"Konflik antrean: Wipe & Inisialisasi pada /dev/{new_op.disk} "
                "tidak dapat digabung dengan operasi lain pada disk yang sama.",
            )

        if op.op_type in GEOMETRY_OPS and new_op.op_type in GEOMETRY_OPS:
            raise DiskEngineError(
                ERR_QUEUE_CONFLICT,
                f"Konflik geometri pada /dev/{new_op.disk}: selesaikan atau hapus operasi "
                f"{op.op_type} sebelum menambahkan {new_op.op_type} pada disk yang sama.",
            )

        if op.partition and op.partition == new_op.partition:
            if op.op_type == "delete" or new_op.op_type == "delete":
                raise DiskEngineError(
                    ERR_QUEUE_CONFLICT,
                    f"Konflik antrean: /dev/{new_op.partition} sudah dijadwalkan untuk dihapus.",
                )
            if op.op_type == new_op.op_type:
                raise DiskEngineError(
                    ERR_QUEUE_CONFLICT,
                    f"Operasi {new_op.op_type} pada /dev/{new_op.partition} sudah ada di antrean.",
                )
            if {op.op_type, new_op.op_type} == {"format", "resize"}:
                raise DiskEngineError(
                    ERR_QUEUE_CONFLICT,
                    f"Konflik antrean: tidak dapat menggabungkan format dan resize "
                    f"pada /dev/{new_op.partition} sekaligus.",
                )
