"""TDD tests for Disk Clone & Partition Clone (ddrescue + partclone) with OS-disk guard."""

from __future__ import annotations

import threading
from subprocess import CompletedProcess
from unittest.mock import patch

import pytest

from megaparted.core.errors import (
    ERR_INVALID_DEVICE,
    ERR_OUT_OF_BOUNDS,
    ERR_SYSTEM_DISK_LOCKED,
    DiskEngineError,
)
from megaparted.core.ops_clone import (
    CloneProgress,
    clone_disk_task,
    clone_partition_task,
    parse_ddrescue_chunk,
    parse_partclone_line,
)


def test_parse_ddrescue_and_partclone_progress() -> None:
    dd_text = (
        "     opos:  125763 kB, non-scraped:        0 B,   average rate:    125 MB/s\n"
        "  rescued:  125829 kB,   bad areas:          2,       run time:         12s\n"
        "pct rescued:   64.50%, read errors:          4, remaining time:          8s\n"
    )
    pct, speed, rescued, bad = parse_ddrescue_chunk(dd_text)
    assert pct == pytest.approx(64.5)
    assert speed == pytest.approx(125.0)
    assert rescued == "125829 kB"
    assert bad == 2

    pc_line = "Elapsed: 00:00:05, Remaining: 00:00:02, Completed:  72.50%, Rate: 600.00MB/min,"
    p_pct, p_speed = parse_partclone_line(pc_line)
    assert p_pct == pytest.approx(72.5)
    assert p_speed == pytest.approx(10.0)


def test_clone_disk_blocks_os_target_same_disk_and_small_target() -> None:
    snaps: list[CloneProgress] = []
    with (
        patch("megaparted.core.ops_clone.check_sudo_ready"),
        patch(
            "megaparted.core.ops_clone.guard_not_system_device",
            side_effect=DiskEngineError(ERR_SYSTEM_DISK_LOCKED, "locked"),
        ),
    ):
        with pytest.raises(DiskEngineError) as exc_os:
            clone_disk_task("sdb", "nvme0n1", snaps.append, threading.Event())
        assert exc_os.value.code == ERR_SYSTEM_DISK_LOCKED

    with (
        patch("megaparted.core.ops_clone.check_sudo_ready"),
        patch("megaparted.core.ops_clone.guard_not_system_device"),
    ):
        with pytest.raises(DiskEngineError) as exc_same:
            clone_disk_task("sdb", "sdb", snaps.append, threading.Event())
        assert exc_same.value.code == ERR_INVALID_DEVICE

    def fake_sizes(argv: list[str], **_kw: object) -> CompletedProcess[str]:
        if "/dev/nvme0n1" in argv:
            return CompletedProcess(argv, 0, str(500 * 1024 * 1024), "")
        return CompletedProcess(argv, 0, str(200 * 1024 * 1024), "")

    with (
        patch("megaparted.core.ops_clone.check_sudo_ready"),
        patch("megaparted.core.ops_clone.guard_not_system_device"),
        patch("megaparted.core.ops_clone.subprocess.run", side_effect=fake_sizes),
    ):
        with pytest.raises(DiskEngineError) as exc_small:
            clone_disk_task("nvme0n1", "sdb", snaps.append, threading.Event())
        assert exc_small.value.code == ERR_OUT_OF_BOUNDS


def test_clone_partition_blocks_os_target_and_handles_cancel() -> None:
    snaps: list[CloneProgress] = []
    with (
        patch("megaparted.core.ops_clone.check_sudo_ready"),
        patch(
            "megaparted.core.ops_clone.guard_not_system_device",
            side_effect=DiskEngineError(ERR_SYSTEM_DISK_LOCKED, "locked"),
        ),
    ):
        with pytest.raises(DiskEngineError) as exc:
            clone_partition_task(
                "sdb1", "nvme0n1", "nvme0n1p2", "smart", snaps.append, threading.Event()
            )
        assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    cancel = threading.Event()
    cancel.set()
    with (
        patch("megaparted.core.ops_clone.check_sudo_ready"),
        patch("megaparted.core.ops_clone.guard_not_system_device"),
        patch(
            "megaparted.core.ops_clone.subprocess.run",
            return_value=CompletedProcess([], 0, str(100 * 1024 * 1024), ""),
        ),
    ):
        res = clone_disk_task("nvme0n1", "sdb", snaps.append, cancel)
        assert res.cancelled is True
        assert res.finished is True
