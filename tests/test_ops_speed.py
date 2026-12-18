"""TDD tests for Task 6: Disk Speed Test (Simple + Pro Mode) & Surface Test upgrade."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from megaparted.core.models import DiskInfo


def test_speed_benchmark_temp_cleanup_cancel_and_throughput(tmp_path: Path) -> None:
    from megaparted.core.ops_speed import PRO_MODE_SPECS, SpeedRowSpec, run_speed_benchmark

    assert len(PRO_MODE_SPECS) == 4
    spec = SpeedRowSpec("Seq 1MB Q1 T1", "seq", block_kb=256, queue_depth=1, size_mb=2)
    res = run_speed_benchmark(tmp_path, spec)
    assert res.cancelled is False
    assert res.write_mbs > 0.0
    assert res.read_mbs > 0.0
    # Temp benchmark file MUST always be deleted
    assert list(tmp_path.glob(".megaparted-speedtest-*")) == []

    # Random 4K benchmark works and cleans up
    rspec = SpeedRowSpec("Rand 4KB Q1 T1", "rand", block_kb=4, queue_depth=1, size_mb=1)
    rres = run_speed_benchmark(tmp_path, rspec)
    assert rres.write_mbs > 0.0 and rres.read_mbs > 0.0
    assert list(tmp_path.glob(".megaparted-speedtest-*")) == []

    # Cancelled run cleans up temp file cleanly
    ev = threading.Event()
    ev.set()
    cres = run_speed_benchmark(tmp_path, spec, cancel_ev=ev)
    assert cres.cancelled is True
    assert list(tmp_path.glob(".megaparted-speedtest-*")) == []


@pytest.mark.usefixtures("qt_app")
def test_speed_dialog_simple_pro_toggle_and_surface_quick_check() -> None:
    from megaparted.ui.dialogs_diag import SurfaceTestDialog
    from megaparted.ui.dialogs_speed import DiskSpeedTestDialog

    d = DiskInfo("sdb", "/dev/sdb", 500 * 1024 * 1024, "500,0 MB", model="Test SSD", pttype="gpt")
    sdlg = DiskSpeedTestDialog([d])
    assert sdlg.stack.currentIndex() == 0
    sdlg.set_mode("pro")
    assert sdlg.stack.currentIndex() == 1
    assert len(sdlg.pro_rows) == 4
    sdlg.set_mode("simple")
    assert sdlg.stack.currentIndex() == 0
    assert len(sdlg.speed_segments) == 5
    sdlg.close()

    surf = SurfaceTestDialog(d)
    assert surf.chk_quick is not None
    assert surf.lbl_bad_count is not None
    assert surf.lbl_elapsed is not None
    surf.close()
