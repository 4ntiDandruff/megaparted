"""Headless PyQt6 smoke tests for AOMEI Light Matte 3-zone UI, context actions, and dialogs."""

from __future__ import annotations

import pytest

from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp, ResizeBounds
from megaparted.ui.context_menu import build_context_menu, compute_actions
from megaparted.ui.dialogs_base import ConfirmApplyDialog, PropertiesDialog
from megaparted.ui.dialogs_merge import AllocateDialog, MergeDialog
from megaparted.ui.dialogs_ops import (
    ConvertPtDialog,
    FlagsDialog,
    FormatDialog,
    LabelDialog,
    WipeInitDialog,
)
from megaparted.ui.dialogs_size import CreateDialog, ResizeMoveDialog, SplitDialog
from megaparted.ui.icons import _SVG_PATHS, render_svg_pixmap
from megaparted.ui.main_window import MainWindow
from megaparted.ui.theme import PALETTE, build_stylesheet

MIB = 1024 * 1024


def _sample_disks() -> list[DiskInfo]:
    os_p1 = PartitionInfo(
        name="nvme0n1p1", disk="nvme0n1", is_unallocated=False,
        start_b=1 * MIB, end_b=513 * MIB - 1, size=512 * MIB, size_human="512.0 MB",
        fstype="vfat", label="EFI", mountpoints=["/boot/efi"], is_system=True,
        flags=["boot", "esp"],
    )
    os_p2 = PartitionInfo(
        name="nvme0n1p2", disk="nvme0n1", is_unallocated=False,
        start_b=513 * MIB, end_b=200 * 1024 * MIB - 1, size=199 * 1024 * MIB,
        size_human="199.0 GB", fstype="ext4", label="ROOT", mountpoints=["/"],
        is_system=True, fs_used=40 * 1024 * MIB,
    )
    os_disk = DiskInfo(
        name="nvme0n1", path="/dev/nvme0n1", size=200 * 1024 * MIB, size_human="200.0 GB",
        model="Samsung NVMe", pttype="gpt", is_system=True, layout=[os_p1, os_p2],
    )

    u_p1 = PartitionInfo(
        name="sdb1", disk="sdb", is_unallocated=False,
        start_b=1 * MIB, end_b=401 * MIB - 1, size=400 * MIB, size_human="400.0 MB",
        fstype="ext4", label="WORK", fs_used=60 * MIB,
        max_resize_bytes=999 * MIB, right_free_end_b=1000 * MIB - 1,
    )
    u_gap = PartitionInfo(
        name="Unallocated", disk="sdb", is_unallocated=True,
        start_b=401 * MIB, end_b=1000 * MIB - 1, size=599 * MIB, size_human="599.0 MB",
        label="Unallocated",
    )
    usb_disk = DiskInfo(
        name="sdb", path="/dev/sdb", size=1000 * MIB, size_human="1000.0 MB",
        model="SanDisk USB", pttype="gpt", is_usb=True, layout=[u_p1, u_gap],
    )
    return [os_disk, usb_disk]


@pytest.mark.usefixtures("qt_app")
def test_theme_light_matte_borderless_and_solid_icons() -> None:
    qss = build_stylesheet()
    assert PALETTE["bg_canvas"] == "#E8EEF5"
    assert PALETTE["bg_panel"] == "#FFFFFF"
    assert "box-shadow" not in qss.lower()
    assert "backdrop-filter" not in qss.lower()

    from megaparted.ui.icons import app_icon, render_app_logo
    assert not render_app_logo(34).isNull()
    assert not app_icon().isNull()
    for key in _SVG_PATHS:
        pm = render_svg_pixmap(key, PALETTE["accent"], 18)
        assert not pm.isNull()
        assert pm.width() == 18


