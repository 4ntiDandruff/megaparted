#!/usr/bin/env python3
"""
MegaParted - Modern Linux Disk Utility (Apple / macOS HIG Fluid & Organic Craft)
100% Native Linux PyQt6 GUI - Zero Browser, Zero Webview, Zero HTTP Server

Style Overhaul (Eliminating Rigidity / "Anti-Kaku"):
- Organic Nested Architecture (Squircle Cards with concentric rounded corners)
- Custom Rendered Sidebar Delegate:
  * Floating card-like drive items with pill status badges
  * High-res monochrome vector storage icons with soft circular backplates
  * Fluid hover & selection state with soft tactile pill accent
- Fluid Partition Bar (Apple Disk Utility Style):
  * Segmented storage bar with rounded individual pills (10px height, 6px spacing)
  * Proportional segment labeling with subtle dot legend
- Native Fluid Action Bar:
  * Pill buttons (rounded-full) with subtle hover physics
  * High-contrast primary action pill (Terapkan Operasi)
- Soft macOS-Style Key-Value Grid:
  * Minimalist dividers, refined font weights, ample breathing room
"""
import sys
import os

if not os.environ.get("WAYLAND_DISPLAY") and os.path.exists(f"/run/user/{os.getuid()}/wayland-0"):
    os.environ["WAYLAND_DISPLAY"] = "wayland-0"
if not os.environ.get("XDG_RUNTIME_DIR"):
    os.environ["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
if not os.environ.get("QT_QPA_PLATFORM"):
    os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"

from PyQt6 import QtGui, QtSvg
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QRect, QRectF, QSize, QByteArray
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QBrush, QPixmap, QIcon, QPainterPath
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QSplitter, QListWidget, QListWidgetItem, QLabel, QPushButton,
    QDialog, QLineEdit, QComboBox, QSpinBox, QMessageBox,
    QProgressBar, QTextEdit, QFrame, QSizePolicy, QStyledItemDelegate, QStyle
)

import disk_engine

# --- ICONS (MINIMALIST VECTOR SVG - LIGHT 1.5PX STROKE) ---
SVG_ICONS = {
    "disk": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>''',
    "usb": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="10" width="10" height="11" rx="2.5"/><path d="M9 10V4.5A1.5 1.5 0 0 1 10.5 3h3A1.5 1.5 0 0 1 15 4.5V10"/><circle cx="11" cy="6" r="0.75" fill="{color}"/><circle cx="13" cy="6" r="0.75" fill="{color}"/></svg>''',
    "format": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="m7 21-4.3-4.3c-1-1-1-2.5 0-3.4l9.6-9.6c1-1 2.5-1 3.4 0l5.6 5.6c1 1 1 2.5 0 3.4L13 21"/><path d="M22 21H7"/><path d="m5 11 9 9"/></svg>''',
    "resize": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>''',
    "plus": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>''',
    "trash": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>''',
    "tag": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>''',
    "refresh": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.2"/></svg>''',
    "check": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>''',
    "wipe": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/></svg>'''
}

