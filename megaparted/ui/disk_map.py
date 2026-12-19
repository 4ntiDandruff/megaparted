"""AOMEI v10.10-v11.0 Stacked Multi-Disk Map with live °C temperature pill & matte disk cell."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, format_pttype, format_temp
from megaparted.ui.icons import render_svg_pixmap
from megaparted.ui.palette import PALETTE
from megaparted.ui.partition_bar import AomeiPartitionBar


def temp_pill_color(temp_c: int | None) -> tuple[str, str]:
    """Return (bg, fg) for AOMEI temperature pill (<50 neutral, 50-59 amber, >=60 red)."""
    if temp_c is None:
        return ("", "")
    if temp_c >= 60:
        return (PALETTE["temp_pill_hot"], "#FFFFFF")
    if temp_c >= 50:
        return (PALETTE["temp_pill_warn"], "#FFFFFF")
    return (PALETTE["temp_pill_normal"], "#1E293B")


class DiskHeaderCard(QFrame):
    """Clickable AOMEI matte #E9ECF2 left disk cell with HDD/SSD/OS icon & live °C pill."""

    clicked = pyqtSignal(str)
    rightClicked = pyqtSignal(str, QPoint)
    activated = pyqtSignal(str)

    def __init__(
        self, idx: int, disk: DiskInfo, parent: QWidget | None = None, temp_unit: str = "C"
    ) -> None:
        super().__init__(parent)
        self._disk = disk
        self.setFixedWidth(188)
        self.setMinimumHeight(80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        ic = QLabel()
        ic_name = (
            "shield" if disk.is_system
            else ("usb" if disk.is_usb else ("ssd" if disk.is_ssd else "disk"))
        )
        ic_col = PALETTE["danger"] if disk.is_system else PALETTE["accent"]
        ic.setPixmap(render_svg_pixmap(ic_name, ic_col, 20))
        top.addWidget(ic)

        l1 = QLabel(f"Disk {idx}")
        l1.setStyleSheet("font-weight: 700; font-size: 13px;")
        top.addWidget(l1)
        top.addStretch(1)

        self.lbl_temp = QLabel("")
        bg_t, fg_t = temp_pill_color(disk.temp_c)
        if bg_t and disk.temp_c is not None:
            self.lbl_temp.setText(format_temp(disk.temp_c, temp_unit))
            self.lbl_temp.setStyleSheet(
                f"background-color: {bg_t}; color: {fg_t}; border-radius: 4px;"
                "padding: 1px 6px; font-size: 11px; font-weight: 700;"
            )
            self.lbl_temp.show()
        else:
            self.lbl_temp.hide()
        top.addWidget(self.lbl_temp)
        lay.addLayout(top)

        l2 = QLabel(f"/dev/{disk.name} · {disk.size_human}")
        l2.setStyleSheet(f"font-size: 12px; color: {PALETTE['text_secondary']}; font-weight: 600;")
        lay.addWidget(l2)

        pt = format_pttype(disk.pttype)
        meta = (
            f"Basic {pt} · OS" if disk.is_system
            else (f"{disk.pending_tag}" if disk.pending_tag else f"Basic {pt}")
        )
        l3 = QLabel(meta)
        tag_col = (
            PALETTE["danger"] if disk.is_system
            else (PALETTE["warning"] if disk.pending_tag else PALETTE["text_muted"])
        )
        l3.setStyleSheet(f"font-size: 12px; color: {tag_col};")
        lay.addWidget(l3)
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        bg = PALETTE["bg_selected"] if selected else PALETTE["disk_cell_bg"]
        self.setStyleSheet(f"DiskHeaderCard {{ background-color: {bg}; border-radius: 8px; }}")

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
    """Stacked multi-disk visual map synchronized with VolumeTableWidget and right sidebar."""

    selectionChanged = pyqtSignal(str, object)
    contextMenuRequested = pyqtSignal(str, object, QPoint)
    itemActivated = pyqtSignal(str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 10)
        outer.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("DISK MAP")
        title.setObjectName("sectionEyebrow")
        header.addWidget(title)
        header.addStretch(1)
        for lbl, col in (
            ("Normal", PALETTE["bar_normal"]),
            ("Selected", PALETTE["bar_selected"]),
            ("Low Space (<10%)", PALETTE["bar_critical"]),
            ("Unallocated", PALETTE["fs_unalloc"]),
        ):
            header.addWidget(self._legend_dot(lbl, col))
        outer.addLayout(header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._host = QWidget()
        self._vbox = QVBoxLayout(self._host)
        self._vbox.setContentsMargins(0, 0, 4, 0)
        self._vbox.setSpacing(8)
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
        dot.setFixedSize(10, 7)
        dot.setStyleSheet(f"background-color: {hex_col}; border-radius: 3px;")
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
        temp_unit: str = "C",
    ) -> None:
        """Rebuild stacked Disk 0..N visual rows cleanly."""
        while self._vbox.count():
            it = self._vbox.takeAt(0)
            if it and (w := it.widget()):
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
            row.setFixedHeight(80)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)

            hdr = DiskHeaderCard(idx, disk, temp_unit=temp_unit)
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
        self._host.setMinimumHeight(max(84, len(disks) * 88))
        self._vbox.activate()
        self.set_selection(selected_disk, selected_part)

    def set_selection(self, disk_name: str | None, part: PartitionInfo | None) -> None:
        for dname, hdr in self._headers.items():
            hdr.set_selected(dname == disk_name and part is None)
        for dname, bar in self._bars.items():
            bar.set_selection(part if dname == disk_name else None)
        if disk_name and disk_name in self._headers:
            QTimer.singleShot(0, lambda d=disk_name: self._scroll_to_disk(d))

    def _scroll_to_disk(self, disk_name: str) -> None:
        hdr = self._headers.get(disk_name)
        if hdr is not None and (row_w := hdr.parentWidget()) is not None:
            self._scroll.ensureWidgetVisible(row_w, 0, 8)