@pytest.mark.usefixtures("qt_app")
def test_main_window_aomei_3zone_os_readonly_and_virtual_staging() -> None:
    disks = _sample_disks()
    win = MainWindow(auto_scan=False)
    win.load_disks(disks)

    # All disks displayed simultaneously in Volume Table and Stacked Disk Map
    assert win.volume_table.tree.topLevelItemCount() == 2
    assert set(win.disk_map._headers.keys()) == {"nvme0n1", "sdb"}

    # Select OS Disk: write ops locked, Read-Only SMART/Surface/Properties ALLOWED
    win._on_selection_changed("nvme0n1", None)
    assert win.sidebar.get_action_button("wipe_init").isEnabled() is False  # type: ignore[union-attr]
    assert win.sidebar.get_action_button("convert_pt").isEnabled() is False  # type: ignore[union-attr]
    assert win.sidebar.get_action_button("smart_health").isEnabled() is True  # type: ignore[union-attr]
    assert win.sidebar.get_action_button("surface_test").isEnabled() is True  # type: ignore[union-attr]
    assert win.sidebar.get_action_button("properties").isEnabled() is True  # type: ignore[union-attr]

    # Select USB Partition: Resize/Move, Split, Merge, Format, Label, Flags, Delete enabled
    usb_p1 = disks[1].layout[0]
    win._on_selection_changed("sdb", usb_p1)
    assert win.sidebar.get_action_button("resize_move").isEnabled() is True  # type: ignore[union-attr]
    assert win.sidebar.get_action_button("split").isEnabled() is True  # type: ignore[union-attr]
    assert win.sidebar.get_action_button("format").isEnabled() is True  # type: ignore[union-attr]

    # Context menu builds cleanly
    menu = build_context_menu(win, disks[1], usb_p1, True, False, lambda _k: None)
    assert len(menu.actions()) >= 8

    # Virtual staging updates simulated disks immediately + Undo/Redo/Discard work
    op_del = QueuedOp("1", "delete", "sdb", "sdb1", "Delete sdb1", {})
    op_cr = QueuedOp(
        "2", "create", "sdb", None, "Create EXT4 (300 MB)",
        {
            "virtual_id": "virt:sdb:1", "start_b": 1 * MIB, "size_mb": 300,
            "fs_type": "ext4", "label": "STAGED", "max_end_b": 1000 * MIB - 1,
        },
    )
    assert win.enqueue_op(op_del) is True
    assert win.enqueue_op(op_cr) is True
    assert len(win.staging.pending_ops) == 2
    assert "Apply (2)" in win.toolbar.btn_apply.text()
    sim_sdb = next(d for d in win.staging.sim_disks if d.name == "sdb")
    assert any(s.label == "STAGED" and s.is_virtual for s in sim_sdb.layout)

    win.undo_staging()
    assert len(win.staging.pending_ops) == 1
    win.redo_staging()
    assert len(win.staging.pending_ops) == 2
    win.discard_staging()
    assert len(win.staging.pending_ops) == 0

    # Privilege warning displays pkexec relaunch button
    win.load_disks(disks, priv_msg="Root privilege required")
    assert win.banners.priv_banner.isHidden() is False
    assert win.banners.btn_pkexec.isHidden() is False
    win.close()


@pytest.mark.usefixtures("qt_app")
def test_all_v03_dialogs_construct_cleanly() -> None:
    disks = _sample_disks()
    usb = disks[1]
    part = usb.layout[0]
    gap = usb.layout[1]
    bounds = ResizeBounds(
        True, "ext4", part.size, part.fs_used, 80 * MIB, 999 * MIB, 400, 80, 999, True
    )

    dlgs = [
        ConfirmApplyDialog([QueuedOp("1", "label", "sdb", "sdb1", "Label", {})]),
        PropertiesDialog(usb, None),
        PropertiesDialog(usb, part),
        WipeInitDialog(usb),
        FormatDialog(part),
        LabelDialog(part),
        FlagsDialog(part),
        ConvertPtDialog(usb),
        ResizeMoveDialog(part, bounds),
        CreateDialog(gap),
        SplitDialog(part, bounds),
        MergeDialog(usb, part),
        AllocateDialog(usb, part),
    ]
    for dlg in dlgs:
        assert dlg.windowTitle()
        dlg.close()

    title, specs = compute_actions(usb, gap, True, False)
    assert title == "UNALLOCATED SPACE"
    assert any(s.key == "create" and s.enabled for s in specs)


@pytest.mark.usefixtures("qt_app")
def test_v04_dialogs_and_dynamic_tool_capabilities_gating() -> None:
    from megaparted.core.tool_caps import ToolCapabilities
    from megaparted.ui.dialogs_clone import CloneDiskDialog, ClonePartitionDialog
    from megaparted.ui.dialogs_recovery import PartitionRecoveryDialog
    from megaparted.ui.dialogs_windows import WindowsToolsDialog

    disks = _sample_disks()
    full_caps = ToolCapabilities(
        ddrescue=True,
        partclone_bins=(("ext4", "/usr/sbin/partclone.ext4"),),
        testdisk=True,
        efibootmgr=False,
        chntpw=True,
        dislocker=True,
    )
    empty_caps = ToolCapabilities()

    win = MainWindow(auto_scan=False)
    win.caps = empty_caps
    win.load_disks(disks)
    win._on_selection_changed("nvme0n1", None)
    assert win.toolbar.btn_clone.isEnabled() is False
    assert win.toolbar.btn_recover.isEnabled() is False
    assert win.toolbar.btn_wintools.isEnabled() is False
    assert win.sidebar.get_action_button("clone_disk").isEnabled() is False  # type: ignore[union-attr]

    # When tools present, OS disk allows Clone Disk as Source (read-only) while locking Wipe
    win.caps = full_caps
    win._on_selection_changed("nvme0n1", None)
    assert win.sidebar.get_action_button("clone_disk").isEnabled() is True  # type: ignore[union-attr]
    assert win.sidebar.get_action_button("wipe_init").isEnabled() is False  # type: ignore[union-attr]
    win.close()

    usb = disks[1]
    usb_p1 = usb.layout[0]
    for dlg in (
        CloneDiskDialog(disks[0], disks),
        ClonePartitionDialog(usb_p1, disks, full_caps),
        PartitionRecoveryDialog(usb),
        WindowsToolsDialog(disks, full_caps),
    ):
        assert dlg.windowTitle()
        dlg.close()