def render_svg_icon(name: str, color: str = "#94a3b8", size: int = 18) -> QIcon:
    raw_svg = SVG_ICONS.get(name, SVG_ICONS["disk"]).format(color=color)
    renderer = QtSvg.QSvgRenderer(QByteArray(raw_svg.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


# --- PALET WARNA ORGANIK APPLE-STYLE ---
FS_COLORS = {
    "fat32": "#0284c7",       # Sky Blue 600
    "vfat": "#0284c7",
    "ntfs": "#2563eb",        # Royal Blue 600
    "ext4": "#059669",        # Emerald 600
    "exfat": "#0d9488",       # Teal 600
    "btrfs": "#6366f1",       # Indigo 500
    "swap": "#d97706",        # Amber 600
    "unallocated": "#27272a", # Zinc 800 (Free space)
    "raw": "#3f3f46"          # Zinc 700
}

def get_fs_color(fs_type: str, is_unallocated: bool = False) -> str:
    if is_unallocated:
        return FS_COLORS["unallocated"]
    return FS_COLORS.get((fs_type or "").lower(), FS_COLORS["raw"])


# --- CUSTOM DRIVE LIST ITEM DELEGATE (ORGANIC APPLE-LIKE SIDEBAR) ---
class DriveItemDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        w = option.widget.width() - 16 if option.widget else 250
        return QSize(w, 64)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = option.rect.adjusted(6, 4, -6, -4)
        is_selected = option.state & QStyle.StateFlag.State_Selected
        is_hover = option.state & QStyle.StateFlag.State_MouseOver

        d = index.data(Qt.ItemDataRole.UserRole) or {}
        is_usb = d.get("is_usb", False)
        is_sys = d.get("is_system", False)
        name = d.get("name", "").upper()
        size = d.get("size_human", "")
        model = d.get("model") or "Physical Drive"

        # Background Pill Card
        bg_path = QPainterPath()
        bg_path.addRoundedRect(QRectF(rect), 10, 10)

        if is_selected:
            painter.fillPath(bg_path, QColor("#1c1c22"))
            painter.setPen(QPen(QColor("#38bdf8" if is_usb else "#52525b"), 1.25))
            painter.drawPath(bg_path)
        elif is_hover:
            painter.fillPath(bg_path, QColor("#151518"))
            painter.setPen(QPen(QColor("#27272a"), 1))
            painter.drawPath(bg_path)
        else:
            painter.fillPath(bg_path, QColor("#0d0d10"))
            painter.setPen(QPen(QColor("#18181b"), 1))
            painter.drawPath(bg_path)

        # Icon Circular Backplate
        icon_cx = rect.left() + 26
        icon_cy = rect.top() + rect.height() // 2
        plate_rect = QRectF(icon_cx - 16, icon_cy - 16, 32, 32)
        plate_path = QPainterPath()
        plate_path.addRoundedRect(plate_rect, 8, 8)
        plate_color = QColor("#0369a1") if (is_usb and is_selected) else QColor("#1e1e24")
        painter.fillPath(plate_path, plate_color)

        # Icon Vector
        icon_svg = render_svg_icon("usb" if is_usb else "disk", "#38bdf8" if is_usb else "#a1a1aa", 18)
        icon_svg.paint(painter, int(icon_cx - 9), int(icon_cy - 9), 18, 18)

        # Text: Drive Name & Size
        text_x = rect.left() + 52
        f_title = QFont("Ubuntu Sans", 10, QFont.Weight.Medium)
        painter.setFont(f_title)
        painter.setPen(QColor("#ffffff" if is_selected else "#e4e4e7"))
        painter.drawText(text_x, rect.top() + 22, f"{name}")

        # Size pill
        f_size = QFont("Ubuntu Sans", 9)
        painter.setFont(f_size)
        painter.setPen(QColor("#94a3b8" if is_selected else "#71717a"))
        painter.drawText(text_x + 65, rect.top() + 22, f"•  {size}")

        # Text: Model subtitle
        f_sub = QFont("Ubuntu Sans", 9)
        painter.setFont(f_sub)
        painter.setPen(QColor("#a1a1aa" if is_selected else "#52525b"))
        elided_model = painter.fontMetrics().elidedText(model, Qt.TextElideMode.ElideRight, rect.width() - 65)
        painter.drawText(text_x, rect.top() + 42, elided_model)

        painter.restore()


# --- SEGMENTED FLUID PARTITION BAR (APPLE DISK UTILITY INSPIRED) ---
class GnomePartitionBar(QWidget):
    partitionSelected = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.partitions = []
        self.selected_partition = None
        self.setMinimumHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def set_layout(self, partitions: list, selected=None):
        self.partitions = partitions or []
        self.selected_partition = selected if selected in self.partitions else (self.partitions[0] if self.partitions else None)
        self.update()

    def select_partition(self, part):
        self.selected_partition = part
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        gap = 4
        bar_h = 32 # Ketebalan balok utama
        bar_y = 6

        if not self.partitions:
            bg_path = QPainterPath()
            bg_path.addRoundedRect(QRectF(0, bar_y, w, bar_h), 6, 6)
            painter.fillPath(bg_path, QColor("#18181b"))
            painter.setPen(QColor("#71717a"))
            painter.setFont(QFont("Ubuntu Sans", 9))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Tidak ada data partisi pada drive ini")
            return

        total_bytes = sum(max(p.get("size", 1), 1) for p in self.partitions)
        usable_w = w - (gap * (len(self.partitions) - 1))
        current_x = 0

        for i, p in enumerate(self.partitions):
            p_size = max(p.get("size", 1), 1)
            p_w = int((p_size / total_bytes) * usable_w)
            if i == len(self.partitions) - 1:
                p_w = w - current_x
            if p_w <= 0:
                continue

            rect = QRectF(current_x, bar_y, p_w, bar_h)
            is_unalloc = p.get("is_unallocated", False)
            is_sel = (self.selected_partition == p)

            fs = p.get("fstype", "")
            base_col = QColor(get_fs_color(fs, is_unalloc))

            # Segmented Squircle Block
            seg_path = QPainterPath()
            seg_path.addRoundedRect(rect, 6, 6)

            painter.save()
            painter.fillPath(seg_path, base_col)

            # Pola Unallocated Space
            if is_unalloc:
                hatch_pen = QPen(QColor("#3f3f46"), 1)
                painter.setPen(hatch_pen)
                for step in range(-bar_h, int(p_w) + bar_h, 8):
                    painter.drawLine(int(current_x + step), bar_y, int(current_x + step + bar_h), bar_y + bar_h)

            # Border Seleksi Halus
            if is_sel:
                painter.setPen(QPen(QColor("#ffffff"), 1.75))
                painter.drawPath(seg_path)
            else:
                painter.setPen(QPen(QColor("#27272a"), 0.75))
                painter.drawPath(seg_path)

            # Label di bawah bar
            name_text = p.get("name", "Part")
            size_text = p.get("size_human", "")
            
            f_lbl = QFont("Ubuntu Sans", 8, QFont.Weight.Medium if is_sel else QFont.Weight.Normal)
            painter.setFont(f_lbl)
            painter.setPen(QColor("#38bdf8" if is_sel else "#a1a1aa"))
            
            dot_color = base_col if not is_unalloc else QColor("#52525b")
            painter.setBrush(dot_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPoint(int(current_x + 4), bar_y + bar_h + 14), 3, 3)

            painter.setPen(QColor("#e4e4e7" if is_sel else "#71717a"))
            label_w = max(p_w, 80)
            painter.drawText(QRectF(current_x + 12, bar_y + bar_h + 6, label_w, 16),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             f"{name_text} ({size_text})")

            painter.restore()
            current_x += p_w + gap

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.partitions:
            w = self.width()
            gap = 4
            total_bytes = sum(max(p.get("size", 1), 1) for p in self.partitions)
            usable_w = w - (gap * (len(self.partitions) - 1))
            current_x = 0
            x_click = event.pos().x()

            for i, p in enumerate(self.partitions):
                p_size = max(p.get("size", 1), 1)
                p_w = int((p_size / total_bytes) * usable_w)
                if i == len(self.partitions) - 1:
                    p_w = w - current_x
                if current_x <= x_click <= current_x + p_w:
                    self.selected_partition = p
                    self.update()
                    self.partitionSelected.emit(p)
                    break
                current_x += p_w + gap


# --- DIALOG-DIALOG OPERASI NATIVE (FORMAT, RESIZE, LABEL, CREATE) ---
class ModernDialog(QDialog):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setStyleSheet("""
            QDialog {
                background-color: #121215;
                color: #fafafa;
                font-family: 'Ubuntu Sans', 'IBM Plex Sans', sans-serif;
            }
            QLabel {
                color: #a1a1aa;
                font-size: 13px;
            }
            QLineEdit, QComboBox, QSpinBox {
                background-color: #18181b;
                border: 1px solid #27272a;
                border-radius: 8px;
                padding: 8px 12px;
                color: #ffffff;
                font-size: 13px;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1px solid #38bdf8;
            }
            QPushButton {
                background-color: #18181b;
                border: 1px solid #27272a;
                border-radius: 8px;
                padding: 8px 16px;
                color: #e4e4e7;
                font-size: 13px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #27272a;
                color: #ffffff;
            }
            QPushButton#primaryBtn {
                background-color: #0284c7;
                border: 1px solid #0369a1;
                color: #ffffff;
                font-weight: 600;
            }
            QPushButton#primaryBtn:hover {
                background-color: #0369a1;
            }
        """)

class FormatDialog(ModernDialog):
    def __init__(self, part_data: dict, parent=None):
        super().__init__(f"Format Partition - {part_data['name']}", parent)
        self.setFixedWidth(380)
        self.part_data = part_data

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        info_lbl = QLabel(f"Partisi Terpilih: <b style='color:#ffffff;'>/dev/{part_data['name']}</b> ({part_data.get('size_human', '')})")
        layout.addWidget(info_lbl)

        layout.addWidget(QLabel("Partition Label:"))
        self.label_edit = QLineEdit(self)
        self.label_edit.setText(part_data.get("label") or "FLASHDISK")
        layout.addWidget(self.label_edit)

        layout.addWidget(QLabel("File System:"))
        self.fs_combo = QComboBox(self)
        self.fs_combo.addItems(["fat32", "exfat", "ntfs", "ext4"])
        layout.addWidget(self.fs_combo)

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Tambah ke Antrean", self)
        ok_btn.setObjectName("primaryBtn")
        ok_btn.clicked.connect(self.accept)
        btn_box.addWidget(cancel_btn)
        btn_box.addWidget(ok_btn)
        layout.addLayout(btn_box)

    def get_data(self):
        return {
            "label": self.label_edit.text().strip() or "PARTISI",
            "fsType": self.fs_combo.currentText()
        }

class CreatePartitionDialog(ModernDialog):
    def __init__(self, free_data: dict, parent=None):
        super().__init__("Buat Partisi Baru di Free Space", parent)
        self.setFixedWidth(400)
        self.free_data = free_data
        self.max_mb = int(free_data.get("size", 1048576) / (1024 * 1024))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        layout.addWidget(QLabel(f"Ruang Bebas Tersedia: <b style='color:#ffffff;'>{free_data.get('size_human', '')}</b>"))

        layout.addWidget(QLabel("Ukuran Partisi Baru (MB):"))
        self.size_spin = QSpinBox(self)
        self.size_spin.setRange(10, max(10, self.max_mb))
        self.size_spin.setValue(max(10, self.max_mb))
        layout.addWidget(self.size_spin)

        layout.addWidget(QLabel("File System:"))
        self.fs_combo = QComboBox(self)
        self.fs_combo.addItems(["fat32", "exfat", "ntfs", "ext4"])
        layout.addWidget(self.fs_combo)

        layout.addWidget(QLabel("Label Partisi:"))
        self.label_edit = QLineEdit(self)
        self.label_edit.setText("PARTISI_BARU")
        layout.addWidget(self.label_edit)

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Tambah ke Antrean", self)
        ok_btn.setObjectName("primaryBtn")
        ok_btn.clicked.connect(self.accept)
        btn_box.addWidget(cancel_btn)
        btn_box.addWidget(ok_btn)
        layout.addLayout(btn_box)

    def get_data(self):
        return {
            "sizeMb": self.size_spin.value(),
            "fsType": self.fs_combo.currentText(),
            "label": self.label_edit.text().strip() or "PARTISI_BARU"
        }

class ResizeDialog(ModernDialog):
    def __init__(self, part_data: dict, parent=None):
        super().__init__(f"Resize Partition - {part_data['name']}", parent)
        self.setFixedWidth(380)
        self.part_data = part_data
        curr_mb = int(part_data.get("size", 1048576) / (1024 * 1024))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        layout.addWidget(QLabel(f"Partisi: <b style='color:#ffffff;'>/dev/{part_data['name']}</b> ({part_data.get('size_human', '')})"))
        layout.addWidget(QLabel("Kapasitas Baru (MB):"))

        self.size_spin = QSpinBox(self)
        self.size_spin.setRange(20, curr_mb * 2)
        self.size_spin.setValue(curr_mb)
        layout.addWidget(self.size_spin)

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Tambah ke Antrean", self)
        ok_btn.setObjectName("primaryBtn")
        ok_btn.clicked.connect(self.accept)
        btn_box.addWidget(cancel_btn)
        btn_box.addWidget(ok_btn)
        layout.addLayout(btn_box)

    def get_size_mb(self):
        return self.size_spin.value()

class ChangeLabelDialog(ModernDialog):
    def __init__(self, part_data: dict, parent=None):
        super().__init__(f"Ganti Label - {part_data['name']}", parent)
        self.setFixedWidth(360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        layout.addWidget(QLabel(f"Partisi: <b style='color:#ffffff;'>/dev/{part_data['name']}</b> ({part_data.get('fstype', '').upper()})"))
        layout.addWidget(QLabel("Label Baru:"))
        self.label_edit = QLineEdit(self)
        self.label_edit.setText(part_data.get("label") or "")
        layout.addWidget(self.label_edit)

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Tambah ke Antrean", self)
        ok_btn.setObjectName("primaryBtn")
        ok_btn.clicked.connect(self.accept)
        btn_box.addWidget(cancel_btn)
        btn_box.addWidget(ok_btn)
        layout.addLayout(btn_box)

    def get_label(self):
        return self.label_edit.text().strip()


# --- APLIKASI UTAMA (ORGANIC APPLE-INSPIRED CRAFT) ---
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MegaParted")
        self.resize(1120, 720)
        self.setMinimumSize(960, 620)

        self.disks = []
        self.selected_disk = None
        self.selected_part = None
        self.pending_ops = []

        self.setup_ui_theme()
        self.init_layout()
        self.refresh_disks()

    def setup_ui_theme(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #000000;
                font-family: 'Ubuntu Sans', 'IBM Plex Sans', sans-serif;
            }
            QWidget {
                color: #fafafa;
                font-family: 'Ubuntu Sans', 'IBM Plex Sans', sans-serif;
            }
            /* SIDEBAR DRIVE LIST */
            QListWidget#driveList {
                background-color: #000000;
                border: none;
                border-right: 1px solid #18181b;
                outline: none;
                padding: 6px;
            }
            /* SQUIRCLE CARDS (DOUBLE-BEZEL ARCHITECTURE) */
            QFrame.bentoCard {
                background-color: #09090b;
                border: 1px solid #1c1c20;
                border-radius: 12px;
            }
            /* ACTION PILL BUTTONS */
            QPushButton.toolBtn {
                background-color: #121215;
                border: 1px solid #202024;
                border-radius: 16px;
                padding: 7px 16px;
                color: #d4d4d8;
                font-size: 13px;
                font-weight: 500;
            }
            QPushButton.toolBtn:hover {
                background-color: #1c1c22;
                border-color: #38bdf8;
                color: #ffffff;
            }
            QPushButton.toolBtn:disabled {
                background-color: #09090b;
                border-color: #18181b;
                color: #3f3f46;
            }
            QPushButton#primaryAction {
                background-color: #0284c7;
                border: 1px solid #0369a1;
                border-radius: 16px;
                padding: 8px 18px;
                color: #ffffff;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#primaryAction:hover {
                background-color: #0369a1;
            }
            QPushButton#primaryAction:disabled {
                background-color: #121215;
                border-color: #1c1c20;
                color: #52525b;
            }
            QPushButton#dangerAction {
                background-color: #1c1214;
                border: 1px solid #361719;
                border-radius: 16px;
                padding: 7px 16px;
                color: #f87171;
                font-size: 13px;
                font-weight: 500;
            }
            QPushButton#dangerAction:hover {
                background-color: #451a1c;
                border-color: #ef4444;
                color: #ffffff;
            }
            QPushButton#dangerAction:disabled {
                background-color: #09090b;
                border-color: #18181b;
                color: #3f3f46;
            }
        """)

    def init_layout(self):
        main_widget = QWidget(self)
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setHandleWidth(1)

        # ==========================================
        # 1. SIDEBAR KIRI (ORGANIC DRIVES LIST)
        # ==========================================
        sidebar = QWidget(splitter)
        sidebar.setMinimumWidth(280)
        sidebar.setMaximumWidth(340)
        sidebar.setStyleSheet("background-color: #000000;")
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 16, 14, 16)
        sb_layout.setSpacing(10)

        # Brand Header
        brand_box = QHBoxLayout()
        lbl_app = QLabel("<b>MegaParted</b>", sidebar)
        lbl_app.setStyleSheet("font-size: 16px; color: #ffffff; letter-spacing: 0.3px;")
        btn_refresh = QPushButton(sidebar)
        btn_refresh.setIcon(render_svg_icon("refresh", "#a1a1aa", 14))
        btn_refresh.setFixedSize(28, 28)
        btn_refresh.setToolTip("Pindai Ulang Drive")
        btn_refresh.setStyleSheet("background: #09090b; border: 1px solid #1c1c20; border-radius: 14px;")
        btn_refresh.clicked.connect(self.refresh_disks)
        brand_box.addWidget(lbl_app)
        brand_box.addStretch()
        brand_box.addWidget(btn_refresh)
        sb_layout.addLayout(brand_box)

        # Section Header
        lbl_drives_title = QLabel("PHYSICAL DRIVES", sidebar)
        lbl_drives_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #52525b; letter-spacing: 0.8px; margin-top: 4px;")
        sb_layout.addWidget(lbl_drives_title)

        # Drive List dengan Custom Delegate
        self.drive_list = QListWidget(sidebar)
        self.drive_list.setObjectName("driveList")
        self.drive_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.drive_delegate = DriveItemDelegate(self.drive_list)
        self.drive_list.setItemDelegate(self.drive_delegate)
        self.drive_list.itemClicked.connect(self.on_drive_item_clicked)
        sb_layout.addWidget(self.drive_list)

        # Pending Queue Box (Bottom Island)
        self.queue_card = QFrame(sidebar)
        self.queue_card.setStyleSheet("background-color: #09090b; border: 1px solid #1c1c20; border-radius: 12px; padding: 10px;")
        q_layout = QVBoxLayout(self.queue_card)
        q_layout.setContentsMargins(8, 8, 8, 8)
        q_layout.setSpacing(8)

        self.lbl_queue_status = QLabel("0 Operasi Menunggu", self.queue_card)
        self.lbl_queue_status.setStyleSheet("color: #71717a; font-size: 12px; font-weight: 500;")
        q_layout.addWidget(self.lbl_queue_status)

        self.btn_apply = QPushButton("Terapkan Operasi", self.queue_card)
        self.btn_apply.setObjectName("primaryAction")
        self.btn_apply.setIcon(render_svg_icon("check", "#ffffff", 14))
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self.on_apply_operations)
        q_layout.addWidget(self.btn_apply)

        sb_layout.addWidget(self.queue_card)
        splitter.addWidget(sidebar)

        # ==========================================
        # 2. MAIN WORKSPACE (KANAN - SINGLE DRIVE FOCUS)
        # ==========================================
        right_container = QWidget(splitter)
        right_container.setStyleSheet("background-color: #000000;")
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(28, 20, 28, 20)
        right_layout.setSpacing(16)

        # --- A. DRIVE HEADER CARD ---
        self.card_drive_header = QFrame(right_container)
        self.card_drive_header.setProperty("class", "bentoCard")
        dh_layout = QHBoxLayout(self.card_drive_header)
        dh_layout.setContentsMargins(20, 18, 20, 18)
        dh_layout.setSpacing(16)

        self.lbl_drive_icon = QLabel(self.card_drive_header)
        self.lbl_drive_icon.setFixedSize(44, 44)
        dh_layout.addWidget(self.lbl_drive_icon)

        drive_info_v = QVBoxLayout()
        drive_info_v.setSpacing(4)
        self.lbl_drive_name = QLabel("Memuat Drive...", self.card_drive_header)
        self.lbl_drive_name.setStyleSheet("font-size: 18px; font-weight: 600; color: #ffffff;")
        self.lbl_drive_meta = QLabel("-", self.card_drive_header)
        self.lbl_drive_meta.setStyleSheet("font-size: 13px; color: #71717a;")
        drive_info_v.addWidget(self.lbl_drive_name)
        drive_info_v.addWidget(self.lbl_drive_meta)
        dh_layout.addLayout(drive_info_v)

        dh_layout.addStretch()

        self.btn_wipe_disk = QPushButton("Wipe Drive", self.card_drive_header)
        self.btn_wipe_disk.setObjectName("dangerAction")
        self.btn_wipe_disk.setIcon(render_svg_icon("wipe", "#f87171", 14))
        self.btn_wipe_disk.clicked.connect(self.on_wipe_disk_clicked)
        dh_layout.addWidget(self.btn_wipe_disk)

        right_layout.addWidget(self.card_drive_header)

        # --- B. PARTITION VISUAL BAR ---
        bar_container = QFrame(right_container)
        bar_container.setProperty("class", "bentoCard")
        bar_v = QVBoxLayout(bar_container)
        bar_v.setContentsMargins(20, 18, 20, 18)
        bar_v.setSpacing(14)

        bar_header_h = QHBoxLayout()
        lbl_volume_title = QLabel("VOLUMES & PARTITIONS", bar_container)
        lbl_volume_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #52525b; letter-spacing: 0.8px;")
        bar_header_h.addWidget(lbl_volume_title)
        bar_header_h.addStretch()
        self.lbl_part_count = QLabel("0 Partisi", bar_container)
        self.lbl_part_count.setStyleSheet("font-size: 12px; color: #71717a;")
        bar_header_h.addWidget(self.lbl_part_count)
        bar_v.addLayout(bar_header_h)

        # Native Fluid Partition Bar Widget
        self.part_bar = GnomePartitionBar(bar_container)
        self.part_bar.partitionSelected.connect(self.on_partition_selected)
        bar_v.addWidget(self.part_bar)

        # --- C. TACTILE ACTION PILL TOOLBAR ---
        act_box = QHBoxLayout()
        act_box.setSpacing(8)

        self.btn_format = QPushButton("Format", bar_container)
        self.btn_format.setProperty("class", "toolBtn")
        self.btn_format.setIcon(render_svg_icon("format", "#a1a1aa", 14))
        self.btn_format.clicked.connect(self.on_format_clicked)
        act_box.addWidget(self.btn_format)

        self.btn_create = QPushButton("Partisi Baru", bar_container)
        self.btn_create.setProperty("class", "toolBtn")
        self.btn_create.setIcon(render_svg_icon("plus", "#a1a1aa", 14))
        self.btn_create.clicked.connect(self.on_create_clicked)
        act_box.addWidget(self.btn_create)

        self.btn_resize = QPushButton("Resize", bar_container)
        self.btn_resize.setProperty("class", "toolBtn")
        self.btn_resize.setIcon(render_svg_icon("resize", "#a1a1aa", 14))
        self.btn_resize.clicked.connect(self.on_resize_clicked)
        act_box.addWidget(self.btn_resize)

        self.btn_label = QPushButton("Ganti Label", bar_container)
        self.btn_label.setProperty("class", "toolBtn")
        self.btn_label.setIcon(render_svg_icon("tag", "#a1a1aa", 14))
        self.btn_label.clicked.connect(self.on_label_clicked)
        act_box.addWidget(self.btn_label)

        self.btn_delete = QPushButton("Hapus", bar_container)
        self.btn_delete.setObjectName("dangerAction")
        self.btn_delete.setIcon(render_svg_icon("trash", "#f87171", 14))
        self.btn_delete.clicked.connect(self.on_delete_clicked)
        act_box.addWidget(self.btn_delete)

        act_box.addStretch()
        bar_v.addLayout(act_box)
        right_layout.addWidget(bar_container)

        # --- D. PARTITION DETAILS METRIC CARD (APPLE HIG STYLE) ---
        self.card_details = QFrame(right_container)
        self.card_details.setProperty("class", "bentoCard")
        det_layout = QVBoxLayout(self.card_details)
        det_layout.setContentsMargins(20, 18, 20, 18)
        det_layout.setSpacing(14)

        lbl_det_title = QLabel("PARTITION PROPERTIES", self.card_details)
        lbl_det_title.setStyleSheet("font-size: 11px; font-weight: 600; color: #52525b; letter-spacing: 0.8px;")
        det_layout.addWidget(lbl_det_title)

        grid_details = QGridLayout()
        grid_details.setHorizontalSpacing(36)
        grid_details.setVerticalSpacing(12)
        grid_details.setContentsMargins(4, 4, 4, 4)

        lbl_k1 = QLabel("Partition Device:", self.card_details)
        lbl_k1.setStyleSheet("color: #71717a; font-size: 13px;")
        self.val_part_name = QLabel("-", self.card_details)
        self.val_part_name.setStyleSheet("font-size: 13px; font-weight: 500; color: #ffffff;")

        lbl_k2 = QLabel("File System:", self.card_details)
        lbl_k2.setStyleSheet("color: #71717a; font-size: 13px;")
        self.val_part_fs = QLabel("-", self.card_details)
        self.val_part_fs.setStyleSheet("font-size: 13px; font-weight: 500; color: #38bdf8;")

        lbl_k3 = QLabel("Capacity:", self.card_details)
        lbl_k3.setStyleSheet("color: #71717a; font-size: 13px;")
        self.val_part_size = QLabel("-", self.card_details)
        self.val_part_size.setStyleSheet("font-size: 13px; font-weight: 500; color: #ffffff;")

        lbl_k4 = QLabel("Volume Label:", self.card_details)
        lbl_k4.setStyleSheet("color: #71717a; font-size: 13px;")
        self.val_part_label = QLabel("-", self.card_details)
        self.val_part_label.setStyleSheet("font-size: 13px; font-weight: 500; color: #ffffff;")

        lbl_k5 = QLabel("Mount Point:", self.card_details)
        lbl_k5.setStyleSheet("color: #71717a; font-size: 13px;")
        self.val_part_mount = QLabel("-", self.card_details)
        self.val_part_mount.setStyleSheet("font-size: 13px; font-weight: 500; color: #ffffff;")

        lbl_k6 = QLabel("Protection Status:", self.card_details)
        lbl_k6.setStyleSheet("color: #71717a; font-size: 13px;")
        self.val_part_status = QLabel("-", self.card_details)
        self.val_part_status.setStyleSheet("font-size: 13px; font-weight: 500;")

        # Kolom Kiri
        grid_details.addWidget(lbl_k1, 0, 0)
        grid_details.addWidget(self.val_part_name, 0, 1)
        grid_details.addWidget(lbl_k2, 1, 0)
        grid_details.addWidget(self.val_part_fs, 1, 1)
        grid_details.addWidget(lbl_k3, 2, 0)
        grid_details.addWidget(self.val_part_size, 2, 1)

        # Kolom Kanan
        grid_details.addWidget(lbl_k4, 0, 2)
        grid_details.addWidget(self.val_part_label, 0, 3)
        grid_details.addWidget(lbl_k5, 1, 2)
        grid_details.addWidget(self.val_part_mount, 1, 3)
        grid_details.addWidget(lbl_k6, 2, 2)
        grid_details.addWidget(self.val_part_status, 2, 3)
        grid_details.setColumnStretch(1, 1)
        grid_details.setColumnStretch(3, 1)

        det_layout.addLayout(grid_details)
        right_layout.addWidget(self.card_details)

        right_layout.addStretch()
        splitter.addWidget(right_container)
        splitter.setSizes([300, 820])

        main_layout.addWidget(splitter)

    # --- LOGIKA REFRESH & DATA POPULATION ---
    def refresh_disks(self):
        try:
            self.disks = disk_engine.scan_all_disks()
            self.populate_sidebar()
            if self.disks:
                target = next((d for d in self.disks if d.get("is_usb")), self.disks[0])
                self.select_disk_by_name(target["name"])
        except Exception as e:
            QMessageBox.critical(self, "Scan Error", f"Gagal membaca physical disk: {e}")

    def populate_sidebar(self):
        self.drive_list.clear()
        for d in self.disks:
            item = QListWidgetItem(self.drive_list)
            item.setData(Qt.ItemDataRole.UserRole, d)

    def on_drive_item_clicked(self, item):
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            self.select_disk(data)

    def select_disk_by_name(self, name: str):
        for i in range(self.drive_list.count()):
            item = self.drive_list.item(i)
            d = item.data(Qt.ItemDataRole.UserRole)
            if d and d.get("name") == name:
                self.drive_list.setCurrentItem(item)
                self.select_disk(d)
                break

    def select_disk(self, disk_data: dict):
        self.selected_disk = disk_data
        is_usb = disk_data.get("is_usb", False)
        is_sys = disk_data.get("is_system", False)
        name = disk_data.get("name", "")
        model = disk_data.get("model") or "Storage Drive"
        size = disk_data.get("size_human", "")
        pttype = (disk_data.get("pttype") or "Unknown").upper()

        # Update Header Card
        self.lbl_drive_icon.setPixmap(render_svg_icon("usb" if is_usb else "disk", "#38bdf8" if is_usb else "#a1a1aa", 36).pixmap(36, 36))
        self.lbl_drive_name.setText(f"{model} ({size})")
        
        type_badge = "Removable USB" if is_usb else ("Protected System OS" if is_sys else "Internal Drive")
        self.lbl_drive_meta.setText(f"/dev/{name}   •   {pttype} Partition Scheme   •   {type_badge}")

        # Proteksi Wipe Disk
        self.btn_wipe_disk.setEnabled(not is_sys)

        # Update Layout Balok Partisi
        layout_parts = disk_data.get("layout", []) or disk_data.get("partitions", [])
        self.part_bar.set_layout(layout_parts)
        self.lbl_part_count.setText(f"{len(layout_parts)} Sektor / Partisi")

        if layout_parts:
            self.select_partition(layout_parts[0])
        else:
            self.select_partition(None)

    def on_partition_selected(self, part_data: dict):
        self.select_partition(part_data)

    def select_partition(self, part_data: dict):
        self.selected_part = part_data
        self.part_bar.select_partition(part_data)

        if not part_data:
            self.val_part_name.setText("-")
            self.val_part_fs.setText("-")
            self.val_part_size.setText("-")
            self.val_part_label.setText("-")
            self.val_part_mount.setText("-")
            self.val_part_status.setText("-")
            self.set_actions_state(format=False, create=False, resize=False, label=False, delete=False)
            return

        is_unalloc = part_data.get("is_unallocated", False)
        is_sys = self.selected_disk.get("is_system", False) or part_data.get("is_system", False)
        name = part_data.get("name", "")
        size = part_data.get("size_human", "")
        fs = (part_data.get("fstype") or ("Free Space" if is_unalloc else "raw")).upper()
        label = part_data.get("label") or "-"
        mounts = ", ".join(part_data.get("mountpoints") or []) or "Tidak Ter-mount"

        self.val_part_name.setText(f"/dev/{name}" if not is_unalloc else "Unallocated Free Space")
        self.val_part_fs.setText(f"{fs}")
        self.val_part_size.setText(f"{size}")
        self.val_part_label.setText(f"{label}")
        self.val_part_mount.setText(f"{mounts}")

        if is_sys:
            self.val_part_status.setText("<span style='color:#f87171;'>🔒 Terkunci (Sistem Linux)</span>")
            self.set_actions_state(format=False, create=False, resize=False, label=False, delete=False)
        elif is_unalloc:
            self.val_part_status.setText("<span style='color:#38bdf8;'>Ruang Kosong Tersedia</span>")
            self.set_actions_state(format=False, create=True, resize=False, label=False, delete=False)
        else:
            self.val_part_status.setText("<span style='color:#4ade80;'>Siap Dikelola</span>")
            self.set_actions_state(format=True, create=False, resize=True, label=True, delete=True)

    def set_actions_state(self, format=False, create=False, resize=False, label=False, delete=False):
        self.btn_format.setEnabled(format)
        self.btn_create.setEnabled(create)
        self.btn_resize.setEnabled(resize)
        self.btn_label.setEnabled(label)
        self.btn_delete.setEnabled(delete)

    # --- ACTION HANDLERS (QUEUED OPS) ---
    def on_format_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            return
        dlg = FormatDialog(self.selected_part, self)
        if dlg.exec():
            res = dlg.get_data()
            self.pending_ops.append({
                "type": "format",
                "desc": f"Format /dev/{self.selected_part['name']} ke {res['fsType'].upper()} (Label: {res['label']})",
                "device": self.selected_part["name"],
                "fsType": res["fsType"],
                "label": res["label"]
            })
            self.update_queue_ui()

    def on_create_clicked(self):
        if not self.selected_part or not self.selected_part.get("is_unallocated"):
            return
        dlg = CreatePartitionDialog(self.selected_part, self)
        if dlg.exec():
            res = dlg.get_data()
            self.pending_ops.append({
                "type": "create",
                "desc": f"Buat partisi {res['sizeMb']} MB di {self.selected_disk['name']} ({res['fsType'].upper()})",
                "disk": self.selected_disk["name"],
                "startB": self.selected_part.get("start_b", 0),
                "sizeMb": res["sizeMb"],
                "fsType": res["fsType"],
                "label": res["label"]
            })
            self.update_queue_ui()

    def on_resize_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            return
        dlg = ResizeDialog(self.selected_part, self)
        if dlg.exec():
            new_mb = dlg.get_size_mb()
            self.pending_ops.append({
                "type": "resize",
                "desc": f"Resize /dev/{self.selected_part['name']} menjadi {new_mb} MB",
                "disk": self.selected_disk["name"],
                "partition": self.selected_part["name"],
                "newSizeMb": new_mb
            })
            self.update_queue_ui()

    def on_label_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            return
        dlg = ChangeLabelDialog(self.selected_part, self)
        if dlg.exec():
            new_lbl = dlg.get_label()
            self.pending_ops.append({
                "type": "label",
                "desc": f"Ganti label /dev/{self.selected_part['name']} ke '{new_lbl}'",
                "partition": self.selected_part["name"],
                "fsType": self.selected_part.get("fstype", "fat32"),
                "newLabel": new_lbl
            })
            self.update_queue_ui()

    def on_delete_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            return
        reply = QMessageBox.question(
            self, "Hapus Partisi",
            f"Yakin ingin menghapus partisi /dev/{self.selected_part['name']}?\nOperasi akan dimasukkan ke antrean.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.pending_ops.append({
                "type": "delete",
                "desc": f"Hapus partisi /dev/{self.selected_part['name']}",
                "partition": self.selected_part["name"]
            })
            self.update_queue_ui()

    def on_wipe_disk_clicked(self):
        if not self.selected_disk or self.selected_disk.get("is_system"):
            return
        reply = QMessageBox.warning(
            self, "Wipe Drive",
            f"PERINGATAN KERAS:\nSeluruh partisi dan tabel partisi pada /dev/{self.selected_disk['name']} akan dihapus total!\nTambahkan ke antrean?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.pending_ops.append({
                "type": "wipe",
                "desc": f"Wipe total tabel partisi pada /dev/{self.selected_disk['name']}",
                "disk": self.selected_disk["name"],
                "zeroFill": False
            })
            self.update_queue_ui()

    def update_queue_ui(self):
        count = len(self.pending_ops)
        self.lbl_queue_status.setText(f"{count} Operasi Menunggu")
        self.btn_apply.setEnabled(count > 0)
        if count > 0:
            self.btn_apply.setText(f"Terapkan ({count}) Perubahan")
        else:
            self.btn_apply.setText("Terapkan Operasi")

    def on_apply_operations(self):
        if not self.pending_ops:
            return

        summary = "\n".join(f"{i+1}. {op['desc']}" for i, op in enumerate(self.pending_ops))
        reply = QMessageBox.warning(
            self, "Konfirmasi Eksekusi Fisik",
            f"Operasi berikut akan segera dieksekusi ke disk fisik:\n\n{summary}\n\nLanjutkan eksekusi?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        progress_dlg = QDialog(self)
        progress_dlg.setWindowTitle("Mengeksekusi Operasi Disk...")
        progress_dlg.setFixedSize(480, 260)
        p_layout = QVBoxLayout(progress_dlg)
        p_layout.setContentsMargins(20, 20, 20, 20)

        p_lbl = QLabel("Sedang memproses antrean ke perangkat keras...", progress_dlg)
        p_layout.addWidget(p_lbl)

        p_bar = QProgressBar(progress_dlg)
        p_bar.setRange(0, len(self.pending_ops))
        p_bar.setValue(0)
        p_layout.addWidget(p_bar)

        p_log = QTextEdit(progress_dlg)
        p_log.setReadOnly(True)
        p_layout.addWidget(p_log)

        progress_dlg.show()
        QApplication.processEvents()

        executed = 0
        try:
            for idx, op in enumerate(self.pending_ops):
                p_lbl.setText(f"Memproses ({idx+1}/{len(self.pending_ops)}): {op['desc']}")
                p_log.append(f"[*] Menjalankan: {op['desc']}")
                QApplication.processEvents()

                op_type = op["type"]
                if op_type == "format":
                    msg = disk_engine.format_partition_task(op["device"], op["fsType"], op["label"])
                elif op_type == "create":
                    msg = disk_engine.create_partition_task(op["disk"], op["startB"], op["sizeMb"], op["fsType"], op["label"])
                elif op_type == "resize":
                    msg = disk_engine.resize_partition_task(op["disk"], op["partition"], op["newSizeMb"])
                elif op_type == "label":
                    msg = disk_engine.change_label_task(op["partition"], op["fsType"], op["newLabel"])
                elif op_type == "delete":
                    msg = disk_engine.delete_partition_task(op["partition"])
                elif op_type == "wipe":
                    msg = disk_engine.wipe_disk_task(op["disk"], op["zeroFill"])
                else:
                    msg = "Operasi tidak dikenali"

                p_log.append(f"[+] Berhasil: {msg}\n")
                executed += 1
                p_bar.setValue(executed)
                QApplication.processEvents()

            p_lbl.setText("Semua operasi selesai dengan sukses!")
            self.pending_ops.clear()
            self.update_queue_ui()
            QMessageBox.information(self, "Sukses", "Seluruh perubahan partisi telah berhasil diterapkan.")
        except Exception as e:
            QMessageBox.critical(self, "Eksekusi Gagal", f"Terjadi kesalahan saat mengeksekusi operasi:\n{e}")
        finally:
            progress_dlg.close()
            self.refresh_disks()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Ubuntu Sans", 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
