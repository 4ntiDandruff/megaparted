"""AOMEI-style bottom-right Stacked Multi-Disk Map showing all physical disks simultaneously."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.ui.icons import render_svg_pixmap
from megaparted.ui.partition_bar import AomeiPartitionBar
from megaparted.ui.theme import PALETTE


class DiskHeaderCard(QFrame):
    """Clickable AOMEI left disk info card inside a stacked multi-disk row."""

    clicked = pyqtSignal(str)
    rightClicked = pyqtSignal(str, QPoint)

    def __init__(self, idx: int, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._disk = disk
        self.setFixedWidth(210)
        self.setMinimumHeight(74)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)

        ic = QLabel()
        ic_name = "shield" if disk.is_system else ("usb" if disk.is_usb else "disk")
        ic_col = PALETTE["danger"] if disk.is_system else PALETTE["accent"]
        ic.setPixmap(render_svg_pixmap(ic_name, ic_col, 24))
        lay.addWidget(ic)

        col = QVBoxLayout()
        col.setSpacing(2)
        pt = (disk.pttype or "RAW").upper()
        if pt == "DOS":
            pt = "MBR"
        l1 = QLabel(f"Disk {idx}  /dev/{disk.name}")
        l1.setStyleSheet("font-weight: 700; font-size: 13px;")
        l2 = QLabel(f"{disk.size_human} · {pt}")
        l2.setObjectName("mutedLabel")
        tag = "OS Disk Locked" if disk.is_system else (disk.pending_tag or (disk.model or "Basic"))
        l3 = QLabel(tag[:22])
        tag_col = PALETTE["danger"] if disk.is_system else PALETTE["text_muted"]
        l3.setStyleSheet(f"font-size: 12px; color: {tag_col};")
        col.addWidget(l1)
        col.addWidget(l2)
        col.addWidget(l3)
        lay.addLayout(col, 1)
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        """Apply flat matte tonal selection state to the disk header card."""
        bg = PALETTE["bg_selected"] if selected else PALETTE["bg_subtle"]
        self.setStyleSheet(f"DiskHeaderCard {{ background-color: {bg}; border-radius: 8px; }}")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._disk.name)
        elif event.button() == Qt.MouseButton.RightButton:
            self.clicked.emit(self._disk.name)
            self.rightClicked.emit(self._disk.name, event.globalPosition().toPoint())


class StackedDiskMapWidget(QFrame):
    """Stacked multi-disk overview synchronized with VolumeTableWidget and ActionSidebar."""

    selectionChanged = pyqtSignal(str, object)
    contextMenuRequested = pyqtSignal(str, object, QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(6)

        title = QLabel("DISK MAP")
        title.setObjectName("sectionEyebrow")
        outer.addWidget(title)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._host = QWidget()
        self._vbox = QVBoxLayout(self._host)
        self._vbox.setContentsMargins(0, 0, 4, 0)
        self._vbox.setSpacing(10)
        self._vbox.addStretch(1)
        self._scroll.setWidget(self._host)
        outer.addWidget(self._scroll, 1)

        self._headers: dict[str, DiskHeaderCard] = {}
        self._bars: dict[str, AomeiPartitionBar] = {}

    def set_disks(
        self,
        disks: list[DiskInfo],
        selected_disk: str | None = None,
        selected_part: PartitionInfo | None = None,
    ) -> None:
        """Rebuild stacked Disk 0..N visual rows."""
        while self._vbox.count():
            it = self._vbox.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._headers.clear()
        self._bars.clear()

        if not disks:
            lbl = QLabel("No physical disks detected.")
            lbl.setObjectName("mutedLabel")
            self._vbox.addWidget(lbl)
            self._vbox.addStretch(1)
            return

        for idx, disk in enumerate(disks):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)

            hdr = DiskHeaderCard(idx, disk)
            hdr.clicked.connect(lambda d: self.selectionChanged.emit(d, None))
            hdr.rightClicked.connect(lambda d, pt: self.contextMenuRequested.emit(d, None, pt))
            bar = AomeiPartitionBar(disk)
            bar.segmentClicked.connect(self.selectionChanged.emit)
            bar.segmentRightClicked.connect(self.contextMenuRequested.emit)

            rl.addWidget(hdr)
            rl.addWidget(bar, 1)
            self._vbox.addWidget(row)
            self._headers[disk.name] = hdr
            self._bars[disk.name] = bar

        self._vbox.addStretch(1)
        self.set_selection(selected_disk, selected_part)

    def set_selection(self, disk_name: str | None, part: PartitionInfo | None) -> None:
        """Highlight selected disk header or partition block across all stacked rows."""
        for dname, hdr in self._headers.items():
            hdr.set_selected(dname == disk_name and part is None)
        for dname, bar in self._bars.items():
            bar.set_selection(part if dname == disk_name else None)
