"""Left sidebar container hosting brand bar, physical drive list, and queue card."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo
from megaparted.ui.drive_delegate import DriveItemDelegate
from megaparted.ui.icons import render_svg_icon
from megaparted.ui.queue_panel import QueuePanel
from megaparted.ui.theme import COLORS


class SidebarPanel(QWidget):
    """Left sidebar with brand title, refresh icon button, drive list, and QueuePanel."""

    refreshRequested = pyqtSignal()
    diskClicked = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(290)
        self.setMaximumWidth(360)

        sb = QVBoxLayout(self)
        sb.setContentsMargins(0, 0, 8, 0)
        sb.setSpacing(12)

        brand = QHBoxLayout()
        lbl_app = QLabel("MegaParted", self)
        lbl_app.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {COLORS['ink']};")
        self.btn_refresh = QPushButton(self)
        self.btn_refresh.setObjectName("iconBtn")
        self.btn_refresh.setIcon(render_svg_icon("refresh", COLORS["ink"], 18))
        self.btn_refresh.setToolTip("Pindai ulang daftar drive fisik")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refreshRequested.emit)
        brand.addWidget(lbl_app)
        brand.addStretch()
        brand.addWidget(self.btn_refresh)
        sb.addLayout(brand)

        lbl_drv = QLabel("STORAGE FISIK", self)
        lbl_drv.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {COLORS['muted_lo']}; letter-spacing: 1px;"
        )
        sb.addWidget(lbl_drv)

        self.drive_list = QListWidget(self)
        self.drive_list.setObjectName("driveList")
        self.drive_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.drive_list.setItemDelegate(DriveItemDelegate(self.drive_list))
        self.drive_list.itemClicked.connect(self._on_item_clicked)
        sb.addWidget(self.drive_list, 1)

        self.queue_panel = QueuePanel(self)
        sb.addWidget(self.queue_panel)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        disk: DiskInfo | None = item.data(Qt.ItemDataRole.UserRole)
        if disk is not None:
            self.diskClicked.emit(disk)

    def set_disks(self, disks: list[DiskInfo]) -> None:
        self.drive_list.clear()
        for d in disks:
            item = QListWidgetItem(self.drive_list)
            item.setData(Qt.ItemDataRole.UserRole, d)

    def select_disk_by_name(self, name: str) -> DiskInfo | None:
        for idx in range(self.drive_list.count()):
            item = self.drive_list.item(idx)
            d: DiskInfo | None = item.data(Qt.ItemDataRole.UserRole)
            if d and d.name == name:
                self.drive_list.setCurrentItem(item)
                return d
        return None

    def set_busy(self, busy: bool) -> None:
        self.btn_refresh.setEnabled(not busy)
        self.drive_list.setEnabled(not busy)
        self.queue_panel.set_busy(busy)
