"""AOMEI-style bottom-right Stacked Multi-Disk Map with color legend & refined Disk cards."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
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
    activated = pyqtSignal(str)

    def __init__(self, idx: int, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._disk = disk
        self.setFixedWidth(220)
        self.setMinimumHeight(78)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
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

        top = QHBoxLayout()
        top.setSpacing(6)
        l1 = QLabel(f"Disk {idx}")
        l1.setStyleSheet("font-weight: 700; font-size: 13px;")
        l_pt = QLabel(pt)
        l_pt.setStyleSheet(
            f"background-color: {PALETTE['bg_track']}; color: {PALETTE['text_secondary']}; "
            "border-radius: 4px; padding: 1px 6px; font-size: 12px; font-weight: 700;"
        )
        top.addWidget(l1)
        top.addStretch(1)
        top.addWidget(l_pt)
        col.addLayout(top)

        l2 = QLabel(f"/dev/{disk.name} · {disk.size_human}")
        l2.setStyleSheet(f"font-size: 12px; color: {PALETTE['text_secondary']}; font-weight: 600;")
        col.addWidget(l2)

        tag = (
            "OS Disk (Read-Only)"
            if disk.is_system
            else (disk.pending_tag or (disk.model or "Basic"))
        )
        l3 = QLabel(tag[:24])
        tag_col = (
            PALETTE["danger"]
            if disk.is_system
            else (PALETTE["warning"] if disk.pending_tag else PALETTE["text_muted"])
        )
        l3.setStyleSheet(f"font-size: 12px; color: {tag_col};")
        col.addWidget(l3)
        lay.addLayout(col, 1)
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        bg = PALETTE["bg_selected"] if selected else PALETTE["bg_subtle"]
        self.setStyleSheet(f"DiskHeaderCard {{ background-color: {bg}; border-radius: 10px; }}")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._disk.name)
        elif event.button() == Qt.MouseButton.RightButton:
            self.clicked.emit(self._disk.name)
            self.rightClicked.emit(self._disk.name, event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self._disk.name)


class StackedDiskMapWidget(QFrame):
    """Stacked multi-disk overview synchronized with VolumeTableWidget and ActionSidebar."""

    selectionChanged = pyqtSignal(str, object)
    contextMenuRequested = pyqtSignal(str, object, QPoint)
    itemActivated = pyqtSignal(str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("DISK MAP")
        title.setObjectName("sectionEyebrow")
        header.addWidget(title)
        header.addStretch(1)
        for lbl, col in (
            ("EXT4", PALETTE["fs_ext"]),
            ("NTFS", PALETTE["fs_ntfs"]),
            ("FAT32", PALETTE["fs_fat"]),
            ("BTRFS", PALETTE["fs_btrfs"]),
            ("OS Lock", PALETTE["danger"]),
            ("Unallocated", PALETTE["fs_unalloc"]),
        ):
            header.addWidget(self._legend_dot(lbl, col))
        outer.addLayout(header)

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

    def _legend_dot(self, label: str, hex_col: str) -> QWidget:
        w = QWidget()
        hl = QHBoxLayout(w)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(5)
        dot = QFrame()
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(f"background-color: {hex_col}; border-radius: 4px;")
        txt = QLabel(label)
        txt.setStyleSheet(f"font-size: 12px; color: {PALETTE['text_muted']};")
        hl.addWidget(dot)
        hl.addWidget(txt)
        return w

    def set_disks(
        self,
        disks: list[DiskInfo],
        selected_disk: str | None = None,
        selected_part: PartitionInfo | None = None,
    ) -> None:
        """Rebuild stacked Disk 0..N visual rows without ghost overlap."""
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
            row.setFixedHeight(78)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(10)

            hdr = DiskHeaderCard(idx, disk)
            hdr.clicked.connect(lambda d: self.selectionChanged.emit(d, None))
            hdr.rightClicked.connect(lambda d, pt: self.contextMenuRequested.emit(d, None, pt))
            hdr.activated.connect(lambda d: self.itemActivated.emit(d, None))

            bar = AomeiPartitionBar(disk)
            bar.segmentClicked.connect(self.selectionChanged.emit)
            bar.segmentRightClicked.connect(self.contextMenuRequested.emit)
            bar.segmentActivated.connect(self.itemActivated.emit)

            rl.addWidget(hdr)
            rl.addWidget(bar, 1)
            self._vbox.addWidget(row)
            self._headers[disk.name] = hdr
            self._bars[disk.name] = bar

        self._vbox.addStretch(1)
        self._host.setMinimumHeight(max(80, len(disks) * 88))
        self._vbox.activate()
        self.set_selection(selected_disk, selected_part)

    def set_selection(self, disk_name: str | None, part: PartitionInfo | None) -> None:
        for dname, hdr in self._headers.items():
            hdr.set_selected(dname == disk_name and part is None)
        for dname, bar in self._bars.items():
            bar.set_selection(part if dname == disk_name else None)
        if disk_name and disk_name in self._headers:
            self._scroll_to_disk(disk_name)

    def _scroll_to_disk(self, disk_name: str) -> None:
        def _go() -> None:
            hdr = self._headers.get(disk_name)
            row_w = hdr.parentWidget() if hdr is not None else None
            if row_w is not None:
                self._scroll.ensureWidgetVisible(row_w, 0, 8)
        QTimer.singleShot(0, _go)
