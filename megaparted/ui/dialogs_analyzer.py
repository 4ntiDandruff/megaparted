"""AOMEI Disk Space Analyzer dialog with warm amber % of Parent bar & Details/Large Files tabs."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QModelIndex, QRect, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from megaparted.core.errors import DiskEngineError
from megaparted.core.models import format_bytes, format_dec_id, format_int_id
from megaparted.core.ops_freeup import SpaceNode, find_large_files, scan_disk_space
from megaparted.ui.dialogs_base import MetricCard, ThemedDialog
from megaparted.ui.palette import PALETTE

ROLE_PCT = Qt.ItemDataRole.UserRole + 10


class _AmberPctDelegate(QStyledItemDelegate):
    """Draws AOMEI Disk Space Analyzer warm amber-orange (#FFCC80) % of Parent progress bar."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        pct = index.data(ROLE_PCT)
        if pct is None:
            super().paint(painter, option, index)
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = option.rect.adjusted(4, 5, -4, -5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PALETTE["analyzer_bar_bg"]))
        painter.drawRoundedRect(r, 4, 4)
        fill_w = max(2, round(r.width() * max(0.0, min(100.0, float(pct))) / 100.0))
        painter.setBrush(QColor(PALETTE["analyzer_bar"]))
        painter.drawRoundedRect(QRect(r.x(), r.y(), fill_w, r.height()), 4, 4)
        painter.setPen(QColor(PALETTE["text_primary"]))
        painter.drawText(r, Qt.AlignmentFlag.AlignCenter, f"{format_dec_id(float(pct), 1)}%")
        painter.restore()


class DiskSpaceAnalyzerDialog(ThemedDialog):
    """AOMEI Disk Space Analyzer with 4 KPI cards, Details tree (% of Parent) & Large Files tab."""

    def __init__(self, initial_dir: str = "", parent: QWidget | None = None) -> None:
        super().__init__("Disk Space Analyzer", width=720, parent=parent)
        self.add_header(
            "Disk Space Analyzer",
            "Analyze folder & file sizes with % of Parent usage bars.",
            icon_key="analyzer",
        )

        bar = QHBoxLayout()
        self.edit_dir = QLineEdit(initial_dir or str(Path.home()))
        b_pick = QPushButton("Browse")
        b_pick.clicked.connect(self._browse)
        b_scan = QPushButton("Scan")
        b_scan.setObjectName("primaryBtn")
        b_scan.clicked.connect(self.run_scan)
        bar.addWidget(QLabel("Folder:"))
        bar.addWidget(self.edit_dir, 1)
        bar.addWidget(b_pick)
        bar.addWidget(b_scan)
        self.body.addLayout(bar)

        kpi = QHBoxLayout()
        kpi.setSpacing(8)
        self.card_total = MetricCard("Scanned Size", "-")
        self.card_folders = MetricCard("Folders", "-")
        self.card_files = MetricCard("Files", "-")
        for c in (self.card_total, self.card_folders, self.card_files):
            kpi.addWidget(c, 1)
        self.body.addLayout(kpi)

        self.tabs = QTabWidget()
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Name", "Size", "% of Parent", "Items"])
        self.tree.setItemDelegateForColumn(2, _AmberPctDelegate(self.tree))
        if hdr := self.tree.header():
            hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            hdr.resizeSection(1, 110)
            hdr.resizeSection(2, 130)
            hdr.resizeSection(3, 90)
        self.tree.setMinimumHeight(250)
        self.tabs.addTab(self.tree, "Details")

        self.large_tree = QTreeWidget()
        self.large_tree.setColumnCount(2)
        self.large_tree.setHeaderLabels(["File Path", "Size"])
        if lhdr := self.large_tree.header():
            lhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            lhdr.resizeSection(1, 110)
        self.tabs.addTab(self.large_tree, "Large Files")
        self.body.addWidget(self.tabs)
        self.lbl_status = QLabel("Ready to analyze.")
        self.lbl_status.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_status)
        self.add_footer("Close", "")

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Folder to Analyze", self.edit_dir.text())
        if d:
            self.edit_dir.setText(d)

    def run_scan(self) -> None:
        target = self.edit_dir.text().strip()
        if not target or not Path(target).is_dir():
            self.lbl_status.setText(f"Folder not found: {target or '(empty)'}")
            return
        try:
            node = scan_disk_space(target, max_depth=3)
            large = find_large_files([target], min_bytes=1024 * 1024, limit=100)
        except (DiskEngineError, OSError) as exc:
            self.lbl_status.setText(str(exc))
            return
        self.lbl_status.setText(f"Analyzed {target} ({format_bytes(node.size_b)}).")
        self.card_total.set_value(format_bytes(node.size_b))
        self.card_folders.set_value(format_int_id(node.folders_count))
        self.card_files.set_value(format_int_id(node.files_count))

        self.tree.clear()
        root_it = self._to_item(node)
        self.tree.addTopLevelItem(root_it)
        root_it.setExpanded(True)

        self.large_tree.clear()
        for fp, sz in large:
            self.large_tree.addTopLevelItem(QTreeWidgetItem([str(fp), format_bytes(sz)]))

    def _to_item(self, node: SpaceNode) -> QTreeWidgetItem:
        items_s = f"{format_int_id(node.files_count)} files" if node.is_dir else "File"
        it = QTreeWidgetItem([node.name, format_bytes(node.size_b), "", items_s])
        it.setData(2, ROLE_PCT, node.pct_parent)
        for ch in node.children[:60]:
            it.addChild(self._to_item(ch))
        return it