@pytest.mark.usefixtures("qt_app")
def test_ui_polish_draggable_resize_status_bar_and_smart_cards() -> None:
    from megaparted.core.models import ResizeBounds, SmartHealthInfo
    from megaparted.ui.dialogs_diag import SmartHealthDialog
    from megaparted.ui.dialogs_size import ResizeMoveDialog

    disks = _sample_disks()
    usb_p1 = disks[1].layout[0]
    bounds = ResizeBounds(
        supported=True, fstype="ext4", curr_bytes=500 * MIB,
        min_bytes=200 * MIB, max_bytes=999 * MIB, curr_mb=500, min_mb=200, max_mb=999,
        can_shrink=True, used_bytes=100 * MIB,
    )
    dlg = ResizeMoveDialog(usb_p1, bounds)
    # Simulate interactive bar drag emitting (before_mb=150, size_mb=400)
    from megaparted.ui.unit_controls import snap_drag_mb

    # Zone < 1024 MB defaults automatically to MB mode
    assert dlg.unit_toggle.unit == "MB"
    dlg._preview.rangeChanged.emit(150, 400)
    assert dlg.spin_before.mb_value() == 150
    assert dlg.spin_size.mb_value() == 400
    assert dlg.spin_after.mb_value() == dlg._total_zone_mb - 550
    # Switch to GB mode (binary 1024) and verify dot-thousands + comma-decimal + zero MiB drift
    dlg.spin_size.set_mb_range(100, 3_000_000)
    dlg.spin_size.set_mb_value(1_536_000)
    assert dlg.spin_size.text() == "1.536.000 MB"
    dlg.unit_toggle.set_unit("GB")
    assert dlg.spin_size.text() == "1.500,00 GB"
    assert dlg.spin_size.mb_value() == 1_536_000
    dlg.unit_toggle.set_unit("MB")
    assert dlg.spin_size.mb_value() == 1_536_000
    dlg.close()

    # Verify GB drag snapping (0.5 GB step <500 GB, 1 GB step >=500 GB, exact endpoints)
    assert snap_drag_mb(1024 * 10 + 180, 1024 * 100, "GB", 0, 1024 * 100) == 1024 * 10
    assert snap_drag_mb(1024 * 10 + 400, 1024 * 100, "GB", 0, 1024 * 100) == 1024 * 10 + 512
    assert snap_drag_mb(1024 * 10 + 700, 1024 * 600, "GB", 0, 1024 * 600) == 1024 * 11
    assert snap_drag_mb(1234, 1024 * 100, "MB", 0, 1024 * 100) == 1234

    from megaparted.ui.dialogs_size import CreateDialog, SplitDialog
    cdlg = CreateDialog(disks[1].layout[1])
    cdlg.preview.rangeChanged.emit(0, 250)
    assert cdlg.spin_mb.mb_value() == 250
    cdlg.close()

    sp_dlg = SplitDialog(usb_p1, bounds)
    sp_dlg.split_bar.splitChanged.emit(320)
    assert sp_dlg.spin_keep.mb_value() == 320
    assert sp_dlg.card_keep.lbl_val.text() == "320 MB"
    sp_dlg.close()

    # Verify BottomStatusBar & Sidebar Target Card / Inline Queue Footer
    win = MainWindow(auto_scan=False)
    win.load_disks(disks)
    win._on_selection_changed("sdb", usb_p1)
    assert "/dev/sdb1" in win.status_bar.lbl_left.text()
    assert "4K Aligned" in win.status_bar.lbl_left.text()
    assert "Root Ready" in win.status_bar.lbl_right.text()
    assert win.sidebar.lbl_target.text() == "/dev/sdb1"
    assert win.sidebar._q_footer.isHidden() is True

    op = QueuedOp("1", "label", "sdb", "sdb1", "Label sdb1 -> WORK", {"label": "WORK"})
    assert win.enqueue_op(op) is True
    assert win.sidebar._q_footer.isHidden() is False
    assert "Apply (1)" in win.sidebar.btn_side_apply.text()
    win.close()

    # Verify SmartHealthDialog 4 telemetry cards
    sdlg = SmartHealthDialog(disks[0])
    sdlg._worker.wait(1000)
    sdlg._on_ready(SmartHealthInfo(
        disk="nvme0n1", model="NVMe Test", serial="SN-1234",
        health_passed=True, temperature_c=41, power_on_hours=1250, wear_percent=4,
        reallocated_sectors=0, pending_sectors=0, uncorrectable_sectors=0,
        summary="PASSED", attributes=[("Temperature", "41 C", "OK")],
    ))
    assert sdlg.card_health.lbl_val.text() == "PASSED"
    assert sdlg.card_temp.lbl_val.text() == "41 C"
    assert sdlg.card_poh.lbl_val.text() == "1.250 hrs"
    assert sdlg.card_wear.lbl_val.text() == "4%"
    sdlg.close()
