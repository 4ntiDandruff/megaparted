"""Slim borderless AOMEI bottom status bar, shortcuts, and MainWindow chrome assembly."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.ui.action_sidebar import ActionSidebar
from megaparted.ui.disk_map import StackedDiskMapWidget
from megaparted.ui.theme import PALETTE
from megaparted.ui.top_toolbar import StatusBannerArea, TopToolbar
from megaparted.ui.volume_table import VolumeTableWidget

if TYPE_CHECKING:
    from megaparted.ui.main_window import MainWindow


class BottomStatusBar(QFrame):
    """Slim single-line footer bar beneath the main workspace."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statusBarFrame")
        self.setFixedHeight(36)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 4, 14, 4)
        lay.setSpacing(12)

        self.lbl_left = QLabel("Ready")
        self.lbl_left.setObjectName("mutedLabel")
        self.lbl_right = QLabel("")
        self.lbl_right.setObjectName("mutedLabel")

        lay.addWidget(self.lbl_left, 1)
        lay.addWidget(self.lbl_right)

    def update_state(
        self,
        disk: DiskInfo | None,
        part: PartitionInfo | None,
        disk_count: int,
        pending_count: int,
        priv_ok: bool,
        busy: bool,
    ) -> None:
        """Refresh left target telemetry and right system summary."""
        if disk is None:
            left = "No disk selected"
        elif part is None:
            pt = "MBR" if (disk.pttype or "").lower() == "dos" else (disk.pttype or "RAW").upper()
            model = f" · {disk.model}" if disk.model else ""
            lock = " · OS Disk (Read-Only)" if disk.is_system else ""
            left = f"/dev/{disk.name} · {pt} · {disk.size_human}{model}{lock}"
        elif part.is_unallocated:
            left = f"Unallocated on /dev/{disk.name} · {part.size_human}"
        else:
            fs = (part.fstype or "RAW").upper()
            align = "4K Aligned" if part.aligned_4k else "Unaligned"
            mp = f" · {part.mountpoints[0]}" if part.mountpoints else ""
            left = f"/dev/{part.name} · {fs} · {part.size_human} · {align}{mp}"

        self.lbl_left.setText(left)

        if busy:
            priv_txt, col = "Working...", PALETTE["accent"]
        elif priv_ok:
            priv_txt, col = "Root Ready", PALETTE["success"]
        else:
            priv_txt, col = "Read-Only (Elevation Required)", PALETTE["warning"]
        self.lbl_right.setText(f"{disk_count} disk(s) · {pending_count} pending · {priv_txt}")
        self.lbl_right.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {col};")


def build_and_wire_window(win: MainWindow) -> list[QShortcut]:
    """Assemble the 3-zone AOMEI layout, connect signals, and install keyboard shortcuts."""
    central = QWidget()
    win.setCentralWidget(central)
    root = QVBoxLayout(central)
    root.setContentsMargins(10, 10, 10, 8)
    root.setSpacing(8)

    win.toolbar = tb = TopToolbar()
    win.banners = StatusBannerArea()
    root.addWidget(tb)
    root.addWidget(win.banners)

    hs, vs = QSplitter(Qt.Orientation.Horizontal), QSplitter(Qt.Orientation.Vertical)
    win.sidebar = sb = ActionSidebar()
    win.volume_table, win.disk_map = VolumeTableWidget(), StackedDiskMapWidget()
    vs.addWidget(win.volume_table)
    vs.addWidget(win.disk_map)
    vs.setSizes([350, 320])
    hs.addWidget(sb)
    hs.addWidget(vs)
    hs.setSizes([278, 1010])
    root.addWidget(hs, 1)

    win.status_bar = BottomStatusBar()
    root.addWidget(win.status_bar)

    for sig, slot in (
        (tb.applyClicked, win.apply_queue),
        (tb.undoClicked, win.undo_staging),
        (tb.redoClicked, win.redo_staging),
        (tb.discardClicked, win.discard_staging),
        (tb.refreshClicked, win.start_scan),
        (tb.cloneClicked, win._handle_toolbar_clone),
        (tb.recoverClicked, lambda: win.handle_action("recover_part")),
        (tb.winToolsClicked, lambda: win.handle_action("win_tools")),
        (tb.healthClicked, lambda: win.handle_action("smart_health")),
        (tb.surfaceClicked, lambda: win.handle_action("surface_test")),
        (tb.checkClicked, lambda: win.handle_action("check_fs")),
    ):
        sig.connect(slot)

    win.banners.pkexecRequested.connect(win._relaunch_pkexec)
    sb.actionTriggered.connect(win.handle_action)
    sb.wizardTriggered.connect(win._handle_wizard_click)
    sb.removeOpRequested.connect(win.remove_queued_op)
    sb.undoDeleteRequested.connect(win.undo_remove_op)
    sb.applyClicked.connect(win.apply_queue)
    sb.discardClicked.connect(win.discard_staging)

    for view in (win.volume_table, win.disk_map):
        view.selectionChanged.connect(win._on_selection_changed)
        view.itemActivated.connect(win._on_item_activated)
        view.contextMenuRequested.connect(win._show_context_menu)

    shortcuts: list[QShortcut] = []
    for seq, slot in (
        ("Ctrl+Z", win.undo_staging),
        ("Ctrl+Y", win.redo_staging),
        ("Ctrl+Shift+Z", win.redo_staging),
        ("F5", win.start_scan),
        ("Delete", win._on_delete_shortcut),
        ("Ctrl+Return", win.apply_queue),
    ):
        sc = QShortcut(QKeySequence(seq), win)
        sc.activated.connect(slot)
        shortcuts.append(sc)
    return shortcuts
