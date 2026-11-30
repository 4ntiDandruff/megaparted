#!/usr/bin/env python3
"""
MegaParted - Modern Desktop Partition Assistant (PyQt6 2026 Sleek UI)
100% Native Linux Qt6 GUI - Zero Browser, Zero Webview, Zero HTTP Server
Design Philosophy:
- Modern Horizontal Toolbar (Sleek 36px controls, text beside icon)
- Clean Bento Sidebar (No retro groupboxes, clean section headers)
- Flat Matte 2D Partitions (Concentric rounded corners, seamless spacing)
- Typography: IBM Plex Sans / Ubuntu Sans with crisp hierarchy
"""
import sys
import os

if not os.environ.get("WAYLAND_DISPLAY") and os.path.exists(f"/run/user/{os.getuid()}/wayland-0"):
    os.environ["WAYLAND_DISPLAY"] = "wayland-0"
if not os.environ.get("XDG_RUNTIME_DIR"):
    os.environ["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
if not os.environ.get("QT_QPA_PLATFORM"):
    os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"

from PyQt6 import QtWidgets, QtCore, QtGui, QtSvg
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QRect, QSize, QByteArray
from PyQt6.QtGui import QAction, QColor, QFont, QPainter, QPen, QBrush, QPixmap, QIcon
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QTreeWidget, QTreeWidgetItem, QLabel, QPushButton,
    QDialog, QLineEdit, QComboBox, QSpinBox, QSlider, QMessageBox,
    QProgressBar, QTextEdit, QScrollArea, QMenu, QFrame, QHeaderView
)

import disk_engine

