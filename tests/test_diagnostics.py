"""TDD tests for S.M.A.R.T. Health, Check Partition, Surface Test, and virtual QueueWorker."""

from __future__ import annotations

import json
import threading
from subprocess import CompletedProcess
from unittest.mock import patch

import pytest

from megaparted.core.errors import ERR_SYSTEM_DISK_LOCKED, DiskEngineError
from megaparted.core.models import QueuedOp, SurfaceTestProgress
from megaparted.core.ops_diagnostics import (
    check_filesystem_task,
    parse_smartctl_json,
    read_smart_health,
)
from megaparted.workers.task_worker import execute_staged_op


def test_parse_smartctl_json_nvme_and_sata() -> None:
    nvme_payload = json.dumps(
        {
            "model_name": "Samsung SSD 980",
            "serial_number": "S123456",
            "smart_status": {"passed": True},
            "temperature": {"current": 38},
            "power_on_time": {"hours": 1420},
            "nvme_smart_health_information_log": {
                "percentage_used": 4,
                "media_errors": 0,
                "available_spare": 100,
            },
        }
    )
    info = parse_smartctl_json("nvme0n1", nvme_payload)
    assert info.health_passed is True
    assert info.temperature_c == 38
    assert info.power_on_hours == 1420
    assert info.wear_percent == 4
    assert info.uncorrectable_sectors == 0
    assert "Good" in info.summary or "Healthy" in info.summary

    sata_payload = json.dumps(
        {
            "model_name": "WDC WD10EZEX",
            "serial_number": "WD-999",
            "smart_status": {"passed": False},
            "temperature": {"current": 45},
            "power_on_time": {"hours": 9800},
            "ata_smart_attributes": {
                "table": [
                    {"id": 5, "name": "Reallocated_Sector_Ct", "raw": {"value": 12}},
                    {"id": 197, "name": "Current_Pending_Sector", "raw": {"value": 3}},
                    {"id": 198, "name": "Offline_Uncorrectable", "raw": {"value": 1}},
                ]
            },
        }
    )
    sata = parse_smartctl_json("sda", sata_payload)
    assert sata.health_passed is False
    assert sata.reallocated_sectors == 12
    assert sata.pending_sectors == 3
    assert sata.uncorrectable_sectors == 1


def test_read_smart_health_allows_os_disk_read_only() -> None:
    sample = json.dumps(
        {"model_name": "NVMe OS", "serial_number": "OS1", "smart_status": {"passed": True}}
    )
    # Bitmask exit code 4 (SMART threshold warning) still yields valid JSON
    with (
        patch("megaparted.core.ops_diagnostics.check_sudo_ready"),
        patch(
            "megaparted.core.ops_diagnostics.subprocess.run",
            return_value=CompletedProcess(["smartctl"], 4, sample, ""),
        ),
    ):
        info = read_smart_health("nvme0n1")
        assert info.disk == "nvme0n1"
        assert info.health_passed is True


def test_check_filesystem_allows_readonly_on_os_but_blocks_repair_on_os() -> None:
    with (
        patch("megaparted.core.ops_diagnostics.check_sudo_ready"),
        patch(
            "megaparted.core.ops_diagnostics.subprocess.run",
            return_value=CompletedProcess(["e2fsck"], 0, "clean\n", ""),
        ),
    ):
        res = check_filesystem_task("nvme0n1p2", "ext4", repair=False)
        assert res.ok is True
        assert res.repaired is False

    with (
        patch("megaparted.core.ops_diagnostics.check_sudo_ready"),
        patch(
            "megaparted.core.ops_diagnostics.guard_not_system_device",
            side_effect=DiskEngineError(ERR_SYSTEM_DISK_LOCKED, "locked"),
        ),
    ):
        with pytest.raises(DiskEngineError) as exc:
            check_filesystem_task("nvme0n1p2", "ext4", repair=True)
        assert exc.value.code == ERR_SYSTEM_DISK_LOCKED


def test_execute_staged_op_resolves_virtual_ids_across_chain() -> None:
    virt_map: dict[str, str] = {}
    create_op = QueuedOp(
        op_id="1",
        op_type="create",
        disk="sdb",
        partition=None,
        desc="Create ext4",
        params={
            "virtual_id": "virt:sdb:1",
            "start_b": 1048576,
            "size_mb": 100,
            "fs_type": "ext4",
            "label": "NEW",
            "max_end_b": 200 * 1024 * 1024,
        },
    )
    label_op = QueuedOp(
        op_id="2",
        op_type="label",
        disk="sdb",
        partition="virt:sdb:1",
        desc="Label DATA",
        params={"fs_type": "ext4", "new_label": "DATA"},
    )
    flags_op = QueuedOp(
        op_id="3",
        op_type="flags",
        disk="sdb",
        partition="virt:sdb:1",
        desc="Flags boot",
        params={"flags": ["boot"]},
    )

    with (
        patch(
            "megaparted.workers.task_worker.create_partition_and_identify",
            return_value=("sdb2", "Created /dev/sdb2"),
        ),
        patch(
            "megaparted.workers.task_worker.change_label_task",
            return_value="Labeled /dev/sdb2",
        ) as mock_label,
        patch(
            "megaparted.workers.task_worker.set_partition_flags_task",
            return_value="Flags updated on /dev/sdb2",
        ) as mock_flags,
    ):
        execute_staged_op(create_op, virt_map)
        assert virt_map["virt:sdb:1"] == "sdb2"
        execute_staged_op(label_op, virt_map)
        execute_staged_op(flags_op, virt_map)

    mock_label.assert_called_once_with("sdb2", "ext4", "DATA")
    mock_flags.assert_called_once_with("sdb", "sdb2", ["boot"])


def test_surface_test_progress_cancel_event() -> None:
    from megaparted.core.ops_diagnostics import run_surface_test

    cancel = threading.Event()
    cancel.set()
    seen: list[SurfaceTestProgress] = []

    with (
        patch("megaparted.core.ops_diagnostics.check_sudo_ready"),
        patch(
            "megaparted.core.ops_diagnostics.subprocess.run",
            return_value=CompletedProcess(["lsblk"], 0, str(16 * 1024 * 1024), ""),
        ),
    ):
        res = run_surface_test("sdb", on_progress=seen.append, cancel_event=cancel)
        assert res.cancelled is True
        assert res.finished is True


def test_check_filesystem_btrfs_uses_force_and_mounted_ntfs_gives_clear_message() -> None:
    seen: list[list[str]] = []

    def fake_btrfs(argv: list[str], **_kw: object) -> CompletedProcess[str]:
        seen.append(list(argv))
        return CompletedProcess(argv, 0, "no errors found", "")

    with (
        patch("megaparted.core.ops_diagnostics.check_sudo_ready"),
        patch("megaparted.core.ops_diagnostics.subprocess.run", side_effect=fake_btrfs),
    ):
        res_b = check_filesystem_task("sdb1", "btrfs", repair=False)
        assert res_b.ok is True
        assert "--force" in seen[-1] and "--readonly" in seen[-1]

    with (
        patch("megaparted.core.ops_diagnostics.check_sudo_ready"),
        patch(
            "megaparted.core.ops_diagnostics.subprocess.run",
            return_value=CompletedProcess(
                ["ntfsfix"], 1, "Refusing to operate on read-write mounted device /dev/sdb2.", ""
            ),
        ),
    ):
        res_n = check_filesystem_task("sdb2", "ntfs", repair=False)
        assert res_n.ok is False
        assert "mounted read-write" in res_n.summary
