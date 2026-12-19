"""AOMEI v10.10-v11.0 7-column Partition Tree Table with Column Toggle & FS color dots."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo, format_bytes, format_pttype, format_temp
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.palette import PALETTE, fs_stripe_color
from megaparted.ui.table_delegates import (
    ROLE_COLOR_HEX,
    ROLE_DISK,
    ROLE_PART,
    FsDotDelegate,
)

COLUMNS: tuple[str, ...] = (
    "Name",
    "Type",
    "Capacity",
    "Used Space",
    "Flag",
    "Status",
    "Alignment",
)


class VolumeTableWidget(QFrame):
    """Synchronized AOMEI 7-column Partition/Volume tree table with column toggle menu."""

    selectionChanged = pyqtSignal(str, object)
    contextMenuRequested = pyqtSignal(str, object, QPoint)
    itemActivated = pyqtSignal(str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        self._suppress = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.setContentsMargins(2, 0, 2, 0)
        lbl = QLabel("DISKS & PARTITIONS")
        lbl.setObjectName("sectionEyebrow")
        bar.addWidget(lbl)
        bar.addStretch(1)

        self.btn_columns = QToolButton()
        self.btn_columns.setIcon(make_icon("menu", PALETTE["text_secondary"], 15))
        self.btn_columns.setIconSize(icon_size(15))
        self.btn_columns.setFixedSize(28, 26)
        self.btn_columns.setToolTip("Show or hide table columns")
        self.btn_columns.setCursor(Qt.CursorShape.PointingHandCursor)
        self._col_menu = QMenu(self)
        self._col_actions: dict[int, QAction] = {}
        for idx, name in enumerate(COLUMNS):
            if idx == 0:
                continue
            act = QAction(name, self._col_menu)
            act.setCheckable(True)
            act.setChecked(True)
            act.toggled.connect(lambda checked, c=idx: self.toggle_column(c, checked))
            self._col_menu.addAction(act)
            self._col_actions[idx] = act
        self.btn_columns.clicked.connect(
            lambda: self._col_menu.exec(
                self.btn_columns.mapToGlobal(QPoint(0, self.btn_columns.height() + 2))
            )
        )
        bar.addWidget(self.btn_columns)
        lay.addLayout(bar)

        self.tree = QTreeWidget()
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(18)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels(list(COLUMNS))
        self.tree.setItemDelegateForColumn(1, FsDotDelegate(self.tree))

        hdr = self.tree.header()
        assert hdr is not None
        hdr.setStretchLastSection(True)
        hdr.setMinimumSectionSize(56)
        widths = (255, 98, 92, 118, 96, 185, 80)
        for col, w in enumerate(widths):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            hdr.resizeSection(col, w)

        if h_item := self.tree.headerItem():
            r_al = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            for col in (2, 3):
                h_item.setTextAlignment(col, r_al)

        self.tree.currentItemChanged.connect(self._on_current_changed)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)
        self.tree.itemDoubleClicked.connect(self._on_double_clicked)
        lay.addWidget(self.tree, 1)

    def toggle_column(self, col: int, visible: bool) -> None:
        """Show or hide a specific table column by index (column 0 stays always visible)."""
        if col <= 0 or col >= self.tree.columnCount():
            return
        self.tree.setColumnHidden(col, not visible)
        if (act := self._col_actions.get(col)) and act.isChecked() != visible:
            act.setChecked(visible)

    def set_disks(
        self,
        disks: list[DiskInfo],
        selected_disk: str | None = None,
        selected_part: PartitionInfo | None = None,
        temp_unit: str = "C",
    ) -> None:
        """Populate 7-column AOMEI tree table from real or simulated disk list."""
        self._suppress = True
        self.tree.clear()
        bold = QFont()
        bold.setBold(True)
        disk_bg = QBrush(QColor(PALETTE["bg_disk_row"]))
        r_al = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        target_item: QTreeWidgetItem | None = None

        for idx, disk in enumerate(disks):
            pt = format_pttype(disk.pttype)
            tag = f"  [{disk.pending_tag}]" if disk.pending_tag else ""
            t_lbl = format_temp(disk.temp_c, temp_unit)
            temp_s = f" · {t_lbl}" if t_lbl != "-" else ""
            status = (
                "OS Disk (Read-Only)"
                if disk.is_system
                else ("Removable USB" if disk.is_usb else "Online")
            )
            title = f"Disk {idx}  /dev/{disk.name} ({disk.model or 'Storage'})"
            d_item = QTreeWidgetItem(
                [title, f"Basic {pt}", disk.size_human, "", "", f"{status}{temp_s}{tag}", ""]
            )
            d_item.setFont(0, bold)
            d_item.setFont(2, bold)
            d_item.setTextAlignment(2, r_al)
            for c in range(len(COLUMNS)):
                d_item.setBackground(c, disk_bg)
            if disk.is_system:
                d_item.setForeground(5, QBrush(QColor(PALETTE["danger"])))
            ic_name = (
                "shield" if disk.is_system
                else ("usb" if disk.is_usb else ("ssd" if disk.is_ssd else "disk"))
            )
            ic_col = PALETTE["danger"] if disk.is_system else PALETTE["accent"]
            d_item.setIcon(0, make_icon(ic_name, ic_col, 16))
            d_item.setData(0, ROLE_DISK, disk.name)
            d_item.setData(0, ROLE_PART, None)
            self.tree.addTopLevelItem(d_item)
            d_item.setExpanded(True)

            if selected_disk == disk.name and selected_part is None:
                target_item = d_item

            for seg in disk.layout:
                c_item = self._make_part_item(disk, seg, r_al)
                d_item.addChild(c_item)
                if (
                    selected_disk == disk.name
                    and selected_part is not None
                    and seg.is_unallocated == selected_part.is_unallocated
                    and seg.start_b == selected_part.start_b
                    and seg.name == selected_part.name
                ):
                    target_item = c_item

        if target_item is not None:
            self.tree.setCurrentItem(target_item)
        self._suppress = False

    def _make_part_item(
        self, disk: DiskInfo, seg: PartitionInfo, r_al: Qt.AlignmentFlag
    ) -> QTreeWidgetItem:
        if seg.is_unallocated:
            name_txt, fs_txt, used_txt, flag_txt, stat_txt, align_txt = (
                "*: Unallocated", "Unallocated", "-", "-", "Unallocated", "-"
            )
        else:
            lbl = f" ({seg.label})" if seg.label else ""
            tag = f" [{seg.pending_tag}]" if seg.pending_tag else ""
            name_txt = f"/dev/{seg.name}{lbl}{tag}"
            fs_txt = (seg.fstype or "RAW").upper()
            if seg.fs_used is not None and seg.size > 0:
                pct = min(100, round((seg.fs_used / seg.size) * 100))
                used_txt = f"{format_bytes(seg.fs_used)} ({pct}%)"
            else:
                used_txt = "-"
            flag_txt = ", ".join(seg.flags) if seg.flags else "Primary"
            if seg.mountpoints:
                stat_txt = ", ".join(seg.mountpoints)
            elif seg.is_virtual:
                stat_txt = "Pending"
            else:
                stat_txt = "None"
            align_txt = "4K" if seg.aligned_4k else "Unaligned"

        it = QTreeWidgetItem(
            [name_txt, fs_txt, seg.size_human, used_txt, flag_txt, stat_txt, align_txt]
        )
        it.setTextAlignment(2, r_al)
        it.setTextAlignment(3, r_al)
        it.setData(0, ROLE_DISK, disk.name)
        it.setData(0, ROLE_PART, seg)
        col_hex = fs_stripe_color(seg.fstype, seg.is_unallocated, disk.is_system)
        it.setData(1, ROLE_COLOR_HEX, col_hex)
        if seg.is_unallocated:
            muted = QBrush(QColor(PALETTE["text_muted"]))
            for c in range(len(COLUMNS)):
                it.setForeground(c, muted)
        elif seg.pending_tag:
            it.setForeground(0, QBrush(QColor(PALETTE["warning"])))
        elif not seg.aligned_4k:
            it.setForeground(6, QBrush(QColor(PALETTE["warning"])))
        return it

    def select_item(self, disk_name: str, part: PartitionInfo | None) -> None:
        self._suppress = True
        for i in range(self.tree.topLevelItemCount()):
            d_it = self.tree.topLevelItem(i)
            if d_it is None or d_it.data(0, ROLE_DISK) != disk_name:
                continue
            if part is None:
                self.tree.setCurrentItem(d_it)
                break
            for j in range(d_it.childCount()):
                c_it = d_it.child(j)
                if c_it is None:
                    continue
                seg = c_it.data(0, ROLE_PART)
                if isinstance(seg, PartitionInfo) and (
                    seg.is_unallocated == part.is_unallocated
                    and seg.start_b == part.start_b
                    and seg.name == part.name
                ):
                    self.tree.setCurrentItem(c_it)
                    break
            break
        self._suppress = False

    def _on_current_changed(
        self, curr: QTreeWidgetItem | None, _prev: QTreeWidgetItem | None
    ) -> None:
        if self._suppress or curr is None:
            return
        dname = curr.data(0, ROLE_DISK)
        if dname:
            self.selectionChanged.emit(str(dname), curr.data(0, ROLE_PART))

    def _on_context_menu(self, pos: QPoint) -> None:
        it = self.tree.itemAt(pos)
        if it is None:
            return
        self.tree.setCurrentItem(it)
        dname = it.data(0, ROLE_DISK)
        if dname:
            vp = self.tree.viewport()
            gp = vp.mapToGlobal(pos) if vp is not None else self.tree.mapToGlobal(pos)
            self.contextMenuRequested.emit(str(dname), it.data(0, ROLE_PART), gp)

    def _on_double_clicked(self, it: QTreeWidgetItem, _col: int) -> None:
        dname = it.data(0, ROLE_DISK)
        if dname:
            self.itemActivated.emit(str(dname), it.data(0, ROLE_PART))