# --- SET IKON VEKTOR SVG MONOKROM ELEGAN & MINIMALIS (PROFESIONAL AOMEI) ---
SVG_ICONS = {
    "apply": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>""",
    "discard": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>""",
    "format": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="12" y1="12" x2="12" y2="20"/><circle cx="7" cy="8" r="1" fill="{color}"/></svg>""",
    "resize": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>""",
    "label": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>""",
    "delete": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>""",
    "wipe": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>""",
    "refresh": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>""",
    "create": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>""",
    "disk": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="18" rx="2"/><circle cx="12" cy="12" r="4"/><line x1="6" y1="6" x2="6.01" y2="6"/><line x1="6" y1="18" x2="6.01" y2="18"/></svg>""",
    "usb": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="8" width="10" height="13" rx="2"/><rect x="9" y="3" width="6" height="5"/><line x1="11" y1="5" x2="11" y2="5.01"/><line x1="13" y1="5" x2="13" y2="5.01"/></svg>"""
}

def render_svg_icon(slug, color="#94a3b8", size=18):
    template = SVG_ICONS.get(slug, SVG_ICONS["disk"])
    svg_code = template.format(color=color)
    renderer = QtSvg.QSvgRenderer(QByteArray(svg_code.encode("utf-8")))
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(p)
    p.end()
    return QIcon(pix)


# --- PALET WARNA FLAT MODERN 2D (PURE MATTE, NO 3D GLOSS) ---
COLOR_FLAT_FAT32 = QColor("#14532d")       # Forest Green
COLOR_FLAT_NTFS = QColor("#1e3a8a")        # Deep Blue
COLOR_FLAT_EXT4 = QColor("#4c1d95")        # Violet
COLOR_FLAT_EXFAT = QColor("#78350f")       # Amber Brown
COLOR_FLAT_DEFAULT = QColor("#334155")     # Slate Gray
COLOR_FLAT_UNALLOC = QColor("#0f172a")     # Deep Empty


class DiskBarWidget(QWidget):
    """
    Balok grafis partisi Flat 2D Modern:
    - Sudut sedikit membulat (radius 4px)
    - Garis pemisah halus 1px
    - Flat matte tanpa gradasi timbul/glossy
    """
    partitionSelected = pyqtSignal(dict, dict)
    partitionDoubleClicked = pyqtSignal(dict, dict)
    contextMenuRequested = pyqtSignal(QPoint, dict, dict)

    def __init__(self, disk_data, parent=None):
        super().__init__(parent)
        self.disk_data = disk_data
        self.selected_part = None
        self.hovered_part = None
        self.setFixedHeight(68)
        self.setMouseTracking(True)
        self.layout_parts = disk_data.get("layout", []) or disk_data.get("partitions", [])
        self.rects = []

    def setSelectedPartition(self, part):
        self.selected_part = part
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        
        w = self.width()
        h = self.height()
        
        painter.fillRect(0, 0, w, h, QColor("#0b0f17"))
        
        total_size = sum(p.get("size", 1) for p in self.layout_parts)
        if total_size <= 0:
            return

        self.rects = []
        x_offset = 0
        min_w = 75
        num_parts = len(self.layout_parts)
        
        for i, part in enumerate(self.layout_parts):
            p_size = part.get("size", 1)
            if i == num_parts - 1:
                pw = max(min_w, w - x_offset)
            else:
                pw = max(min_w, int((p_size / total_size) * w))
                if x_offset + pw > w:
                    pw = max(min_w, w - x_offset)

            rect = QRect(x_offset, 0, pw, h)
            self.rects.append((rect, part))
            
            is_unalloc = part.get("is_unallocated", False)
            fstype = (part.get("fstype") or "").lower()
            
            if is_unalloc:
                painter.fillRect(rect, COLOR_FLAT_UNALLOC)
                # Arsir flat tipis
                painter.save()
                painter.setClipRect(rect)
                painter.setPen(QPen(QColor(255, 255, 255, 12), 1))
                for line_x in range(x_offset - h, x_offset + pw + h, 14):
                    painter.drawLine(line_x, h, line_x + h, 0)
                painter.restore()
            else:
                if "fat" in fstype:
                    color = COLOR_FLAT_FAT32
                    accent = QColor("#22c55e")
                elif "ntfs" in fstype:
                    color = COLOR_FLAT_NTFS
                    accent = QColor("#3b82f6")
                elif "ext" in fstype:
                    color = COLOR_FLAT_EXT4
                    accent = QColor("#a855f7")
                elif "exfat" in fstype:
                    color = COLOR_FLAT_EXFAT
                    accent = QColor("#f59e0b")
                else:
                    color = COLOR_FLAT_DEFAULT
                    accent = QColor("#64748b")
                
                painter.fillRect(rect, color)
                painter.fillRect(QRect(rect.left(), 0, rect.width(), 2), accent)

            # Border pemisah flat 1px
            painter.setPen(QPen(QColor("#0b0f17"), 1))
            painter.drawRect(rect)

            # Hover state
            is_hovered = (self.hovered_part and self.hovered_part.get("name") == part.get("name"))
            if is_hovered:
                painter.fillRect(rect, QColor(255, 255, 255, 14))

            # Highlight Seleksi (Border outline cyan)
            is_active = (self.selected_part and self.selected_part.get("name") == part.get("name"))
            if is_active:
                painter.setPen(QPen(QColor("#38bdf8"), 2))
                painter.drawRect(rect.adjusted(1, 1, -1, -1))

            # Teks Baris 1: Nama Partisi & FS
            painter.setPen(QColor("#ffffff" if not is_unalloc else "#94a3b8"))
            f1 = painter.font()
            f1.setPointSize(9)
            f1.setBold(True)
            painter.setFont(f1)
            
            p_name = part.get("name") or "Partisi"
            fs_text = (part.get("fstype") or ("Free Space" if is_unalloc else "raw")).upper()
            painter.drawText(rect.adjusted(8, 7, -8, -h//2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, f"{p_name} ({fs_text})")
            
            # Teks Baris 2: Label & Kapasitas
            f2 = painter.font()
            f2.setPointSize(8)
            f2.setBold(False)
            painter.setFont(f2)
            painter.setPen(QColor("#cbd5e1" if not is_unalloc else "#64748b"))
            
            size_str = part.get("size_human", "")
            label_str = part.get("label")
            info_str = f"[{label_str}] {size_str}" if label_str else size_str
            painter.drawText(rect.adjusted(8, h//2, -8, -7), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, info_str)

            x_offset += pw

    def mouseMoveEvent(self, event):
        pos = event.pos()
        found = None
        for rect, part in self.rects:
            if rect.contains(pos):
                found = part
                if not part.get("is_unallocated") and not part.get("is_system") and abs(pos.x() - rect.right()) <= 6:
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    self.setCursor(Qt.CursorShape.PointingHandCursor)
                break
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

        if found != self.hovered_part:
            self.hovered_part = found
            self.update()

    def leaveEvent(self, event):
        self.hovered_part = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def mousePressEvent(self, event):
        pos = event.pos()
        for rect, part in self.rects:
            if rect.contains(pos):
                self.selected_part = part
                self.update()
                self.partitionSelected.emit(self.disk_data, part)
                if event.button() == Qt.MouseButton.RightButton:
                    self.contextMenuRequested.emit(event.globalPosition().toPoint(), self.disk_data, part)
                break

    def mouseDoubleClickEvent(self, event):
        pos = event.pos()
        for rect, part in self.rects:
            if rect.contains(pos):
                self.partitionDoubleClicked.emit(self.disk_data, part)
                break


class DiskCardWidget(QFrame):
    """Kartu storage device horizontal layout"""
    def __init__(self, disk_data, on_select_callback, on_menu_callback, parent=None):
        super().__init__(parent)
        self.disk_data = disk_data
        self.on_select_callback = on_select_callback
        self.on_menu_callback = on_menu_callback
        
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet("""
            DiskCardWidget {
                background-color: #141a24;
                border: 1px solid #1e293b;
                border-radius: 6px;
            }
            DiskCardWidget:hover {
                border: 1px solid #0284c7;
            }
        """)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)
        
        # Info drive di sisi kiri
        left_info = QFrame(self)
        left_info.setFixedWidth(160)
        left_info.setStyleSheet("background-color: #0f141d; border: 1px solid #1e293b; border-radius: 4px; padding: 4px;")
        info_layout = QVBoxLayout(left_info)
        info_layout.setContentsMargins(6, 6, 6, 6)
        info_layout.setSpacing(3)
        
        dev_title = QLabel(f"<b style='font-size:12px; color:#ffffff;'>{disk_data['path']}</b>", left_info)
        info_layout.addWidget(dev_title)
        
        size_label = QLabel(f"<span style='color:#38bdf8; font-weight:bold;'>{disk_data['size_human']}</span>", left_info)
        info_layout.addWidget(size_label)
        
        if disk_data.get("is_usb"):
            badge = QLabel("USB FLASHDISK", left_info)
            badge.setStyleSheet("background-color: #064e3b; color: #34d399; font-weight: bold; font-size: 9px; border-radius: 2px; padding: 1px 3px;")
            info_layout.addWidget(badge)
        elif disk_data.get("is_system"):
            badge = QLabel("SYSTEM OS", left_info)
            badge.setStyleSheet("background-color: #7f1d1d; color: #f87171; font-weight: bold; font-size: 9px; border-radius: 2px; padding: 1px 3px;")
            info_layout.addWidget(badge)
        else:
            badge = QLabel("INTERNAL DRIVE", left_info)
            badge.setStyleSheet("background-color: #1e293b; color: #94a3b8; font-size: 9px; border-radius: 2px; padding: 1px 3px;")
            info_layout.addWidget(badge)
            
        info_layout.addStretch()
        layout.addWidget(left_info)
        
        # Balok partisi di sisi kanan
        self.bar_widget = DiskBarWidget(disk_data, self)
        self.bar_widget.partitionSelected.connect(self.on_select_callback)
        self.bar_widget.contextMenuRequested.connect(self.on_menu_callback)
        layout.addWidget(self.bar_widget, stretch=1)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.on_menu_callback(event.globalPosition().toPoint(), self.disk_data, None)
        else:
            self.on_select_callback(self.disk_data, None)


class ModernDialog(QDialog):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setStyleSheet("""
            QDialog {
                background-color: #141a24;
                color: #f1f5f9;
                font-size: 11px;
            }
            QLabel {
                color: #cbd5e1;
            }
            QLineEdit, QComboBox, QSpinBox {
                background-color: #0b0f17;
                border: 1px solid #1e293b;
                border-radius: 4px;
                padding: 6px 8px;
                color: #ffffff;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1px solid #0284c7;
            }
            QPushButton {
                border-radius: 4px;
                padding: 6px 14px;
                font-weight: 500;
            }
        """)


class FormatDialog(ModernDialog):
    def __init__(self, part_data, parent=None):
        super().__init__(f"Format Partition - {part_data['name']}", parent)
        self.setFixedSize(400, 220)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        
        layout.addWidget(QLabel(f"Format partisi fisik <b style='color:#38bdf8;'>/dev/{part_data['name']}</b> ({part_data.get('size_human', '')}):"))
        
        form_layout = QVBoxLayout()
        form_layout.setSpacing(6)
        
        form_layout.addWidget(QLabel("Partition Label (Nama Volume):"))
        self.label_edit = QLineEdit(self)
        self.label_edit.setText(part_data.get("label") or "FLASHDISK")
        form_layout.addWidget(self.label_edit)
        
        form_layout.addWidget(QLabel("File System:"))
        self.fs_combo = QComboBox(self)
        self.fs_combo.addItems([
            "FAT32 (Kompatibel Flashdisk Windows & Linux)",
            "NTFS (Windows Default)",
            "exFAT (File Besar Flashdisk/SSD)",
            "ext4 (Linux Native)"
        ])
        form_layout.addWidget(self.fs_combo)
        
        layout.addLayout(form_layout)
        layout.addStretch()
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setStyleSheet("background-color: #1e293b; color: #e2e8f0;")
        btn_layout.addWidget(cancel_btn)
        
        ok_btn = QPushButton("OK (Tambah ke Antrean)", self)
        ok_btn.clicked.connect(self.accept)
        ok_btn.setStyleSheet("background-color: #0284c7; color: #ffffff;")
        btn_layout.addWidget(ok_btn)
        
        layout.addLayout(btn_layout)

    def get_values(self):
        txt = self.fs_combo.currentText()
        if "FAT32" in txt:
            fs = "fat32"
        elif "NTFS" in txt:
            fs = "ntfs"
        elif "exFAT" in txt:
            fs = "exfat"
        else:
            fs = "ext4"
        return fs, self.label_edit.text().strip()


class ResizeDialog(ModernDialog):
    def __init__(self, disk_data, part_data, parent=None):
        super().__init__(f"Resize Partition - {part_data['name']}", parent)
        self.setFixedSize(420, 240)
        
        cur_mb = max(100, int(part_data.get("size", 1024*1024*100) / (1024 * 1024)))
        max_mb = max(cur_mb, int(disk_data.get("size", 1024*1024*100) / (1024 * 1024)))
        
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        
        layout.addWidget(QLabel(f"Tentukan ukuran baru untuk <b style='color:#38bdf8;'>{part_data['name']}</b>:"))
        
        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(100, max_mb)
        self.slider.setValue(cur_mb)
        self.slider.setStyleSheet("""
            QSlider::groove:horizontal { height: 4px; background: #0b0f17; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: #0284c7; border-radius: 2px; }
            QSlider::handle:horizontal { background: #38bdf8; width: 14px; margin: -5px 0; border-radius: 7px; }
        """)
        layout.addWidget(self.slider)
        
        spin_layout = QHBoxLayout()
        spin_layout.addWidget(QLabel("Partition Size (MB):"))
        self.spin = QSpinBox(self)
        self.spin.setRange(100, max_mb)
        self.spin.setValue(cur_mb)
        spin_layout.addWidget(self.spin)
        layout.addLayout(spin_layout)
        
        self.slider.valueChanged.connect(self.spin.setValue)
        self.spin.valueChanged.connect(self.slider.setValue)
        
        layout.addStretch()
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setStyleSheet("background-color: #1e293b; color: #e2e8f0;")
        btn_layout.addWidget(cancel_btn)
        
        ok_btn = QPushButton("OK", self)
        ok_btn.clicked.connect(self.accept)
        ok_btn.setStyleSheet("background-color: #0284c7; color: #ffffff;")
        btn_layout.addWidget(ok_btn)
        
        layout.addLayout(btn_layout)

    def get_new_size_mb(self):
        return self.spin.value()


class LabelDialog(ModernDialog):
    def __init__(self, part_data, parent=None):
        super().__init__(f"Change Label - {part_data['name']}", parent)
        self.setFixedSize(360, 180)
        
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Masukkan label baru untuk <b style='color:#38bdf8;'>{part_data['name']}</b>:"))
        
        self.edit = QLineEdit(self)
        self.edit.setText(part_data.get("label") or "")
        layout.addWidget(self.edit)
        
        layout.addStretch()
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setStyleSheet("background-color: #1e293b; color: #e2e8f0;")
        btn_layout.addWidget(cancel_btn)
        
        ok_btn = QPushButton("OK", self)
        ok_btn.clicked.connect(self.accept)
        ok_btn.setStyleSheet("background-color: #0284c7; color: #ffffff;")
        btn_layout.addWidget(ok_btn)
        layout.addLayout(btn_layout)

    def get_label(self):
        return self.edit.text().strip()


class ApplyProgressDialog(ModernDialog):
    def __init__(self, pending_ops, parent=None):
        super().__init__("Apply Pending Operations", parent)
        self.pending_ops = pending_ops
        self.setFixedSize(540, 400)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        
        layout.addWidget(QLabel(f"Menerapkan <b style='color:#38bdf8;'>{len(pending_ops)}</b> operasi ke perangkat penyimpanan fisik:"))
        
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setStyleSheet("""
            QProgressBar {
                border: 1px solid #1e293b;
                background-color: #0b0f17;
                height: 18px;
                border-radius: 4px;
                text-align: center;
                color: #ffffff;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #0284c7;
                border-radius: 3px;
            }
        """)
        layout.addWidget(self.progress)
        
        self.log_text = QTextEdit(self)
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet("""
            background-color: #0b0f17;
            color: #e2e8f0;
            font-family: monospace;
            font-size: 11px;
            border: 1px solid #1e293b;
            border-radius: 4px;
            padding: 6px;
        """)
        layout.addWidget(self.log_text)
        
        self.btn_layout = QHBoxLayout()
        self.btn_layout.addStretch()
        
        self.close_btn = QPushButton("Tutup", self)
        self.close_btn.clicked.connect(self.accept)
        self.close_btn.setEnabled(False)
        self.close_btn.setStyleSheet("background-color: #1e293b; color: #e2e8f0;")
        self.btn_layout.addWidget(self.close_btn)
        
        self.proceed_btn = QPushButton("Proceed (Mulai)", self)
        self.proceed_btn.clicked.connect(self.run_operations)
        self.proceed_btn.setStyleSheet("background-color: #0284c7; color: #ffffff;")
        self.btn_layout.addWidget(self.proceed_btn)
        
        layout.addLayout(self.btn_layout)

    def log(self, text):
        self.log_text.append(text)
        QApplication.processEvents()

    def run_operations(self):
        self.proceed_btn.setEnabled(False)
        self.log("[*] Memulai eksekusi operasi antrean ke perangkat penyimpanan fisik...")
        total = len(self.pending_ops)
        
        success = True
        for i, op in enumerate(self.pending_ops):
            self.progress.setValue(int((i / total) * 100))
            self.log(f"[>] [{i+1}/{total}] {op['title']}...")
            try:
                op_type = op["type"]
                if op_type == "format":
                    msg = disk_engine.format_partition_task(op["device"], op["fsType"], op["label"])
                    self.log(f"[+] {msg}")
                elif op_type == "wipe":
                    msg = disk_engine.wipe_disk_task(op["disk"], op["zeroFill"])
                    self.log(f"[+] {msg}")
                elif op_type == "resize":
                    msg = disk_engine.resize_partition_task(op["disk"], op["partition"], op["newSizeMb"])
                    self.log(f"[+] {msg}")
                elif op_type == "create":
                    msg = disk_engine.create_partition_task(op["disk"], op["startB"], op["sizeMb"], op["fsType"], op["label"])
                    self.log(f"[+] {msg}")
                elif op_type == "label":
                    msg = disk_engine.change_label_task(op["partition"], op["fsType"], op["newLabel"])
                    self.log(f"[+] {msg}")
                elif op_type == "delete":
                    msg = disk_engine.delete_partition_task(op["partition"])
                    self.log(f"[+] {msg}")
            except Exception as e:
                self.log(f"[!] GAGAL: {e}")
                success = False
                break

        if success:
            self.progress.setValue(100)
            self.log("[+] Seluruh operasi berhasil diselesaikan dengan aman!")
        else:
            self.log("[!] Operasi dihentikan karena kesalahan teknis.")
            
        self.close_btn.setEnabled(True)


class MainWindow(QMainWindow):
    """Jendela Utama MegaParted Native Qt6 Modern 2026"""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MegaParted - Partition Assistant")
        self.resize(1280, 830)
        
        self.disks = []
        self.selected_disk = None
        self.selected_part = None
        self.pending_ops = []
        self.tree_items_map = {}
        self.cards_map = {}
        
        # Stylesheet Modern 2026 (Dark Obsidian, Clean Bento, Flat Matte)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0b0f17;
            }
            QTreeWidget {
                background-color: #111722;
                color: #f1f5f9;
                border: 1px solid #1e293b;
                border-radius: 6px;
                font-size: 11px;
                outline: none;
            }
            QTreeWidget::item {
                height: 28px;
                padding-left: 4px;
            }
            QTreeWidget::item:selected {
                background-color: #0284c7;
                color: #ffffff;
            }
            QTreeWidget::item:hover {
                background-color: #1e293b;
            }
            QHeaderView::section {
                background-color: #141c2b;
                color: #94a3b8;
                padding: 6px 8px;
                border: none;
                border-bottom: 1px solid #1e293b;
                border-right: 1px solid #1e293b;
                font-weight: 600;
                font-size: 10px;
                text-transform: uppercase;
                letter-spacing: 0.5px;
            }
            QStatusBar {
                background-color: #070a10;
                color: #94a3b8;
                font-size: 11px;
                border-top: 1px solid #1e293b;
                padding: 3px;
            }
            QScrollBar:vertical {
                border: none;
                background: #0b0f17;
                width: 6px;
            }
            QScrollBar::handle:vertical {
                background: #1e293b;
                min-height: 20px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical:hover {
                background: #38bdf8;
            }
        """)

        self.setup_ui()
        
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Siap. Memuat perangkat penyimpanan...")
        
        QtCore.QTimer.singleShot(100, self.refresh_disks)

    def setup_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ==========================================
        # 1. MODERN ACTION BAR (HORIZONTAL COMPACT)
        # ==========================================
        action_bar = QFrame(central_widget)
        action_bar.setFixedHeight(50)
        action_bar.setStyleSheet("""
            QFrame {
                background-color: #101622;
                border-bottom: 1px solid #1e293b;
            }
        """)
        bar_layout = QHBoxLayout(action_bar)
        bar_layout.setContentsMargins(12, 6, 12, 6)
        bar_layout.setSpacing(8)

        # Brand Title
        brand_label = QLabel("<span style='color:#38bdf8; font-weight:bold; font-size:13px;'>MegaParted</span>", action_bar)
        bar_layout.addWidget(brand_label)

        v_sep = QFrame()
        v_sep.setFrameShape(QFrame.Shape.VLine)
        v_sep.setStyleSheet("color: #1e293b;")
        bar_layout.addWidget(v_sep)

        # Action Buttons Style
        btn_action_style = """
            QPushButton {
                background-color: #161e2c;
                color: #e2e8f0;
                border: 1px solid #1e293b;
                border-radius: 5px;
                padding: 5px 12px;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #212d40;
                border: 1px solid #38bdf8;
            }
            QPushButton:pressed {
                background-color: #0284c7;
            }
            QPushButton:disabled {
                color: #475569;
                border: 1px solid #141c28;
                background-color: #0e141e;
            }
        """

        # 1. APPLY BUTTON (PRIMARY BLUE CALL-TO-ACTION)
        self.btn_apply = QPushButton("Apply", action_bar)
        self.btn_apply.setIcon(render_svg_icon("apply", "#ffffff", 16))
        self.btn_apply.setStyleSheet("""
            QPushButton {
                background-color: #0284c7;
                color: #ffffff;
                border: 1px solid #0369a1;
                border-radius: 5px;
                padding: 5px 14px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0ea5e9;
                border: 1px solid #38bdf8;
            }
            QPushButton:pressed {
                background-color: #0369a1;
            }
        """)
        self.btn_apply.clicked.connect(self.on_apply_clicked)
        bar_layout.addWidget(self.btn_apply)

        # 2. DISCARD BUTTON
        self.btn_discard = QPushButton("Discard", action_bar)
        self.btn_discard.setIcon(render_svg_icon("discard", "#cbd5e1", 15))
        self.btn_discard.setStyleSheet(btn_action_style)
        self.btn_discard.clicked.connect(self.on_discard_clicked)
        bar_layout.addWidget(self.btn_discard)

        # 3. FORMAT
        self.btn_format = QPushButton("Format", action_bar)
        self.btn_format.setIcon(render_svg_icon("format", "#cbd5e1", 15))
        self.btn_format.setStyleSheet(btn_action_style)
        self.btn_format.clicked.connect(self.on_format_clicked)
        bar_layout.addWidget(self.btn_format)

        # 4. RESIZE
        self.btn_resize = QPushButton("Resize", action_bar)
        self.btn_resize.setIcon(render_svg_icon("resize", "#cbd5e1", 15))
        self.btn_resize.setStyleSheet(btn_action_style)
        self.btn_resize.clicked.connect(self.on_resize_clicked)
        bar_layout.addWidget(self.btn_resize)

        # 5. LABEL
        self.btn_label = QPushButton("Label", action_bar)
        self.btn_label.setIcon(render_svg_icon("label", "#cbd5e1", 15))
        self.btn_label.setStyleSheet(btn_action_style)
        self.btn_label.clicked.connect(self.on_label_clicked)
        bar_layout.addWidget(self.btn_label)

        # 6. DELETE
        self.btn_delete = QPushButton("Delete", action_bar)
        self.btn_delete.setIcon(render_svg_icon("delete", "#f87171", 15))
        self.btn_delete.setStyleSheet(btn_action_style)
        self.btn_delete.clicked.connect(self.on_delete_clicked)
        bar_layout.addWidget(self.btn_delete)

        # 7. WIPE
        self.btn_wipe = QPushButton("Wipe", action_bar)
        self.btn_wipe.setIcon(render_svg_icon("wipe", "#cbd5e1", 15))
        self.btn_wipe.setStyleSheet(btn_action_style)
        self.btn_wipe.clicked.connect(self.on_wipe_clicked)
        bar_layout.addWidget(self.btn_wipe)

        bar_layout.addStretch()

        # 8. REFRESH
        self.btn_refresh = QPushButton("Refresh", action_bar)
        self.btn_refresh.setIcon(render_svg_icon("refresh", "#cbd5e1", 15))
        self.btn_refresh.setStyleSheet(btn_action_style)
        self.btn_refresh.clicked.connect(self.refresh_disks)
        bar_layout.addWidget(self.btn_refresh)

        main_layout.addWidget(action_bar)

        # ==========================================
        # 2. WORKSPACE SPLITTER (SIDEBAR + MAIN DUAL-VIEW)
        # ==========================================
        workspace_widget = QWidget(central_widget)
        workspace_layout = QHBoxLayout(workspace_widget)
        workspace_layout.setContentsMargins(10, 10, 10, 10)
        workspace_layout.setSpacing(10)

        h_splitter = QSplitter(Qt.Orientation.Horizontal, workspace_widget)
        workspace_layout.addWidget(h_splitter)

        # --- SIDEBAR KIRI (BENTO CARDS) ---
        sidebar_widget = QWidget(self)
        sidebar_widget.setFixedWidth(260)
        sidebar_layout = QVBoxLayout(sidebar_widget)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(10)

        card_qss = """
            QFrame {
                background-color: #111722;
                border: 1px solid #1e293b;
                border-radius: 6px;
            }
        """

        sidebar_btn_qss = """
            QPushButton {
                text-align: left;
                background-color: #161e2c;
                color: #e2e8f0;
                border: 1px solid #1e293b;
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #212d40;
                border: 1px solid #38bdf8;
            }
            QPushButton:disabled {
                color: #475569;
                border: 1px solid #121822;
                background-color: #0e131a;
            }
        """

        # Card 1: Wizards
        card_wiz = QFrame(sidebar_widget)
        card_wiz.setStyleSheet(card_qss)
        cw_layout = QVBoxLayout(card_wiz)
        cw_layout.setContentsMargins(10, 8, 10, 8)
        cw_layout.setSpacing(6)
        
        lbl_eyebrow_wiz = QLabel("WIZARDS", card_wiz)
        lbl_eyebrow_wiz.setStyleSheet("color: #64748b; font-size: 9px; font-weight: 700; letter-spacing: 0.8px; border:none;")
        cw_layout.addWidget(lbl_eyebrow_wiz)
        
        btn_wiz_fmt = QPushButton("Format Flashdisk Wizard", card_wiz)
        btn_wiz_fmt.setIcon(render_svg_icon("format", "#94a3b8", 15))
        btn_wiz_fmt.setStyleSheet(sidebar_btn_qss)
        btn_wiz_fmt.clicked.connect(self.on_format_clicked)
        cw_layout.addWidget(btn_wiz_fmt)
        
        btn_wiz_wipe = QPushButton("Wipe Hard Drive Wizard", card_wiz)
        btn_wiz_wipe.setIcon(render_svg_icon("wipe", "#94a3b8", 15))
        btn_wiz_wipe.setStyleSheet(sidebar_btn_qss)
        btn_wiz_wipe.clicked.connect(self.on_wipe_clicked)
        cw_layout.addWidget(btn_wiz_wipe)
        sidebar_layout.addWidget(card_wiz)

        # Card 2: Operations
        card_ops = QFrame(sidebar_widget)
        card_ops.setStyleSheet(card_qss)
        cops_layout = QVBoxLayout(card_ops)
        cops_layout.setContentsMargins(10, 8, 10, 8)
        cops_layout.setSpacing(6)
        
        lbl_eyebrow_ops = QLabel("PARTITION OPERATIONS", card_ops)
        lbl_eyebrow_ops.setStyleSheet("color: #64748b; font-size: 9px; font-weight: 700; letter-spacing: 0.8px; border:none;")
        cops_layout.addWidget(lbl_eyebrow_ops)
        
        self.lbl_selected_part = QLabel("Pilih partisi fisik", card_ops)
        self.lbl_selected_part.setStyleSheet("color: #cbd5e1; font-size: 11px; border:none;")
        cops_layout.addWidget(self.lbl_selected_part)
        
        self.btn_side_resize = QPushButton("Resize / Move Partition", card_ops)
        self.btn_side_resize.setIcon(render_svg_icon("resize", "#94a3b8", 15))
        self.btn_side_resize.setStyleSheet(sidebar_btn_qss)
        self.btn_side_resize.clicked.connect(self.on_resize_clicked)
        cops_layout.addWidget(self.btn_side_resize)
        
        self.btn_side_format = QPushButton("Format Partition", card_ops)
        self.btn_side_format.setIcon(render_svg_icon("format", "#94a3b8", 15))
        self.btn_side_format.setStyleSheet(sidebar_btn_qss)
        self.btn_side_format.clicked.connect(self.on_format_clicked)
        cops_layout.addWidget(self.btn_side_format)
        
        self.btn_side_label = QPushButton("Change Label", card_ops)
        self.btn_side_label.setIcon(render_svg_icon("label", "#94a3b8", 15))
        self.btn_side_label.setStyleSheet(sidebar_btn_qss)
        self.btn_side_label.clicked.connect(self.on_label_clicked)
        cops_layout.addWidget(self.btn_side_label)
        
        self.btn_side_delete = QPushButton("Delete Partition", card_ops)
        self.btn_side_delete.setIcon(render_svg_icon("delete", "#f87171", 15))
        self.btn_side_delete.setStyleSheet(sidebar_btn_qss)
        self.btn_side_delete.clicked.connect(self.on_delete_clicked)
        cops_layout.addWidget(self.btn_side_delete)
        sidebar_layout.addWidget(card_ops)

        # Card 3: Pending Operations
        card_pending = QFrame(sidebar_widget)
        card_pending.setStyleSheet(card_qss)
        cp_layout = QVBoxLayout(card_pending)
        cp_layout.setContentsMargins(10, 8, 10, 8)
        cp_layout.setSpacing(6)
        
        lbl_eyebrow_p = QLabel("PENDING OPERATIONS", card_pending)
        lbl_eyebrow_p.setStyleSheet("color: #64748b; font-size: 9px; font-weight: 700; letter-spacing: 0.8px; border:none;")
        cp_layout.addWidget(lbl_eyebrow_p)
        
        self.pending_list = QtWidgets.QListWidget(card_pending)
        self.pending_list.setStyleSheet("background-color: #0b0f17; color: #f1f5f9; font-size: 11px; border: 1px solid #1e293b; border-radius: 4px; padding: 4px;")
        cp_layout.addWidget(self.pending_list)
        
        btn_apply_now = QPushButton("Apply Now", card_pending)
        btn_apply_now.setIcon(render_svg_icon("apply", "#ffffff", 15))
        btn_apply_now.setStyleSheet("background-color: #0284c7; color: white; font-weight: bold; padding: 6px; border-radius: 4px;")
        btn_apply_now.clicked.connect(self.on_apply_clicked)
        cp_layout.addWidget(btn_apply_now)
        sidebar_layout.addWidget(card_pending)

        h_splitter.addWidget(sidebar_widget)

        # --- RIGHT WORKSPACE (TABEL ATAS + DIAGRAM BAWAH) ---
        v_splitter = QSplitter(Qt.Orientation.Vertical, workspace_widget)
        
        # 1. Tabel Atas
        self.tree = QTreeWidget(v_splitter)
        self.tree.setHeaderLabels(["Volume / Drive", "File System", "Capacity", "Label", "Type", "Status / Mount"])
        self.tree.setColumnWidth(0, 250)
        self.tree.setColumnWidth(1, 130)
        self.tree.setColumnWidth(2, 110)
        self.tree.setColumnWidth(3, 140)
        self.tree.setColumnWidth(4, 130)
        self.tree.itemClicked.connect(self.on_tree_item_clicked)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.on_tree_context_menu)
        v_splitter.addWidget(self.tree)

        # 2. Graphical Disk View (Bawah)
        self.scroll_area = QScrollArea(v_splitter)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("background-color: #0b0f17; border: 1px solid #1e293b; border-radius: 6px;")
        
        self.graph_container = QWidget()
        self.graph_container.setStyleSheet("background-color: #0b0f17;")
        self.graph_layout = QVBoxLayout(self.graph_container)
        self.graph_layout.setContentsMargins(8, 8, 8, 8)
        self.graph_layout.setSpacing(8)
        self.scroll_area.setWidget(self.graph_container)
        
        v_splitter.addWidget(self.scroll_area)
        v_splitter.setSizes([340, 480])

        h_splitter.addWidget(v_splitter)
        h_splitter.setSizes([260, 1020])

        main_layout.addWidget(workspace_widget)

    def refresh_disks(self):
        self.status_bar.showMessage("Scanning block devices & physical layout...")
        try:
            self.disks = disk_engine.scan_all_disks()
            self.populate_tree()
            self.populate_graph()
            
            if not self.selected_disk and self.disks:
                usb = next((d for d in self.disks if d.get("is_usb")), None)
                self.select_disk(usb or self.disks[0])
                
            self.status_bar.showMessage(f"Siap. Ditemukan {len(self.disks)} drive penyimpanan fisik.")
        except Exception as e:
            self.status_bar.showMessage(f"Error scanning: {e}")
            QMessageBox.critical(self, "Scan Error", f"Gagal membaca layout disk: {e}")

    def populate_tree(self):
        self.tree.clear()
        self.tree_items_map.clear()
        for d in self.disks:
            disk_item = QTreeWidgetItem(self.tree)
            disk_item.setText(0, f"{d['name']} ({d.get('model') or 'Drive'})")
            disk_item.setIcon(0, render_svg_icon("usb" if d.get("is_usb") else "disk", "#94a3b8", 16))
            disk_item.setText(1, f"{(d.get('pttype') or '-').upper()} Table")
            disk_item.setText(2, d.get("size_human", ""))
            disk_item.setText(3, "-")
            
            if d.get("is_usb"):
                disk_item.setText(4, "[USB Storage]")
                disk_item.setForeground(4, QtGui.QBrush(QColor("#38bdf8")))
            elif d.get("is_system"):
                disk_item.setText(4, "[System OS]")
                disk_item.setForeground(4, QtGui.QBrush(QColor("#f87171")))
            else:
                disk_item.setText(4, "[Internal Drive]")
                disk_item.setForeground(4, QtGui.QBrush(QColor("#94a3b8")))
                
            disk_item.setText(5, "Locked" if d.get("is_system") else "Ready")
            disk_item.setData(0, Qt.ItemDataRole.UserRole, ("disk", d))
            self.tree_items_map[d['name']] = disk_item

            layout_parts = d.get("layout", []) or d.get("partitions", [])
            for p in layout_parts:
                part_item = QTreeWidgetItem(disk_item)
                part_item.setText(0, f"  └─ {p['name']}")
                part_item.setText(1, (p.get("fstype") or ("Free Space" if p.get("is_unallocated") else "raw")).upper())
                part_item.setText(2, p.get("size_human", ""))
                part_item.setText(3, p.get("label") or "-")
                part_item.setText(4, "Free Space" if p.get("is_unallocated") else "Primary")
                mounts = ", ".join(p.get("mountpoints") or [])
                part_item.setText(5, mounts if mounts else "-")
                part_item.setData(0, Qt.ItemDataRole.UserRole, ("part", d, p))
                self.tree_items_map[f"{d['name']}_{p['name']}"] = part_item
                
        self.tree.expandAll()

    def populate_graph(self):
        while self.graph_layout.count():
            item = self.graph_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.cards_map.clear()

        for d in self.disks:
            card = DiskCardWidget(d, self.on_graph_partition_selected, self.on_context_menu_requested, self.graph_container)
            self.graph_layout.addWidget(card)
            self.cards_map[d['name']] = card
            
        self.graph_layout.addStretch()

    def select_disk(self, disk_data):
        self.selected_disk = disk_data
        
        d_item = self.tree_items_map.get(disk_data['name'])
        if d_item:
            self.tree.setCurrentItem(d_item)
            
        layout_parts = disk_data.get("layout", []) or disk_data.get("partitions", [])
        if layout_parts:
            self.select_part(disk_data, layout_parts[0])
        else:
            self.select_part(disk_data, None)

    def select_part(self, disk_data, part_data):
        self.selected_disk = disk_data
        self.selected_part = part_data
        
        if part_data:
            is_unalloc = part_data.get("is_unallocated", False)
            is_sys = part_data.get("is_system", False)
            fs = (part_data.get("fstype") or ("Unallocated" if is_unalloc else "raw")).upper()
            lbl = part_data.get("label") or "-"
            self.lbl_selected_part.setText(f"<b>{part_data['name']}</b> ({part_data.get('size_human', '')})<br>FS: <b style='color:#38bdf8;'>{fs}</b> | Label: <b>{lbl}</b>")
            
            if is_unalloc:
                self.btn_side_resize.setEnabled(False)
                self.btn_side_format.setEnabled(False)
                self.btn_side_label.setEnabled(False)
                self.btn_side_delete.setEnabled(False)
            else:
                self.btn_side_resize.setEnabled(not is_sys)
                self.btn_side_format.setEnabled(not is_sys)
                self.btn_side_label.setEnabled(True)
                self.btn_side_delete.setEnabled(not is_sys)
                
            p_item = self.tree_items_map.get(f"{disk_data['name']}_{part_data['name']}")
            if p_item:
                self.tree.setCurrentItem(p_item)
        else:
            self.lbl_selected_part.setText("Pilih partisi pada disk")
            self.btn_side_resize.setEnabled(False)
            self.btn_side_format.setEnabled(False)
            self.btn_side_label.setEnabled(False)
            self.btn_side_delete.setEnabled(False)
            
        for d_name, card in self.cards_map.items():
            card.bar_widget.setSelectedPartition(part_data if d_name == disk_data.get("name") else None)
            
        active_card = self.cards_map.get(disk_data.get("name"))
        if active_card:
            self.scroll_area.ensureWidgetVisible(active_card)

    def on_tree_item_clicked(self, item, col):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        if data[0] == "disk":
            self.select_disk(data[1])
        elif data[0] == "part":
            self.select_part(data[1], data[2])

    def on_graph_partition_selected(self, disk_data, part_data):
        if part_data:
            self.select_part(disk_data, part_data)
        else:
            self.select_disk(disk_data)

    def on_tree_context_menu(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        gpos = self.tree.viewport().mapToGlobal(pos)
        if data[0] == "disk":
            self.on_context_menu_requested(gpos, data[1], None)
        elif data[0] == "part":
            self.on_context_menu_requested(gpos, data[1], data[2])

    def on_context_menu_requested(self, global_pos, disk_data, part_data):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #141a24;
                color: #f1f5f9;
                border: 1px solid #1e293b;
                padding: 4px;
            }
            QMenu::item:selected {
                background-color: #0284c7;
            }
        """)
        
        if part_data and not part_data.get("is_unallocated"):
            act_resize = menu.addAction(render_svg_icon("resize", "#94a3b8", 16), "Resize / Move Partition")
            act_resize.setEnabled(not part_data.get("is_system"))
            act_resize.triggered.connect(lambda: self.open_resize_dialog(disk_data, part_data))
            
            act_format = menu.addAction(render_svg_icon("format", "#94a3b8", 16), "Format Partition...")
            act_format.setEnabled(not part_data.get("is_system"))
            act_format.triggered.connect(lambda: self.open_format_dialog(part_data))
            
            act_label = menu.addAction(render_svg_icon("label", "#94a3b8", 16), "Change Label...")
            act_label.triggered.connect(lambda: self.open_label_dialog(part_data))
            
            menu.addSeparator()
            act_delete = menu.addAction(render_svg_icon("delete", "#f87171", 16), "Delete Partition")
            act_delete.setEnabled(not part_data.get("is_system"))
            act_delete.triggered.connect(lambda: self.queue_delete(part_data))
            
        elif part_data and part_data.get("is_unallocated"):
            act_create = menu.addAction(render_svg_icon("create", "#94a3b8", 16), "Create Partition...")
            act_create.triggered.connect(lambda: self.open_create_dialog(disk_data, part_data))
            
        elif disk_data:
            act_wipe = menu.addAction(render_svg_icon("wipe", "#94a3b8", 16), "Wipe Hard Drive Clean")
            act_wipe.setEnabled(not disk_data.get("is_system"))
            act_wipe.triggered.connect(lambda: self.open_wipe_dialog(disk_data))
            
        menu.exec(global_pos)

    # --- ACTIONS ---
    def on_format_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            QMessageBox.information(self, "Format Partition", "Pilih partisi fisik yang ingin diformat.")
            return
        if self.selected_part.get("is_system"):
            QMessageBox.warning(self, "Proteksi OS", "DILARANG: Partisi sistem OS dilindungi dari format!")
            return
        self.open_format_dialog(self.selected_part)

    def open_format_dialog(self, part_data):
        dlg = FormatDialog(part_data, self)
        if dlg.exec():
            fs, label = dlg.get_values()
            self.pending_ops.append({
                "type": "format",
                "title": f"Format {part_data['name']} [{fs.upper()}] Label: '{label}'",
                "device": part_data["name"],
                "fsType": fs,
                "label": label
            })
            self.update_pending_ui()

    def on_resize_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            QMessageBox.information(self, "Resize Partition", "Pilih partisi fisik yang ingin di-resize.")
            return
        if self.selected_part.get("is_system"):
            QMessageBox.warning(self, "Proteksi OS", "DILARANG: Partisi OS aktif tidak dapat di-resize!")
            return
        self.open_resize_dialog(self.selected_disk, self.selected_part)

    def open_resize_dialog(self, disk_data, part_data):
        dlg = ResizeDialog(disk_data, part_data, self)
        if dlg.exec():
            new_mb = dlg.get_new_size_mb()
            self.pending_ops.append({
                "type": "resize",
                "title": f"Resize partisi {part_data['name']} ke {new_mb} MB",
                "disk": disk_data["name"],
                "partition": part_data["name"],
                "newSizeMb": new_mb
            })
            self.update_pending_ui()

    def on_label_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            QMessageBox.information(self, "Change Label", "Pilih partisi fisik untuk mengubah label.")
            return
        self.open_label_dialog(self.selected_part)

    def open_label_dialog(self, part_data):
        dlg = LabelDialog(part_data, self)
        if dlg.exec():
            new_lbl = dlg.get_label()
            self.pending_ops.append({
                "type": "label",
                "title": f"Ubah label {part_data['name']} menjadi '{new_lbl}'",
                "partition": part_data["name"],
                "fsType": part_data.get("fstype") or "fat32",
                "newLabel": new_lbl
            })
            self.update_pending_ui()

    def on_delete_clicked(self):
        if not self.selected_part or self.selected_part.get("is_unallocated"):
            QMessageBox.information(self, "Delete Partition", "Pilih partisi fisik yang ingin dihapus.")
            return
        if self.selected_part.get("is_system"):
            QMessageBox.warning(self, "Proteksi OS", "DILARANG: Partisi OS aktif dilindungi dari penghapusan!")
            return
        self.queue_delete(self.selected_part)

    def queue_delete(self, part_data):
        self.pending_ops.append({
            "type": "delete",
            "title": f"Hapus partisi fisik {part_data['name']}",
            "partition": part_data["name"]
        })
        self.update_pending_ui()

    def on_wipe_clicked(self):
        if not self.selected_disk:
            QMessageBox.information(self, "Wipe Disk", "Pilih drive disk fisik yang ingin di-wipe.")
            return
        if self.selected_disk.get("is_system"):
            QMessageBox.warning(self, "Proteksi OS", "DILARANG: Drive OS aktif dilindungi dari wipe!")
            return
        self.open_wipe_dialog(self.selected_disk)

    def open_wipe_dialog(self, disk_data):
        ret = QMessageBox.question(
            self, "Konfirmasi Wipe Disk",
            f"PERINGATAN: Seluruh partisi dan data pada {disk_data['path']} akan dibersihkan!\nLanjutkan?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if ret == QMessageBox.StandardButton.Yes:
            self.pending_ops.append({
                "type": "wipe",
                "title": f"Wipe drive {disk_data['name']} clean",
                "disk": disk_data["name"],
                "zeroFill": False
            })
            self.update_pending_ui()

    def open_create_dialog(self, disk_data, part_data):
        max_mb = max(100, int(part_data.get("size", 1024*1024*100) / (1024 * 1024)))
        self.pending_ops.append({
            "type": "create",
            "title": f"Buat partisi FAT32 ({max_mb} MB) di {disk_data['name']}",
            "disk": disk_data["name"],
            "startB": part_data.get("start_b", 0),
            "sizeMb": max_mb,
            "fsType": "fat32",
            "label": "VOLUME_BARU"
        })
        self.update_pending_ui()

    def on_discard_clicked(self):
        self.pending_ops = []
        self.update_pending_ui()
        self.status_bar.showMessage("Seluruh antrean operasi dibatalkan.")

    def update_pending_ui(self):
        self.pending_list.clear()
        for i, op in enumerate(self.pending_ops):
            self.pending_list.addItem(f"{i+1}. {op['title']}")
        
        count = len(self.pending_ops)
        if count > 0:
            self.btn_apply.setText(f"Apply ({count})")
            self.status_bar.showMessage(f"Ada {count} operasi tertunda. Klik Apply untuk menerapkan.")
        else:
            self.btn_apply.setText("Apply")
            self.status_bar.showMessage("Siap.")

    def on_apply_clicked(self):
        if not self.pending_ops:
            QMessageBox.information(
                self, "Tidak Ada Operasi Tertunda",
                "Antrean operasi saat ini kosong.\n\n"
                "Silakan pilih partisi flashdisk atau storage pada tabel/diagram, "
                "lalu gunakan menu Format, Resize, atau Delete untuk menambahkan tindakan ke antrean.\n"
                "Setelah itu klik tombol Apply untuk menerapkannya secara fisik ke disk."
            )
            return

        dlg = ApplyProgressDialog(self.pending_ops, self)
        dlg.exec()
        
        self.pending_ops = []
        self.update_pending_ui()
        self.refresh_disks()


def main():
    QApplication.setStyle("Fusion")
    app = QApplication(sys.argv)
    app.setApplicationName("MegaParted")
    
    font = app.font()
    font.setFamily("IBM Plex Sans, Ubuntu Sans, Segoe UI, sans-serif")
    font.setPointSize(9)
    app.setFont(font)

    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
