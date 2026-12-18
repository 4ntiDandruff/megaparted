"""AOMEI-style top-right Tree/List Volume Table with graphical Usage bars & FS color dots."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHeaderView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo, format_bytes
from megaparted.ui.icons import make_icon
from megaparted.ui.table_delegates import (
    ROLE_COLOR_HEX,
    ROLE_DISK,
    ROLE_PART,
    ROLE_USAGE_PCT,
    FsDotDelegate,
    UsageBarDelegate,
)
from megaparted.ui.theme import PALETTE, fs_stripe_color


class VolumeTableWidget(QFrame):
    """Synchronized AOMEI Partition/Volume tree table showing all disks and partitions."""

    selectionChanged = pyqtSignal(str, object)
    contextMenuRequested = pyqtSignal(str, object, QPoint)
    itemActivated = pyqtSignal(str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        self._suppress = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(0)

        self.tree = QTreeWidget()
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(18)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.setColumnCount(8)
        self.tree.setHeaderLabels(
            [
                "Partition", "File System", "Capacity", "Used",
                "Unused", "Usage", "Mount / Status", "Flags",
            ]
        )
        self.tree.setItemDelegateForColumn(1, FsDotDelegate(self.tree))
        self.tree.setItemDelegateForColumn(5, UsageBarDelegate(self.tree))

        hdr = self.tree.header()
        assert hdr is not None
        hdr.setStretchLastSection(True)
        hdr.setMinimumSectionSize(56)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hdr.resizeSection(0, 212)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.resizeSection(1, 96)
        for col in (2, 3, 4):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            hdr.resizeSection(col, 80)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        hdr.resizeSection(5, 112)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        hdr.resizeSection(6, 198)

        h_item = self.tree.headerItem()
        if h_item is not None:
            r_al = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            for col in (2, 3, 4):
                h_item.setTextAlignment(col, r_al)

        self.tree.currentItemChanged.connect(self._on_current_changed)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)
        self.tree.itemDoubleClicked.connect(self._on_double_clicked)
        lay.addWidget(self.tree)

    def set_disks(
        self,
        disks: list[DiskInfo],
        selected_disk: str | None = None,
        selected_part: PartitionInfo | None = None,
    ) -> None:
        """Populate tree table from real or virtually simulated disk list."""
        self._suppress = True
        self.tree.clear()
        bold = QFont()
        bold.setBold(True)
        disk_bg = QBrush(QColor(PALETTE["bg_disk_row"]))
        right_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        target_item: QTreeWidgetItem | None = None

        for idx, disk in enumerate(disks):
            pt = (disk.pttype or "RAW").upper()
            if pt == "DOS":
                pt = "MBR"
            tag = f"  [{disk.pending_tag}]" if disk.pending_tag else ""
            status = (
                "OS Disk (Read-Only)"
                if disk.is_system
                else ("Removable USB" if disk.is_usb else "Basic Disk")
            )
            title = f"Disk {idx}  /dev/{disk.name} ({disk.model or 'Storage'})"
            d_item = QTreeWidgetItem([title, pt, disk.size_human, "", "", "", f"{status}{tag}", ""])
            d_item.setFont(0, bold)
            d_item.setFont(2, bold)
            d_item.setTextAlignment(2, right_align)
            for c in range(8):
                d_item.setBackground(c, disk_bg)
            if disk.is_system:
                d_item.setForeground(6, QBrush(QColor(PALETTE["danger"])))
            ic_name = "shield" if disk.is_system else ("usb" if disk.is_usb else "disk")
            ic_col = PALETTE["danger"] if disk.is_system else PALETTE["accent"]
            d_item.setIcon(0, make_icon(ic_name, ic_col, 16))
            d_item.setData(0, ROLE_DISK, disk.name)
            d_item.setData(0, ROLE_PART, None)
            self.tree.addTopLevelItem(d_item)
            d_item.setExpanded(True)

            if disk.name == selected_disk and selected_part is None:
                target_item = d_item

            for seg in disk.layout:
                c_item = self._make_part_item(seg, disk.is_system, right_align)
                c_item.setData(0, ROLE_DISK, disk.name)
                c_item.setData(0, ROLE_PART, seg)
                d_item.addChild(c_item)
                if (
                    disk.name == selected_disk
                    and selected_part is not None
                    and (seg.is_unallocated, seg.start_b, seg.name)
                    == (selected_part.is_unallocated, selected_part.start_b, selected_part.name)
                ):
                    target_item = c_item

        if target_item is not None:
            self.tree.setCurrentItem(target_item)
        self._suppress = False

    def _make_part_item(
        self, seg: PartitionInfo, disk_is_sys: bool, right_align: Qt.AlignmentFlag
    ) -> QTreeWidgetItem:
        color_hex = (
            PALETTE["warning"]
            if seg.pending_tag
            else fs_stripe_color(seg.fstype, seg.is_unallocated, disk_is_sys)
        )
        if seg.is_unallocated:
            item = QTreeWidgetItem(
                [
                    "Unallocated", "Free", seg.size_human, "-",
                    seg.size_human, "", "Unallocated Space", "",
                ]
            )
            item.setData(1, ROLE_COLOR_HEX, PALETTE["fs_unalloc"])
            for col in (2, 3, 4):
                item.setTextAlignment(col, right_align)
            item.setForeground(0, QBrush(QColor(PALETTE["text_muted"])))
            return item

        fs = (seg.fstype or "RAW").upper()
        disp = f"{seg.name} ({seg.label})" if seg.label else seg.name
        pct_val: int | None = None
        if seg.fs_used is not None and seg.size > 0:
            used_s = format_bytes(seg.fs_used)
            free_s = format_bytes(max(0, seg.size - seg.fs_used))
            pct_val = min(100, int((seg.fs_used / seg.size) * 100))
        else:
            used_s, free_s = "-", "-"

        status_parts = [
            ", ".join(seg.mountpoints)
            if seg.mountpoints
            else ("Virtual (Staged)" if seg.is_virtual else "Unmounted")
        ]
        if seg.pending_tag:
            status_parts.append(f"[{seg.pending_tag}]")
        if not seg.aligned_4k:
            status_parts.append("[Unaligned]")

        item = QTreeWidgetItem(
            [
                disp, fs, seg.size_human, used_s, free_s,
                "", " ".join(status_parts), ", ".join(seg.flags) or "-",
            ]
        )
        item.setData(1, ROLE_COLOR_HEX, color_hex)
        item.setData(5, ROLE_USAGE_PCT, pct_val)
        item.setData(5, ROLE_COLOR_HEX, color_hex)
        for col in (2, 3, 4):
            item.setTextAlignment(col, right_align)
        if seg.pending_tag:
            item.setForeground(6, QBrush(QColor(PALETTE["warning"])))
        elif seg.is_system:
            item.setForeground(6, QBrush(QColor(PALETTE["danger"])))
        return item

    def select_item(self, disk_name: str, part: PartitionInfo | None) -> None:
        self._suppress = True
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            assert top is not None
            if top.data(0, ROLE_DISK) != disk_name:
                continue
            if part is None:
                self.tree.setCurrentItem(top)
                break
            for j in range(top.childCount()):
                ch = top.child(j)
                assert ch is not None
                seg: PartitionInfo | None = ch.data(0, ROLE_PART)
                if seg and (seg.is_unallocated, seg.start_b, seg.name) == (
                    part.is_unallocated, part.start_b, part.name
                ):
                    self.tree.setCurrentItem(ch)
                    break
            break
        self._suppress = False

    def _on_current_changed(
        self, current: QTreeWidgetItem | None, _prev: QTreeWidgetItem | None
    ) -> None:
        if self._suppress or current is None:
            return
        disk_name = str(current.data(0, ROLE_DISK) or "")
        if disk_name:
            self.selectionChanged.emit(disk_name, current.data(0, ROLE_PART))

    def _on_double_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        disk_name = str(item.data(0, ROLE_DISK) or "")
        if disk_name:
            self.itemActivated.emit(disk_name, item.data(0, ROLE_PART))

    def _on_context_menu(self, pos: QPoint) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return
        self.tree.setCurrentItem(item)
        disk_name = str(item.data(0, ROLE_DISK) or "")
        vp = self.tree.viewport()
        if disk_name and vp is not None:
            self.contextMenuRequested.emit(disk_name, item.data(0, ROLE_PART), vp.mapToGlobal(pos))
