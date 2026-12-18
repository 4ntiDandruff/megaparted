"""AOMEI-style top-right Tree/List Volume Table displaying all disks and partitions."""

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
from megaparted.ui.theme import PALETTE

ROLE_DISK = Qt.ItemDataRole.UserRole + 1
ROLE_PART = Qt.ItemDataRole.UserRole + 2


class VolumeTableWidget(QFrame):
    """Synchronized AOMEI Partition/Volume tree table showing all disks and partitions."""

    selectionChanged = pyqtSignal(str, object)
    contextMenuRequested = pyqtSignal(str, object, QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        self._suppress = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(0)

        self.tree = QTreeWidget()
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(True)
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
        hdr = self.tree.header()
        assert hdr is not None
        hdr.setStretchLastSection(True)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        hdr.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.tree.currentItemChanged.connect(self._on_current_changed)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)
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
        target_item: QTreeWidgetItem | None = None

        for idx, disk in enumerate(disks):
            pt = (disk.pttype or "RAW").upper()
            if pt == "DOS":
                pt = "MBR"
            tag = f"  [{disk.pending_tag}]" if disk.pending_tag else ""
            status = (
                "OS Disk (Write-Locked)"
                if disk.is_system
                else ("Removable USB" if disk.is_usb else "Basic Disk")
            )
            title = f"Disk {idx}  /dev/{disk.name} ({disk.model or 'Storage'})"
            d_item = QTreeWidgetItem(
                [title, pt, disk.size_human, "-", "-", "-", f"{status}{tag}", ""]
            )
            d_item.setFont(0, bold)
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
                c_item = self._make_part_item(seg)
                c_item.setData(0, ROLE_DISK, disk.name)
                c_item.setData(0, ROLE_PART, seg)
                d_item.addChild(c_item)
                if (
                    disk.name == selected_disk
                    and selected_part is not None
                    and seg.is_unallocated == selected_part.is_unallocated
                    and seg.start_b == selected_part.start_b
                    and seg.name == selected_part.name
                ):
                    target_item = c_item

        if target_item is not None:
            self.tree.setCurrentItem(target_item)
        self._suppress = False

    def _make_part_item(self, seg: PartitionInfo) -> QTreeWidgetItem:
        if seg.is_unallocated:
            item = QTreeWidgetItem(
                [
                    "  Unallocated", "Unallocated", seg.size_human, "-",
                    seg.size_human, "0%", "Free Space", "",
                ]
            )
            item.setForeground(0, QBrush(QColor(PALETTE["text_muted"])))
            item.setForeground(1, QBrush(QColor(PALETTE["text_muted"])))
            return item

        fs = (seg.fstype or "RAW").upper()
        lbl = f" ({seg.label})" if seg.label else ""
        disp = f"  {seg.name}{lbl}"
        if seg.fs_used is not None and seg.size > 0:
            used_s = format_bytes(seg.fs_used)
            free_s = format_bytes(max(0, seg.size - seg.fs_used))
            pct_s = f"{min(100, int((seg.fs_used / seg.size) * 100))}%"
        else:
            used_s, free_s, pct_s = "-", "-", "-"

        status_parts: list[str] = []
        if seg.mountpoints:
            status_parts.append(", ".join(seg.mountpoints))
        elif seg.is_virtual:
            status_parts.append("Virtual (Staged)")
        else:
            status_parts.append("Unmounted")
        if seg.pending_tag:
            status_parts.append(f"[{seg.pending_tag}]")
        if not seg.aligned_4k:
            status_parts.append("[Unaligned]")

        flags_s = ", ".join(seg.flags) if seg.flags else "-"
        item = QTreeWidgetItem(
            [disp, fs, seg.size_human, used_s, free_s, pct_s, " ".join(status_parts), flags_s]
        )
        if seg.pending_tag:
            item.setForeground(6, QBrush(QColor(PALETTE["warning"])))
        elif seg.is_system:
            item.setForeground(6, QBrush(QColor(PALETTE["danger"])))
        return item

    def select_item(self, disk_name: str, part: PartitionInfo | None) -> None:
        """Programmatically highlight matching disk or partition row without emitting loops."""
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
                if (
                    seg is not None
                    and seg.is_unallocated == part.is_unallocated
                    and seg.start_b == part.start_b
                    and seg.name == part.name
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
        part = current.data(0, ROLE_PART)
        if disk_name:
            self.selectionChanged.emit(disk_name, part)

    def _on_context_menu(self, pos: QPoint) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return
        self.tree.setCurrentItem(item)
        disk_name = str(item.data(0, ROLE_DISK) or "")
        part = item.data(0, ROLE_PART)
        vp = self.tree.viewport()
        if disk_name and vp is not None:
            self.contextMenuRequested.emit(disk_name, part, vp.mapToGlobal(pos))
