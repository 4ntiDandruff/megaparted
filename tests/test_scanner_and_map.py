"""TDD tests for Task 3: temp probe, DiskInfo metadata, 7-column table & 3-state Disk Map."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from megaparted.core.models import DiskInfo, PartitionInfo


def test_temp_pill_and_3state_usage_bar_colors() -> None:
    from megaparted.ui.disk_map import temp_pill_color
    from megaparted.ui.palette import PALETTE
    from megaparted.ui.partition_bar import usage_bar_color

    assert temp_pill_color(None) == ("", "")
    assert temp_pill_color(43)[0] == PALETTE["temp_pill_normal"]
    assert temp_pill_color(50)[0] == PALETTE["temp_pill_warn"]
    assert temp_pill_color(59)[0] == PALETTE["temp_pill_warn"]
    assert temp_pill_color(60)[0] == PALETTE["temp_pill_hot"]

    assert usage_bar_color(0.40, is_selected=False, is_unallocated=False) == PALETTE["bar_normal"]
    assert usage_bar_color(0.40, is_selected=True, is_unallocated=False) == PALETTE["bar_selected"]
    assert usage_bar_color(0.92, is_selected=False, is_unallocated=False) == PALETTE["bar_critical"]
    assert usage_bar_color(0.95, is_selected=True, is_unallocated=False) == PALETTE["bar_critical"]
    assert usage_bar_color(None, is_selected=False, is_unallocated=True) == PALETTE["fs_unalloc"]


def test_diskinfo_extended_fields_and_read_disk_temps_fast(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core.scanner import read_disk_temps_fast

    d_hw = DiskInfo(
        name="nvme0n1", path="/dev/nvme0n1", size=10**9, size_human="1,0 GB",
        bus_type="NVME", firmware="FXW7", is_ssd=True,
    )
    d_sm = DiskInfo(name="sda", path="/dev/sda", size=10**9, size_human="1,0 GB")
    d_loop = DiskInfo(name="loop0", path="/dev/loop0", size=10**8, size_human="100,0 MB")

    # Fake sysfs hwmon for nvme0n1 (43000 millidegrees = 43 C)
    hw_dir = tmp_path / "nvme0n1" / "device" / "hwmon" / "hwmon0"
    hw_dir.mkdir(parents=True)
    (hw_dir / "temp1_input").write_text("43000\n", encoding="utf-8")

    # Fake smartctl JSON for sda (52 C)
    def fake_run(cmd, **_kw):
        assert "smartctl" in cmd
        return subprocess.CompletedProcess(
            cmd, 0, stdout=json.dumps({"temperature": {"current": 52}}), stderr=""
        )

    monkeypatch.setattr("megaparted.core.temp_probe.SYS_BLOCK_ROOT", tmp_path)
    monkeypatch.setattr("megaparted.core.temp_probe.subprocess.run", fake_run)

    temps = read_disk_temps_fast([d_hw, d_sm, d_loop], timeout=1.0)
    assert temps["nvme0n1"] == 43
    assert temps["sda"] == 52
    assert temps["loop0"] is None
    assert d_hw.temp_c == 43
    assert d_sm.temp_c == 52

    # Timeout/OSError fails soft to None without raising
    def boom(_cmd, **_kw):
        raise subprocess.TimeoutExpired(["smartctl"], 1.0)

    monkeypatch.setattr("megaparted.core.temp_probe.subprocess.run", boom)
    d_fail = DiskInfo(name="sdb", path="/dev/sdb", size=10**9, size_human="1,0 GB")
    res = read_disk_temps_fast([d_fail], timeout=0.5)
    assert res["sdb"] is None
    assert d_fail.temp_c is None


@pytest.mark.usefixtures("qt_app")
def test_volume_table_7_columns_toggle_and_disk_map_temp_pill() -> None:
    from megaparted.ui.disk_map import StackedDiskMapWidget
    from megaparted.ui.volume_table import VolumeTableWidget

    mib = 1024 * 1024
    p1 = PartitionInfo(
        name="sda1", disk="sda", is_unallocated=False,
        start_b=1 * mib, end_b=501 * mib - 1, size=500 * mib, size_human="500,0 MB",
        fstype="ntfs", label="SYSTEM", mountpoints=[], flags=["boot"], fs_used=460 * mib,
    )
    d_hot = DiskInfo(
        name="sda", path="/dev/sda", size=1000 * mib, size_human="1,0 GB",
        model="Crucial MX500", pttype="gpt", tran="sata", is_ssd=True, temp_c=43, layout=[p1],
    )
    d_notemp = DiskInfo(
        name="sdb", path="/dev/sdb", size=1000 * mib, size_human="1,0 GB",
        model="Generic USB", pttype="dos", tran="usb", is_usb=True, temp_c=None, layout=[],
    )

    vt = VolumeTableWidget()
    assert vt.tree.columnCount() == 7
    hdr = vt.tree.headerItem()
    assert hdr is not None
    assert [hdr.text(i) for i in range(7)] == [
        "Name", "Type", "Capacity", "Used Space", "Flag", "Status", "Alignment"
    ]
    vt.set_disks([d_hot, d_notemp])
    assert vt.tree.topLevelItemCount() == 2
    assert vt.btn_columns is not None
    vt.toggle_column(6, False)
    assert vt.tree.isColumnHidden(6) is True
    vt.toggle_column(6, True)
    assert vt.tree.isColumnHidden(6) is False
    vt.close()

    dm = StackedDiskMapWidget()
    dm.set_disks([d_hot, d_notemp])
    assert dm._headers["sda"].lbl_temp.isHidden() is False
    assert "43" in dm._headers["sda"].lbl_temp.text()
    assert dm._headers["sdb"].lbl_temp.isHidden() is True
    dm.close()
