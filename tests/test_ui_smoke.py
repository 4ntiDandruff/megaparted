"""Headless PyQt6 UI smoke tests verifying R3 borderless rendering and state rules."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication

from megaparted.core.models import DiskInfo, PartitionInfo, ResizeBounds
from megaparted.ui.dialogs_ops import FormatDialog, LabelDialog, WipeInitDialog
from megaparted.ui.dialogs_size import CreateDialog, ResizeDialog
from megaparted.ui.icons import SVG_PATHS, render_svg_pixmap
from megaparted.ui.main_window import MainWindow
from megaparted.ui.theme import COLORS, concentric_radius

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        app.setStyle("Fusion")
    return app  # type: ignore[return-value]


def _sample_disks() -> list[DiskInfo]:
    os_part = PartitionInfo(
        name="nvme0n1p1",
        disk="nvme0n1",
        is_unallocated=False,
        start_b=1048576,
        end_b=200 * 1024**2,
        size=199 * 1024**2,
        size_human="199.0 MB",
        fstype="ext4",
        label="ROOT",
        mountpoints=["/"],
        is_system=True,
    )
    os_disk = DiskInfo(
        name="nvme0n1",
        path="/dev/nvme0n1",
        size=256 * 1024**3,
        size_human="256.0 GB",
        model="NVMe OS SSD",
        pttype="gpt",
        is_system=True,
        layout=[os_part],
    )
    swap_part = PartitionInfo(
        name="sdb1",
        disk="sdb",
        is_unallocated=False,
        start_b=1048576,
        end_b=101 * 1024**2,
        size=100 * 1024**2,
        size_human="100.0 MB",
        fstype="swap",
    )
    free_part = PartitionInfo(
        name="Unallocated",
        disk="sdb",
        is_unallocated=True,
        start_b=101 * 1024**2 + 1,
        end_b=300 * 1024**2,
        size=199 * 1024**2,
        size_human="199.0 MB",
    )
    usb_disk = DiskInfo(
        name="sdb",
        path="/dev/sdb",
        size=32 * 1024**3,
        size_human="32.0 GB",
        model="Workbench Flash",
        pttype="gpt",
        is_usb=True,
        layout=[swap_part, free_part],
    )
    uninit_disk = DiskInfo(
        name="sdc",
        path="/dev/sdc",
        size=16 * 1024**3,
        size_human="16.0 GB",
        model="Raw Disk",
        pttype=None,
        layout=[],
    )
    return [os_disk, usb_disk, uninit_disk]


def test_solid_icons_and_concentric_radius(qt_app: QApplication) -> None:
    assert concentric_radius(20, 10) == 10
    assert concentric_radius(20, 16) == 10
    assert COLORS["ground"] == "#000000"
    for name in SVG_PATHS:
        pix = render_svg_pixmap(name, COLORS["ink"], 18)
        assert not pix.isNull()
        assert pix.width() == 18


def test_main_window_states_selection_persistence_and_grab(qt_app: QApplication) -> None:
    disks = _sample_disks()
    win = MainWindow(auto_scan=False)
    win.apply_scanned_disks(disks)

    # First load prefers USB non-OS disk (sdb)
    assert win.selected_disk is not None and win.selected_disk.name == "sdb"
    # sdb1 is swap -> Format & Delete enabled, Resize & Ganti Label disabled
    assert win.workspace.btn_format.isEnabled() is True
    assert win.workspace.btn_delete.isEnabled() is True
    assert win.workspace.btn_resize.isEnabled() is False
    assert win.workspace.btn_label.isEnabled() is False

    # Select uninitialized disk sdc -> only Wipe & Inisialisasi enabled
    win.select_disk_by_name("sdc")
    assert win.workspace.btn_wipe_disk.isEnabled() is True
    assert win.workspace.btn_format.isEnabled() is False
    assert win.workspace.btn_create.isEnabled() is False
    assert win.workspace.part_bar.is_uninitialized is True

    # Refresh preserves sdc selection (does not jump back to USB sdb)
    win.apply_scanned_disks(disks)
    assert win.selected_disk is not None and win.selected_disk.name == "sdc"

    # OS disk nvme0n1 locks everything including Wipe
    win.select_disk_by_name("nvme0n1")
    assert win.workspace.btn_wipe_disk.isEnabled() is False
    assert win.workspace.btn_delete.isEnabled() is False

    # Grab renders valid non-empty image without creating temp SVGs
    shot = win.grab()
    assert not shot.isNull() and shot.width() >= 980
    assert list(Path("/tmp").glob("megaparted_ui_*")) == []
    win.close()


def test_all_dialogs_instantiate_and_validate(qt_app: QApplication) -> None:
    disks = _sample_disks()
    usb = disks[1]
    free_small = PartitionInfo(
        name="Unallocated",
        disk="sdb",
        is_unallocated=True,
        start_b=1048576,
        end_b=30 * 1024**2,
        size=28 * 1024**2,
        size_human="28.0 MB",
    )
    create_dlg = CreateDialog(free_small)
    # FAT32 needs 36 MB -> OK disabled on 28 MB free space; ext4 needs 20 MB -> enabled
    assert create_dlg.btn_ok.isEnabled() is False
    create_dlg.fs_combo.setCurrentText("ext4")
    assert create_dlg.btn_ok.isEnabled() is True

    fmt_dlg = FormatDialog(usb.layout[0])
    assert fmt_dlg.get_data()["fs_type"] in {"fat32", "exfat", "ntfs", "ext4"}

    lbl_dlg = LabelDialog(usb.layout[0])
    lbl_dlg.label_edit.setText("")
    assert lbl_dlg.get_label() == ""

    wipe_dlg = WipeInitDialog(disks[2])
    assert wipe_dlg.get_data()["pttype"] == "gpt"

    bounds = ResizeBounds(
        supported=True,
        fstype="ext4",
        curr_bytes=100 * 1024**2,
        used_bytes=None,
        min_bytes=100 * 1024**2,
        max_bytes=150 * 1024**2,
        curr_mb=100,
        min_mb=100,
        max_mb=150,
        can_shrink=False,
        reason="Pemakaian data tidak terbaca; hanya ekspansi yang diizinkan.",
    )
    resize_dlg = ResizeDialog(usb.layout[0], bounds)
    assert resize_dlg.btn_ok.isEnabled() is False
    resize_dlg.size_row.spin.setValue(120)
    assert resize_dlg.btn_ok.isEnabled() is True
