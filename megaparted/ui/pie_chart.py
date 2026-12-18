"""Flat matte AOMEI right-sidebar partition usage pie chart & target summary card."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPaintEvent
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from megaparted.core.models import DiskInfo, PartitionInfo, format_pttype
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.palette import PALETTE


class UsagePieWidget(QWidget):
    """Compact solid matte pie chart for partition used/free ratio in the right sidebar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.used_ratio: float | None = None
        self.is_unallocated = False
        self.setFixedSize(64, 64)

    def set_usage(self, used_ratio: float | None, is_unallocated: bool = False) -> None:
        """Update ratio (0.0..1.0 or None) and unallocated state, then repaint."""
        self.is_unallocated = is_unallocated
        self.used_ratio = None if used_ratio is None else max(0.0, min(1.0, used_ratio))
        self.update()

    def paintEvent(self, event: QPaintEvent | None) -> None:
        _ = event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)

        rect = QRectF(4.0, 4.0, float(self.width() - 8), float(self.height() - 8))
        if self.is_unallocated:
            p.setBrush(QColor(PALETTE["fs_unalloc"]))
            p.drawEllipse(rect)
            inner = QRectF(18.0, 18.0, float(self.width() - 36), float(self.height() - 36))
            p.setBrush(QColor(PALETTE["bg_panel"]))
            p.drawEllipse(inner)
            p.end()
            return

        p.setBrush(QColor(PALETTE["bg_track"]))
        p.drawEllipse(rect)

        ratio = self.used_ratio
        if ratio is not None and ratio > 0.0:
            used_col = PALETTE["bar_critical"] if ratio >= 0.90 else PALETTE["bar_selected"]
            p.setBrush(QColor(used_col))
            span_angle = -round(ratio * 360 * 16) or -16
            p.drawPie(rect, 90 * 16, span_angle)

        inner = QRectF(21.0, 21.0, float(self.width() - 42), float(self.height() - 42))
        p.setBrush(QColor(PALETTE["bg_panel"]))
        p.drawEllipse(inner)
        p.end()


class SidebarSummaryCard(QFrame):
    """Top right-sidebar card showing Pie/Disk graphic, summary text & Properties button."""

    propertiesClicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("targetCard")
        vl = QVBoxLayout(self)
        vl.setContentsMargins(10, 10, 10, 10)
        vl.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.pie_chart = UsagePieWidget()
        self.pie_chart.hide()
        self.target_icon = QLabel()
        self.target_icon.setFixedSize(48, 48)
        self.target_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(self.pie_chart)
        top.addWidget(self.target_icon)

        col = QVBoxLayout()
        col.setSpacing(2)
        self.lbl_target = QLabel("No selection")
        self.lbl_target.setStyleSheet("font-weight: 700; font-size: 13px;")
        self.lbl_target.setWordWrap(True)
        self.lbl_target_meta = QLabel("Select a disk or partition")
        self.lbl_target_meta.setObjectName("mutedLabel")
        self.lbl_target_meta.setWordWrap(True)
        col.addWidget(self.lbl_target)
        col.addWidget(self.lbl_target_meta)
        col.addStretch(1)
        top.addLayout(col, 1)
        vl.addLayout(top)

        self.btn_properties = QPushButton("  Properties")
        self.btn_properties.setObjectName("sidebarPropBtn")
        self.btn_properties.setIcon(make_icon("info", PALETTE["accent"], 15))
        self.btn_properties.setIconSize(icon_size(15))
        self.btn_properties.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_properties.clicked.connect(self.propertiesClicked.emit)
        vl.addWidget(self.btn_properties)

    def update_target(self, disk: DiskInfo | None, part: PartitionInfo | None) -> None:
        """Update Pie/Disk graphic, title, capacity meta & Properties button label."""
        if disk is None:
            self.pie_chart.hide()
            self.target_icon.show()
            self.target_icon.setPixmap(make_icon("disk", PALETTE["text_muted"], 34).pixmap(34, 34))
            self.lbl_target.setText("No disk selected")
            self.lbl_target_meta.setText("Select a disk or partition")
            self.btn_properties.setEnabled(False)
            self.btn_properties.setText("  Properties")
            return

        self.btn_properties.setEnabled(True)
        meta_col = PALETTE["danger"] if disk.is_system else PALETTE["text_secondary"]
        if part is None:
            self.pie_chart.hide()
            self.target_icon.show()
            is_usb = (disk.tran or "").lower() == "usb"
            ic = "shield" if disk.is_system else ("usb" if is_usb else "disk")
            col = PALETTE["danger"] if disk.is_system else PALETTE["accent"]
            self.target_icon.setPixmap(make_icon(ic, col, 36).pixmap(36, 36))
            self.lbl_target.setText(f"/dev/{disk.name}")
            pt = format_pttype(disk.pttype)
            self.lbl_target_meta.setText(
                "OS Disk - Read-Only" if disk.is_system else f"{pt} · {disk.size_human}"
            )
            self.btn_properties.setText("  Properties & Health")
        elif part.is_unallocated:
            self.target_icon.hide()
            self.pie_chart.show()
            self.pie_chart.set_usage(None, True)
            self.lbl_target.setText("Unallocated Space")
            self.lbl_target_meta.setText(f"/dev/{disk.name} · {part.size_human}")
            self.btn_properties.setText("  Properties")
        else:
            self.target_icon.hide()
            self.pie_chart.show()
            ratio = part.fs_used / part.size if part.fs_used is not None and part.size > 0 else None
            self.pie_chart.set_usage(ratio, False)
            fs = (part.fstype or "RAW").upper()
            free_pct = f" ({100 - round(ratio * 100)}% free)" if ratio is not None else ""
            lock = " · OS Locked" if disk.is_system else ""
            self.lbl_target.setText(f"/dev/{part.name}")
            self.lbl_target_meta.setText(f"{fs} · {part.size_human}{free_pct}{lock}")
            self.btn_properties.setText("  Properties")
        self.lbl_target_meta.setStyleSheet(f"font-size: 12px; color: {meta_col};")
