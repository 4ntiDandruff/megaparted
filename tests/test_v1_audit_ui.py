"""UI regression tests for v1.0.0 deep functional audit bugfixes."""

from __future__ import annotations

import pytest

from megaparted.core.models import DiskInfo, format_temp
from megaparted.core.tool_caps import ToolCapabilities
from tests.test_v1_audit_core import sample_audit_disk


@pytest.mark.usefixtures("qt_app")
def test_ui_audit_sync_temp_tabs_icons_validation_and_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from megaparted.ui.action_sidebar import ActionSidebar
    from megaparted.ui.dialog_surface import SurfaceTestDialog
    from megaparted.ui.dialogs_adjust import OneClickAdjustDialog
    from megaparted.ui.dialogs_analyzer import DiskSpaceAnalyzerDialog
    from megaparted.ui.dialogs_backup import CloneSettingsDialog
    from megaparted.ui.dialogs_boot_repair import DataRecoveryDialog, _PhotoRecWorker
    from megaparted.ui.dialogs_freeup import DuplicateFinderDialog, LargeFilesDialog
    from megaparted.ui.dialogs_quick import QuickPartitionDialog
    from megaparted.ui.dialogs_windows import WindowsToolsDialog
    from megaparted.ui.icons import _SVG_PATHS
    from megaparted.ui.main_window import MainWindow
    from megaparted.ui.tools_router import route_wave2_action

    assert format_temp(40, "C") == "40°C"
    assert format_temp(40, "Fahrenheit (F)") == "104°F"
    assert format_temp(None, "F") == "-"

    disk = sample_audit_disk()
    win = MainWindow(auto_scan=False)
    win.load_disks([disk])
    win.prefs["temp_unit"] = "Fahrenheit (F)"
    win._sync_all_views()
    assert win.disk_map._headers["sdb"].lbl_temp.text() == "104°F"
    assert "104°F" in win.volume_table.tree.topLevelItem(0).text(5)
    win.close()

    qd = QuickPartitionDialog(disk)
    qd.set_partition_count(2)
    spin0, _, _, lock0 = qd._row_widgets[0]
    spin1, _, _, _ = qd._row_widgets[1]
    spin0.setValue(300)
    assert lock0.text() == "Locked"
    assert spin1.value() == qd.current_items()[1].size_mb
    qd.close()

    ad = OneClickAdjustDialog(disk, disk.layout[0])
    ad.combo_donor.setCurrentIndex(1)
    assert ad.strip._donor_name == "sdb3"
    ad.close()

    assert "chevron_up" in _SVG_PATHS
    wt = WindowsToolsDialog([disk], ToolCapabilities(), initial_tab=2)
    assert wt.tabs.currentIndex() == 2
    wt.close()

    small_tgt = DiskInfo("sdc", "/dev/sdc", 100 * 1024 * 1024, "100,0 MB")
    cs = CloneSettingsDialog(disk, small_tgt)
    cs.rad_same.setChecked(True)
    assert not cs.lbl_err.isHidden() and bool(cs.lbl_err.text())
    cs.close()

    captured_max: list[int | None] = []

    class _FakeWorker:
        progressUpdated = type("_Sig", (), {"connect": lambda *_a: None})()
        testFailed = type("_Sig", (), {"connect": lambda *_a: None})()

        def __init__(self, _d: str, max_blocks: int | None = None, **_kw) -> None:
            captured_max.append(max_blocks)

        def start(self) -> None:
            pass

        def isRunning(self) -> bool:
            return False

    monkeypatch.setattr("megaparted.ui.dialog_surface.SurfaceTestWorker", _FakeWorker)
    sd = SurfaceTestDialog(disk)
    sd.chk_quick.setChecked(True)
    sd._start_scan()
    assert captured_max and captured_max[0] is not None and captured_max[0] > 0
    sd.close()

    dr = DataRecoveryDialog([disk])
    assert _PhotoRecWorker is not None and hasattr(dr, "_cleanup_before_close")
    dr.close()

    an = DiskSpaceAnalyzerDialog("/nonexistent-audit-path-xyz")
    an.run_scan()
    assert "not found" in an.lbl_status.text().lower()
    an.close()
    dp = DuplicateFinderDialog("/nonexistent-audit-path-xyz")
    dp._scan()
    assert "not found" in dp.lbl_info.text().lower()
    dp.close()
    lf = LargeFilesDialog("/nonexistent-audit-path-xyz")
    lf._scan()
    assert "not found" in lf.lbl_info.text().lower()
    lf.close()

    sb = ActionSidebar()
    sb.set_context(disk, disk.layout[0], True, False, ToolCapabilities())
    assert sb.get_action_button("advanced") is not None
    sb.close()

    os_win = MainWindow(auto_scan=False)
    os_win.load_disks([sample_audit_disk(is_system=True)])
    assert route_wave2_action(os_win, "wipe_disk") is True
    assert not os_win.banners.lbl_notice.isHidden()
    os_win.close()
