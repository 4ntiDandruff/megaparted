#!/usr/bin/env python3
"""
MegaParted - Modern Linux Disk Utility
Direct visual port of Megapass Hälsa Design System (jam.megapass.web.id)
100% Native Linux PyQt6 GUI - Zero Browser, Zero Webview, Zero HTTP Server

Design System Core Tokens (2D Flat Matte Adaptation):
- Colors:
  * ground:   #0F1012 (OLED Soft Dark Background)
  * frame:    #17181B (Sidebar / Inset Surface)
  * card:     #1F2024 (Primary Card Surface)
  * card-alt: #26272B (Hover / Interactive Surface)
  * line:     #28292E (Subtle Inset Border 1px)
  * line-2:   #383A42 (Hover Border 1px)
  * accent:   #0284c7 / #38bdf8 (Muted Sky Blue Accent)
  * on-accent:#FFFFFF (Crisp White Contrast Text on Accent)
  * ink:      #F1F2F4 (Primary Text Crisp White)
  * muted:    #A3A4AA (Secondary Metadata Muted Gray)
  * bad:      #F29A86 (Danger / Warning Soft Coral Red)
  * bad-bg:   #2A1716 (Danger Button Background)
- Geometry:
  * Cards: Inset 1px line, concentric rounded corners (outer 18px/16px -> inner 9px/8px)
  * Action Bar: Tactile flat matte buttons with contextual tooltips
  * Layout: Single consolidated viewport, zero overlap, breathing room lega
"""
__version__ = "0.1.0"
import atexit
import os
import shutil
import sys
import tempfile

if not os.environ.get("WAYLAND_DISPLAY") and os.path.exists(f"/run/user/{os.getuid()}/wayland-0"):
    os.environ["WAYLAND_DISPLAY"] = "wayland-0"
if not os.environ.get("XDG_RUNTIME_DIR"):
    os.environ["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
if not os.environ.get("QT_QPA_PLATFORM"):
    os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"

from PyQt6 import QtSvg
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QRectF, QSize, QByteArray
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QIcon, QPainterPath
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QSplitter, QListWidget, QListWidgetItem, QLabel, QPushButton,
    QDialog, QLineEdit, QComboBox, QSpinBox, QSlider, QMessageBox,
    QProgressBar, QTextEdit, QFrame, QSizePolicy, QStyledItemDelegate, QStyle
)

import disk_engine

# --- VECTOR SVG ICONS (STROKE 2.0PX BOLD & CRISP MEGAPASS STYLE) ---
SVG_ICONS = {
    "disk": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>''',
    "usb": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="10" width="10" height="11" rx="2.5"/><path d="M9 10V4.5A1.5 1.5 0 0 1 10.5 3h3A1.5 1.5 0 0 1 15 4.5V10"/><circle cx="11" cy="6" r="0.75" fill="{color}"/><circle cx="13" cy="6" r="0.75" fill="{color}"/></svg>''',
    "format": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m7 21-4.3-4.3c-1-1-1-2.5 0-3.4l9.6-9.6c1-1 2.5-1 3.4 0l5.6 5.6c1 1 1 2.5 0 3.4L13 21"/><path d="M22 21H7"/><path d="m5 11 9 9"/></svg>''',
    "resize": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>''',
    "plus": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>''',
    "trash": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>''',
    "tag": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>''',
    "refresh": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.2"/></svg>''',
    "check": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>''',
    "wipe": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/></svg>''',
    "lock": '''<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>'''
}

# Ikon arrow sementara untuk Qt StyleSheet QComboBox & QSpinBox (dibersihkan saat exit)
_ICON_TMP_DIR = tempfile.mkdtemp(prefix="megaparted_ui_")
atexit.register(lambda: shutil.rmtree(_ICON_TMP_DIR, ignore_errors=True))
_CHEV_DOWN_SVG = os.path.join(_ICON_TMP_DIR, "chev_down.svg")
_CHEV_UP_SVG = os.path.join(_ICON_TMP_DIR, "chev_up.svg")
with open(_CHEV_DOWN_SVG, "w", encoding="utf-8") as _f:
    _f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#A3A4AA" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>')
with open(_CHEV_UP_SVG, "w", encoding="utf-8") as _f:
    _f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#A3A4AA" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="18 15 12 9 6 15"/></svg>')

def render_svg_icon(name: str, color: str = "#A3A4AA", size: int = 18) -> QIcon:
    raw_svg = SVG_ICONS.get(name, SVG_ICONS["disk"]).format(color=color)
    renderer = QtSvg.QSvgRenderer(QByteArray(raw_svg.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


# --- PALET WARNA PARTISI (HALSA MEGAPASS STYLE) ---
FS_COLORS = {
    "fat32": "#0284c7",       # Sky Blue 600
    "vfat": "#0284c7",
    "ntfs": "#2563eb",        # Royal Blue 600
    "ext4": "#059669",        # Emerald 600
    "exfat": "#0d9488",       # Teal 600
    "btrfs": "#6366f1",       # Indigo 500
    "swap": "#d97706",        # Amber 600
    "unallocated": "#17181B", # Inset Frame (Free space)
    "raw": "#26272B"          # Card-alt
}

def get_fs_color(fs_type: str, is_unallocated: bool = False) -> str:
    if is_unallocated:
        return FS_COLORS["unallocated"]
    return FS_COLORS.get((fs_type or "").lower(), FS_COLORS["raw"])


# --- SIDEBAR DELEGATE (MEGAPASS HALSA STYLE) ---
class HalsaDriveDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        w = option.widget.width() - 16 if option.widget else 260
        return QSize(w, 68)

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

        # Background Card (.halsa-card)
        bg_path = QPainterPath()
        bg_path.addRoundedRect(QRectF(rect), 14, 14)

        if is_selected:
            painter.fillPath(bg_path, QColor("#1F2024"))
            painter.setPen(QPen(QColor("#38bdf8" if is_usb else "#52525b"), 1.25))
            painter.drawPath(bg_path)
        elif is_hover:
            painter.fillPath(bg_path, QColor("#17181B"))
            painter.setPen(QPen(QColor("#383A42"), 1))
            painter.drawPath(bg_path)
        else:
            painter.fillPath(bg_path, QColor("#141518"))
            painter.setPen(QPen(QColor("#222328"), 1))
            painter.drawPath(bg_path)

        # Icon Squircle Badge
        icon_cx = rect.left() + 28
        icon_cy = rect.top() + rect.height() // 2
        plate_rect = QRectF(icon_cx - 17, icon_cy - 17, 34, 34)
        plate_path = QPainterPath()
        plate_path.addRoundedRect(plate_rect, 7, 7)
        
        plate_color = QColor("#1e293b") if (is_usb and is_selected) else (QColor("#26272B") if is_selected else QColor("#1B1C20"))
        painter.fillPath(plate_path, plate_color)

        icon_color = "#38bdf8" if is_usb else "#A3A4AA"
        icon_svg = render_svg_icon("usb" if is_usb else "disk", icon_color, 18)
        icon_svg.paint(painter, int(icon_cx - 9), int(icon_cy - 9), 18, 18)

        # Text: Drive Node (ukur lebar aktual agar aman untuk NVME0N1 / MMCBLK0)
        text_x = rect.left() + 56
        f_title = QFont("Ubuntu Sans", 10, QFont.Weight.Bold)
        painter.setFont(f_title)
        painter.setPen(QColor("#F1F2F4" if is_selected else "#D2D3D7"))
        painter.drawText(text_x, rect.top() + 24, name)
        name_w = painter.fontMetrics().horizontalAdvance(name)

        # Text: Size Metadata
        f_size = QFont("Ubuntu Sans", 9, QFont.Weight.Medium)
        painter.setFont(f_size)
        painter.setPen(QColor("#38bdf8" if (is_selected and is_usb) else "#A3A4AA"))
        painter.drawText(text_x + max(name_w + 10, 52), rect.top() + 24, f"-  {size}")

        # Text: Model Line
        f_sub = QFont("Ubuntu Sans", 9)
        painter.setFont(f_sub)
        painter.setPen(QColor("#A3A4AA" if is_selected else "#6C6E76"))
        elided_model = painter.fontMetrics().elidedText(model, Qt.TextElideMode.ElideRight, rect.width() - 72)
        painter.drawText(text_x, rect.top() + 45, elided_model)

        painter.restore()


# --- MEGAPASS SEGMENTED PARTITION BAR ---
class HalsaPartitionBar(QWidget):
    partitionSelected = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.partitions = []
        self.selected_partition = None
        self._segment_rects = []
        self._legend_rects = []
        self.setMinimumHeight(88)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def _compute_segment_widths(self, total_w: int, gap: int) -> list:
        n = len(self.partitions)
        if n == 0 or total_w <= 0:
            return []
        usable_w = max(total_w - gap * (n - 1), n * 14)
        min_w = 18 if usable_w >= n * 24 else max(8, usable_w // n)
        sizes = [max(p.get("size", 1), 1) for p in self.partitions]
        total_bytes = sum(sizes)

        raw = [max(min_w, (s / total_bytes) * usable_w) for s in sizes]
        excess = sum(raw) - usable_w
        if excess > 0:
            adjustable = [max(0.0, rw - min_w) for rw in raw]
            adj_sum = sum(adjustable)
            if adj_sum > 0:
                raw = [rw - excess * (adj / adj_sum) for rw, adj in zip(raw, adjustable)]

        widths = [max(min_w, int(round(rw))) for rw in raw]
        diff = usable_w - sum(widths)
        if widths:
            idx_max = max(range(len(widths)), key=lambda idx: widths[idx])
            widths[idx_max] = max(min_w, widths[idx_max] + diff)
        return widths

    def _update_preferred_height(self):
        w = max(self.width(), 540)
        rows = self._build_legend_rows(w)
        bar_y = 6
        bar_h = 36
        legend_top = bar_y + bar_h + 12
        total_h = max(84, legend_top + max(1, len(rows)) * 22 + 4)
        if self.minimumHeight() != total_h:
            self.setMinimumHeight(total_h)
            self.updateGeometry()

    def _build_legend_rows(self, max_w: int) -> list:
        f_lbl = QFont("Ubuntu Sans", 9, QFont.Weight.Bold)
        fm = self.fontMetrics() if self.font() else None
        rows = []
        cur_row = []
        cur_x = 0
        item_gap = 18

        for p in self.partitions:
            name_text = p.get("name", "Part")
            size_text = p.get("size_human", "")
            label_str = f"{name_text} - {size_text}"
            text_w = len(label_str) * 7 if fm is None else fm.horizontalAdvance(label_str) + 12
            chip_w = 14 + text_w + 6
            if cur_row and cur_x + chip_w > max_w:
                rows.append(cur_row)
                cur_row = []
                cur_x = 0
            cur_row.append((p, label_str, chip_w))
            cur_x += chip_w + item_gap
        if cur_row:
            rows.append(cur_row)
        return rows

    def set_layout(self, partitions: list, selected=None):
        self.partitions = partitions or []
        self.selected_partition = selected if selected in self.partitions else (self.partitions[0] if self.partitions else None)
        self._update_preferred_height()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_preferred_height()

    def select_partition(self, part):
        self.selected_partition = part
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        bar_h = 36
        bar_y = 6
        gap = 5
        self._segment_rects = []
        self._legend_rects = []

        if not self.partitions:
            bg_path = QPainterPath()
            bg_path.addRoundedRect(QRectF(0, bar_y, w, bar_h), 10, 10)
            painter.fillPath(bg_path, QColor("#17181B"))
            painter.setPen(QPen(QColor("#28292E"), 1.0))
            painter.drawPath(bg_path)
            painter.setPen(QColor("#A3A4AA"))
            painter.setFont(QFont("Ubuntu Sans", 10))
            painter.drawText(QRectF(0, bar_y, w, bar_h), Qt.AlignmentFlag.AlignCenter, "Tidak ada data partisi pada drive ini")
            return

        widths = self._compute_segment_widths(w, gap)
        current_x = 0

        for i, (p, p_w) in enumerate(zip(self.partitions, widths)):
            rect = QRectF(current_x, bar_y, p_w, bar_h)
            self._segment_rects.append((rect, p))
            is_unalloc = p.get("is_unallocated", False)
            is_sel = (self.selected_partition == p)

            fs = p.get("fstype", "")
            base_col = QColor(get_fs_color(fs, is_unalloc))

            seg_path = QPainterPath()
            seg_path.addRoundedRect(rect, 7, 7)

            painter.save()
            painter.setClipPath(seg_path)
            painter.fillPath(seg_path, base_col)

            # Pola arsir unallocated di dalam clip region
            if is_unalloc:
                hatch_pen = QPen(QColor("#28292E"), 1.25)
                painter.setPen(hatch_pen)
                for step in range(-bar_h, int(p_w) + bar_h, 8):
                    painter.drawLine(int(current_x + step), bar_y, int(current_x + step + bar_h), bar_y + bar_h)
            painter.restore()

            # Border seleksi 2D Flat Kontras
            if is_sel:
                painter.setPen(QPen(QColor("#38bdf8"), 1.5))
                painter.drawPath(seg_path)
            else:
                painter.setPen(QPen(QColor("#28292E"), 1.0))
                painter.drawPath(seg_path)

            current_x += p_w + gap

        # Render Legend Chips Rapih Anti-Tumpuk di Bawah Balok
        rows = self._build_legend_rows(w)
        legend_y = bar_y + bar_h + 12
        item_gap = 18

        for row_idx, row in enumerate(rows):
            lx = 2
            ly = legend_y + row_idx * 22
            for p, label_str, chip_w in row:
                is_unalloc = p.get("is_unallocated", False)
                is_sel = (self.selected_partition == p)
                fs = p.get("fstype", "")
                base_col = QColor(get_fs_color(fs, is_unalloc))
                dot_color = QColor("#38bdf8") if is_sel else (base_col if not is_unalloc else QColor("#A3A4AA"))

                painter.setBrush(dot_color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QPoint(int(lx + 4), int(ly + 9)), 4, 4)

                f_lbl = QFont("Ubuntu Sans", 9, QFont.Weight.Bold if is_sel else QFont.Weight.Medium)
                painter.setFont(f_lbl)
                painter.setPen(QColor("#F1F2F4" if is_sel else "#A3A4AA"))
                chip_rect = QRectF(lx, ly, chip_w, 18)
                painter.drawText(QRectF(lx + 14, ly, chip_w - 14, 18),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                                 label_str)
                self._legend_rects.append((chip_rect, p))
                lx += chip_w + item_gap

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.partitions:
            pos = event.position()
            for rect, p in self._segment_rects + self._legend_rects:
                if rect.contains(pos):
                    self.selected_partition = p
                    self.update()
                    self.partitionSelected.emit(p)
                    return


# --- DIALOG-DIALOG OPERASI NATIVE (FORMAT, RESIZE, LABEL, CREATE) ---
class HalsaDialog(QDialog):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setStyleSheet(f"""
            QDialog {{
                background-color: #17181B;
                color: #F1F2F4;
                font-family: 'Ubuntu Sans', 'IBM Plex Sans', sans-serif;
                border: 1px solid #28292E;
                border-radius: 16px;
            }}
            QLabel {{
                color: #A3A4AA;
                font-size: 13px;
            }}
            QLineEdit, QComboBox, QSpinBox {{
                background-color: #1F2024;
                border: 1px solid #28292E;
                border-radius: 8px;
                padding: 8px 12px;
                color: #F1F2F4;
                font-size: 13px;
            }}
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
                border: 1px solid #0284c7;
            }}
            QComboBox {{
                padding-right: 32px;
            }}
            QComboBox::drop-down {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 28px;
                border-left: 1px solid #28292E;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
            }}
            QComboBox::down-arrow {{
                image: url({_CHEV_DOWN_SVG});
                width: 12px;
                height: 12px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #17181B;
                border: 1px solid #28292E;
                border-radius: 8px;
                selection-background-color: #26272B;
                selection-color: #F1F2F4;
                color: #D2D3D7;
                padding: 4px;
                outline: none;
            }}
            QSpinBox {{
                padding-right: 26px;
            }}
            QSpinBox::up-button {{
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 22px;
                background-color: #26272B;
                border-left: 1px solid #28292E;
                border-top-right-radius: 7px;
            }}
            QSpinBox::down-button {{
                subcontrol-origin: border;
                subcontrol-position: bottom right;
                width: 22px;
                background-color: #26272B;
                border-left: 1px solid #28292E;
                border-bottom-right-radius: 7px;
            }}
            QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
                background-color: #32343B;
            }}
            QSpinBox::up-arrow {{
                image: url({_CHEV_UP_SVG});
                width: 10px;
                height: 10px;
            }}
            QSpinBox::down-arrow {{
                image: url({_CHEV_DOWN_SVG});
                width: 10px;
                height: 10px;
            }}
            QSlider::groove:horizontal {{
                height: 6px;
                background: #141518;
                border: 1px solid #28292E;
                border-radius: 3px;
            }}
            QSlider::sub-page:horizontal {{
                background: #0284c7;
                border-radius: 3px;
            }}
            QSlider::handle:horizontal {{
                background: #F1F2F4;
                border: 1px solid #28292E;
                width: 16px;
                height: 16px;
                margin: -5px 0;
                border-radius: 8px;
            }}
            QSlider::handle:horizontal:hover {{
                background: #38bdf8;
            }}
            QPushButton {{
                background-color: #26272B;
                border: 1px solid #28292E;
                border-radius: 8px;
                padding: 8px 18px;
                color: #D2D3D7;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: #32343B;
                color: #F1F2F4;
            }}
            QPushButton#primaryBtn {{
                background-color: #0284c7;
                border: 1px solid #0369a1;
                border-radius: 8px;
                color: #FFFFFF;
                font-weight: 700;
            }}
            QPushButton#primaryBtn:hover {{
                background-color: #0369a1;
            }}
        """)

class FormatDialog(HalsaDialog):
    def __init__(self, part_data: dict, parent=None):
        super().__init__(f"Format Partition - {part_data['name']}", parent)
        self.setFixedWidth(400)
        self.part_data = part_data

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        info_lbl = QLabel(f"Partisi Terpilih: <b style='color:#F1F2F4;'>/dev/{part_data['name']}</b> ({part_data.get('size_human', '')})")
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
        fs = self.fs_combo.currentText()
        lbl = self.label_edit.text().strip() or "PARTISI"
        if fs in ["fat32", "vfat"]:
            lbl = lbl[:11].upper()
        elif fs in ["ext4", "ext3", "ext2"]:
            lbl = lbl[:16]
        else:
            lbl = lbl[:32]
        return {
            "label": lbl,
            "fsType": fs
        }

class CreatePartitionDialog(HalsaDialog):
    def __init__(self, free_data: dict, parent=None):
        super().__init__("Buat Partisi Baru di Free Space", parent)
        self.setFixedWidth(440)
        self.free_data = free_data
        self.max_mb = max(10, int(free_data.get("size", 1048576) / (1024 * 1024)))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        layout.addWidget(QLabel(f"Ruang Bebas Tersedia: <b style='color:#F1F2F4;'>{free_data.get('size_human', '')}</b> ({self.max_mb:,} MB)"))

        # Label Kapasitas & Live Human Readable Indicator
        cap_header = QHBoxLayout()
        cap_header.addWidget(QLabel("Ukuran Partisi Baru:"))
        cap_header.addStretch()
        self.lbl_human_val = QLabel(f"{free_data.get('size_human', '')}", self)
        self.lbl_human_val.setStyleSheet("color: #38bdf8; font-weight: 700; font-size: 13px;")
        cap_header.addWidget(self.lbl_human_val)
        layout.addLayout(cap_header)

        # Kontrol Sinkron Slider & SpinBox
        spin_slider_box = QHBoxLayout()
        spin_slider_box.setSpacing(12)

        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(10, self.max_mb)
        self.slider.setValue(self.max_mb)

        self.size_spin = QSpinBox(self)
        self.size_spin.setRange(10, self.max_mb)
        self.size_spin.setValue(self.max_mb)
        self.size_spin.setFixedWidth(140)
        self.size_spin.setSuffix(" MB")

        spin_slider_box.addWidget(self.slider, 1)
        spin_slider_box.addWidget(self.size_spin)
        layout.addLayout(spin_slider_box)

        # Connect Sinkronisasi Slider & SpinBox
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.size_spin.valueChanged.connect(self._on_spin_changed)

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

    def _on_slider_changed(self, val):
        self.size_spin.blockSignals(True)
        self.size_spin.setValue(val)
        self.size_spin.blockSignals(False)
        self.lbl_human_val.setText(disk_engine.format_bytes(val * 1024 * 1024))

    def _on_spin_changed(self, val):
        self.slider.blockSignals(True)
        self.slider.setValue(val)
        self.slider.blockSignals(False)
        self.lbl_human_val.setText(disk_engine.format_bytes(val * 1024 * 1024))

    def get_data(self):
        fs = self.fs_combo.currentText()
        lbl = self.label_edit.text().strip() or "PARTISI_BARU"
        if fs in ["fat32", "vfat"]:
            lbl = lbl[:11].upper()
        elif fs in ["ext4", "ext3", "ext2"]:
            lbl = lbl[:16]
        else:
            lbl = lbl[:32]
        return {
            "sizeMb": self.size_spin.value(),
            "fsType": fs,
            "label": lbl
        }

class ResizeDialog(HalsaDialog):
    def __init__(self, part_data: dict, parent=None):
        super().__init__(f"Resize Partition - {part_data['name']}", parent)
        self.setFixedWidth(460)
        self.part_data = part_data
        bounds = disk_engine.get_resize_bounds(part_data)
        self.min_mb = bounds["min_mb"]
        self.max_mb = bounds["max_mb"]
        self.curr_mb = bounds["curr_mb"]
        used_b = bounds["used_bytes"]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        fs_label = (bounds["fstype"] or "raw").upper()
        used_str = disk_engine.format_bytes(used_b) if used_b is not None else "Tidak diketahui"
        layout.addWidget(QLabel(
            f"Partisi: <b style='color:#F1F2F4;'>/dev/{part_data['name']}</b> ({part_data.get('size_human', '')} - {fs_label})"
        ))
        layout.addWidget(QLabel(
            f"Data Terpakai: <b style='color:#F1F2F4;'>{used_str}</b>  |  "
            f"Batas Aman: <b style='color:#38bdf8;'>{self.min_mb:,} MB - {self.max_mb:,} MB</b>"
        ))

        cap_header = QHBoxLayout()
        cap_header.addWidget(QLabel("Target Kapasitas Baru:"))
        cap_header.addStretch()
        self.lbl_human_val = QLabel(f"{part_data.get('size_human', '')}", self)
        self.lbl_human_val.setStyleSheet("color: #38bdf8; font-weight: 700; font-size: 13px;")
        cap_header.addWidget(self.lbl_human_val)
        layout.addLayout(cap_header)

        spin_slider_box = QHBoxLayout()
        spin_slider_box.setSpacing(12)

        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(self.min_mb, self.max_mb)
        self.slider.setValue(self.curr_mb)
        self.slider.setEnabled(self.max_mb > self.min_mb)

        self.size_spin = QSpinBox(self)
        self.size_spin.setRange(self.min_mb, self.max_mb)
        self.size_spin.setValue(self.curr_mb)
        self.size_spin.setFixedWidth(148)
        self.size_spin.setSuffix(" MB")
        self.size_spin.setEnabled(self.max_mb > self.min_mb)

        spin_slider_box.addWidget(self.slider, 1)
        spin_slider_box.addWidget(self.size_spin)
        layout.addLayout(spin_slider_box)

        self.slider.valueChanged.connect(self._on_slider_changed)
        self.size_spin.valueChanged.connect(self._on_spin_changed)

        btn_box = QHBoxLayout()
        btn_box.addStretch()
        cancel_btn = QPushButton("Batal", self)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Tambah ke Antrean", self)
        ok_btn.setObjectName("primaryBtn")
        ok_btn.setEnabled(self.max_mb > self.min_mb)
        ok_btn.clicked.connect(self.accept)
        btn_box.addWidget(cancel_btn)
        btn_box.addWidget(ok_btn)
        layout.addLayout(btn_box)

    def _on_slider_changed(self, val):
        self.size_spin.blockSignals(True)
        self.size_spin.setValue(val)
        self.size_spin.blockSignals(False)
        self.lbl_human_val.setText(disk_engine.format_bytes(val * 1024 * 1024))

    def _on_spin_changed(self, val):
        self.slider.blockSignals(True)
        self.slider.setValue(val)
        self.slider.blockSignals(False)
        self.lbl_human_val.setText(disk_engine.format_bytes(val * 1024 * 1024))

    def get_size_mb(self):
        return self.size_spin.value()

class ChangeLabelDialog(HalsaDialog):
    def __init__(self, part_data: dict, parent=None):
        super().__init__(f"Ganti Label - {part_data['name']}", parent)
        self.setFixedWidth(380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        layout.addWidget(QLabel(f"Partisi: <b style='color:#F1F2F4;'>/dev/{part_data['name']}</b> ({part_data.get('fstype', '').upper()})"))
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


# --- APLIKASI UTAMA (MEGAPASS HALSA WORKBENCH CLOCK INSPIRED) ---
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"MegaParted v{__version__} — Zero-Bloat Partition Assistant")
        self.resize(1140, 740)
        self.setMinimumSize(980, 640)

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
                background-color: #0F1012;
                font-family: 'Ubuntu Sans', 'IBM Plex Sans', sans-serif;
            }
            QWidget {
                color: #F1F2F4;
                font-family: 'Ubuntu Sans', 'IBM Plex Sans', sans-serif;
            }
            /* SIDEBAR DRIVE LIST (FRAME BG) */
            QListWidget#driveList {
                background-color: #0F1012;
                border: none;
                outline: none;
                padding: 6px 4px;
            }
            QSplitter::handle {
                background-color: #1D1E22;
            }
            /* HALSA CARD SURFACES */
            QFrame.halsaCard {
                background-color: #17181B;
                border: 1px solid #28292E;
                border-radius: 18px;
            }
            /* TACTILE PROMINENT ACTION BUTTONS (HIGH VISIBILITY) */
            QPushButton.halsaActionBtn {
                background-color: #1F2024;
                border: 1px solid #32343B;
                border-radius: 9px;
                padding: 10px 18px;
                color: #F1F2F4;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton.halsaActionBtn:hover {
                background-color: #2A2B31;
                border-color: #52525b;
                color: #FFFFFF;
            }
            QPushButton.halsaActionBtn:disabled {
                background-color: #151618;
                border-color: #222327;
                color: #4C4E56;
            }
            /* PRIMARY LIME PILL (SIGNATURE MEGAPASS) */
            QPushButton#primaryAction {
                background-color: #0284c7;
                border: 1px solid #0369a1;
                border-radius: 9px;
                padding: 10px 20px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#primaryAction:hover {
                background-color: #0369a1;
            }
            QPushButton#primaryAction:disabled {
                background-color: #1F2024;
                border-color: #28292E;
                color: #555760;
            }
            /* DANGER RED PILL */
            QPushButton#dangerAction {
                background-color: #2A1716;
                border: 1px solid #482120;
                border-radius: 9px;
                padding: 10px 18px;
                color: #F29A86;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#dangerAction:hover {
                background-color: #3C1E1D;
                border-color: #F29A86;
                color: #FFFFFF;
            }
            QPushButton#dangerAction:disabled {
                background-color: #141518;
                border-color: #1D1E22;
                color: #555760;
            }
            /* GLOBAL TOOLTIP STYLING (HÄLSA MATTE) */
            QToolTip {
                background-color: #17181B;
                color: #F1F2F4;
                border: 1px solid #28292E;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }
            /* GLOBAL QMESSAGEBOX STYLING (HÄLSA 2D FLAT) */
            QMessageBox {
                background-color: #17181B;
                border: 1px solid #28292E;
                border-radius: 16px;
            }
            QMessageBox QLabel {
                color: #F1F2F4;
                font-size: 13px;
                min-width: 280px;
            }
            QMessageBox QPushButton {
                background-color: #26272B;
                border: 1px solid #28292E;
                border-radius: 8px;
                padding: 8px 18px;
                color: #D2D3D7;
                font-size: 13px;
                font-weight: 600;
                min-width: 75px;
            }
            QMessageBox QPushButton:hover {
                background-color: #32343B;
                color: #F1F2F4;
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
        # 1. SIDEBAR KIRI (MEGAPASS FRAME)
        # ==========================================
        sidebar = QWidget(splitter)
        sidebar.setMinimumWidth(280)
        sidebar.setMaximumWidth(330)
        sidebar.setStyleSheet("background-color: #0F1012;")
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 16, 14, 16)
        sb_layout.setSpacing(12)

        # App Brand Header
        brand_box = QHBoxLayout()
        lbl_app = QLabel("<b>MegaParted</b>", sidebar)
        lbl_app.setStyleSheet("font-size: 16px; color: #F1F2F4; font-weight: 800; letter-spacing: 0.5px;")
        
        self.btn_refresh = QPushButton(sidebar)
        self.btn_refresh.setIcon(render_svg_icon("refresh", "#A3A4AA", 15))
        self.btn_refresh.setIconSize(QSize(15, 15))
        self.btn_refresh.setFixedSize(36, 36)
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.setToolTip("Pindai Ulang Drive")
        self.btn_refresh.setStyleSheet("""
            QPushButton { background-color: #17181B; border: 1px solid #28292E; border-radius: 8px; }
            QPushButton:hover { background-color: #26272B; border-color: #383A42; }
        """)
        self.btn_refresh.clicked.connect(self.refresh_disks)
        
        brand_box.addWidget(lbl_app)
        brand_box.addStretch()
        brand_box.addWidget(self.btn_refresh)
        sb_layout.addLayout(brand_box)

        # Eyebrow Section
        lbl_drives_title = QLabel("PHYSICAL STORAGE", sidebar)
        lbl_drives_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #6C6E76; letter-spacing: 1px;")
        sb_layout.addWidget(lbl_drives_title)

        # Drive List dengan Custom Delegate
        self.drive_list = QListWidget(sidebar)
        self.drive_list.setObjectName("driveList")
        self.drive_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.drive_delegate = HalsaDriveDelegate(self.drive_list)
        self.drive_list.setItemDelegate(self.drive_delegate)
        self.drive_list.itemClicked.connect(self.on_drive_item_clicked)
        sb_layout.addWidget(self.drive_list)

        # Pending Queue Box (Island)
        self.queue_card = QFrame(sidebar)
        self.queue_card.setObjectName("queueCard")
        self.queue_card.setStyleSheet("QFrame#queueCard { background-color: #17181B; border: 1px solid #28292E; border-radius: 16px; }")
        q_layout = QVBoxLayout(self.queue_card)
        q_layout.setContentsMargins(14, 14, 14, 14)
        q_layout.setSpacing(10)

        self.lbl_queue_status = QLabel("0 Operasi Menunggu", self.queue_card)
        self.lbl_queue_status.setStyleSheet("color: #A3A4AA; font-size: 12px; font-weight: 600;")
        q_layout.addWidget(self.lbl_queue_status)

        self.btn_apply = QPushButton(" Terapkan Operasi", self.queue_card)
        self.btn_apply.setObjectName("primaryAction")
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.setIcon(render_svg_icon("check", "#555760", 15))
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self.on_apply_operations)
        q_layout.addWidget(self.btn_apply)

        sb_layout.addWidget(self.queue_card)
        splitter.addWidget(sidebar)

        # ==========================================
        # 2. MAIN WORKSPACE (KANAN - HALSA SINGLE-CARD CLEAN FLOW)
        # ==========================================
        right_container = QWidget(splitter)
        right_container.setStyleSheet("background-color: #0F1012;")
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(28, 20, 28, 20)
        right_layout.setSpacing(16)

        # --- A. DRIVE HEADER CARD ---
        self.card_drive_header = QFrame(right_container)
        self.card_drive_header.setProperty("class", "halsaCard")
        dh_layout = QHBoxLayout(self.card_drive_header)
        dh_layout.setContentsMargins(22, 18, 22, 18)
        dh_layout.setSpacing(18)

        self.lbl_drive_icon = QLabel(self.card_drive_header)
        self.lbl_drive_icon.setFixedSize(44, 44)
        dh_layout.addWidget(self.lbl_drive_icon)

        drive_info_v = QVBoxLayout()
        drive_info_v.setSpacing(4)
        self.lbl_drive_name = QLabel("Memuat Drive...", self.card_drive_header)
        self.lbl_drive_name.setStyleSheet("font-size: 19px; font-weight: 700; color: #F1F2F4;")
        self.lbl_drive_meta = QLabel("-", self.card_drive_header)
        self.lbl_drive_meta.setStyleSheet("font-size: 13px; color: #A3A4AA; font-family: monospace;")
        drive_info_v.addWidget(self.lbl_drive_name)
        drive_info_v.addWidget(self.lbl_drive_meta)
        dh_layout.addLayout(drive_info_v)

        dh_layout.addStretch()

        self.btn_wipe_disk = QPushButton(" Wipe Drive", self.card_drive_header)
        self.btn_wipe_disk.setObjectName("dangerAction")
        self.btn_wipe_disk.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_wipe_disk.setIcon(render_svg_icon("wipe", "#F29A86", 16))
        self.btn_wipe_disk.clicked.connect(self.on_wipe_disk_clicked)
        dh_layout.addWidget(self.btn_wipe_disk)

        right_layout.addWidget(self.card_drive_header)

        # --- B. CONSOLIDATED PARTITION & ACTIONS CARD (SATU KARTU UTAMA TIDAK TUMPUK) ---
        self.card_main_workspace = QFrame(right_container)
        self.card_main_workspace.setProperty("class", "halsaCard")
        ws_layout = QVBoxLayout(self.card_main_workspace)
        ws_layout.setContentsMargins(24, 22, 24, 22)
        ws_layout.setSpacing(18)

        # 1. Section Eyebrow Header
        sec_header = QHBoxLayout()
        lbl_v_title = QLabel("VOLUMES & PARTITIONS", self.card_main_workspace)
        lbl_v_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #6C6E76; letter-spacing: 1px;")
        sec_header.addWidget(lbl_v_title)
        sec_header.addStretch()
        self.lbl_part_count = QLabel("0 Partisi", self.card_main_workspace)
        self.lbl_part_count.setStyleSheet("font-size: 12px; color: #A3A4AA; font-weight: 600;")
        sec_header.addWidget(self.lbl_part_count)
        ws_layout.addLayout(sec_header)

        # 2. Halsa Segmented Visual Partition Bar
        self.part_bar = HalsaPartitionBar(self.card_main_workspace)
        self.part_bar.partitionSelected.connect(self.on_partition_selected)
        ws_layout.addWidget(self.part_bar)

        # 3. Dedicated High-Visibility Action Bar (Jelas & Menonjol)
        act_box = QHBoxLayout()
        act_box.setSpacing(10)

        self.btn_format = QPushButton(" Format Partisi", self.card_main_workspace)
        self.btn_format.setProperty("class", "halsaActionBtn")
        self.btn_format.setIcon(render_svg_icon("format", "#D2D3D7", 16))
        self.btn_format.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_format.clicked.connect(self.on_format_clicked)
        act_box.addWidget(self.btn_format)

        self.btn_create = QPushButton(" Partisi Baru", self.card_main_workspace)
        self.btn_create.setProperty("class", "halsaActionBtn")
        self.btn_create.setIcon(render_svg_icon("plus", "#D2D3D7", 16))
        self.btn_create.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_create.clicked.connect(self.on_create_clicked)
        act_box.addWidget(self.btn_create)

        self.btn_resize = QPushButton(" Resize", self.card_main_workspace)
        self.btn_resize.setProperty("class", "halsaActionBtn")
        self.btn_resize.setIcon(render_svg_icon("resize", "#D2D3D7", 16))
        self.btn_resize.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_resize.clicked.connect(self.on_resize_clicked)
        act_box.addWidget(self.btn_resize)

        self.btn_label = QPushButton(" Ganti Label", self.card_main_workspace)
        self.btn_label.setProperty("class", "halsaActionBtn")
        self.btn_label.setIcon(render_svg_icon("tag", "#D2D3D7", 16))
        self.btn_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_label.clicked.connect(self.on_label_clicked)
        act_box.addWidget(self.btn_label)

        self.btn_delete = QPushButton(" Hapus", self.card_main_workspace)
        self.btn_delete.setObjectName("dangerAction")
        self.btn_delete.setIcon(render_svg_icon("trash", "#F29A86", 16))
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.clicked.connect(self.on_delete_clicked)
        act_box.addWidget(self.btn_delete)

        act_box.addStretch()
        ws_layout.addLayout(act_box)

        # Subtle Inset Divider
        divider = QFrame(self.card_main_workspace)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("background-color: #28292E; max-height: 1px; border: none; margin: 4px 0;")
        ws_layout.addWidget(divider)

        # 4. Partition Properties Table (Inset Grid Bersih)
        lbl_p_title = QLabel("PARTITION PROPERTIES", self.card_main_workspace)
        lbl_p_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #6C6E76; letter-spacing: 1px;")
        ws_layout.addWidget(lbl_p_title)

        grid_details = QGridLayout()
        grid_details.setHorizontalSpacing(36)
        grid_details.setVerticalSpacing(12)
        grid_details.setContentsMargins(0, 4, 0, 4)

        lbl_k1 = QLabel("Partition Device:", self.card_main_workspace)
        lbl_k1.setStyleSheet("color: #6C6E76; font-size: 13px; font-weight: 500;")
        self.val_part_name = QLabel("-", self.card_main_workspace)
        self.val_part_name.setStyleSheet("font-size: 13px; font-weight: 600; color: #F1F2F4; font-family: monospace;")

        lbl_k2 = QLabel("File System:", self.card_main_workspace)
        lbl_k2.setStyleSheet("color: #6C6E76; font-size: 13px; font-weight: 500;")
        self.val_part_fs = QLabel("-", self.card_main_workspace)
        self.val_part_fs.setStyleSheet("font-size: 13px; font-weight: 700; color: #38bdf8;")

        lbl_k3 = QLabel("Capacity:", self.card_main_workspace)
        lbl_k3.setStyleSheet("color: #6C6E76; font-size: 13px; font-weight: 500;")
        self.val_part_size = QLabel("-", self.card_main_workspace)
        self.val_part_size.setStyleSheet("font-size: 13px; font-weight: 600; color: #F1F2F4;")

        lbl_k4 = QLabel("Volume Label:", self.card_main_workspace)
        lbl_k4.setStyleSheet("color: #6C6E76; font-size: 13px; font-weight: 500;")
        self.val_part_label = QLabel("-", self.card_main_workspace)
        self.val_part_label.setStyleSheet("font-size: 13px; font-weight: 600; color: #F1F2F4;")

        lbl_k5 = QLabel("Mount Point:", self.card_main_workspace)
        lbl_k5.setStyleSheet("color: #6C6E76; font-size: 13px; font-weight: 500;")
        self.val_part_mount = QLabel("-", self.card_main_workspace)
        self.val_part_mount.setStyleSheet("font-size: 13px; font-weight: 600; color: #F1F2F4; font-family: monospace;")

        lbl_k6 = QLabel("Protection Status:", self.card_main_workspace)
        lbl_k6.setStyleSheet("color: #6C6E76; font-size: 13px; font-weight: 500;")
        self.val_part_status = QLabel("-", self.card_main_workspace)
        self.val_part_status.setStyleSheet("font-size: 13px; font-weight: 600;")

        # Grid Insertion
        grid_details.addWidget(lbl_k1, 0, 0)
        grid_details.addWidget(self.val_part_name, 0, 1)
        grid_details.addWidget(lbl_k2, 1, 0)
        grid_details.addWidget(self.val_part_fs, 1, 1)
        grid_details.addWidget(lbl_k3, 2, 0)
        grid_details.addWidget(self.val_part_size, 2, 1)

        grid_details.addWidget(lbl_k4, 0, 2)
        grid_details.addWidget(self.val_part_label, 0, 3)
        grid_details.addWidget(lbl_k5, 1, 2)
        grid_details.addWidget(self.val_part_mount, 1, 3)
        grid_details.addWidget(lbl_k6, 2, 2)
        grid_details.addWidget(self.val_part_status, 2, 3)
        grid_details.setColumnStretch(1, 1)
        grid_details.setColumnStretch(3, 1)

        ws_layout.addLayout(grid_details)
        right_layout.addWidget(self.card_main_workspace)

        right_layout.addStretch()
        splitter.addWidget(right_container)
        splitter.setSizes([300, 840])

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
        icon_color = "#38bdf8" if is_usb else "#A3A4AA"
        self.lbl_drive_icon.setPixmap(render_svg_icon("usb" if is_usb else "disk", icon_color, 38).pixmap(38, 38))
        self.lbl_drive_name.setText(f"{model} ({size})")
        
        type_badge = "Removable USB Storage" if is_usb else ("Protected System OS" if is_sys else "Internal Physical Drive")
        self.lbl_drive_meta.setText(f"/dev/{name}  -  {pttype} Partition Table  -  {type_badge}")

        # Proteksi Wipe Disk + Sinkron Warna Ikon + Tooltip
        self.btn_wipe_disk.setEnabled(not is_sys)
        self.btn_wipe_disk.setIcon(render_svg_icon("wipe", "#555760" if is_sys else "#F29A86", 16))
        self.btn_wipe_disk.setToolTip("Drive sistem operasi dilindungi dari Wipe" if is_sys else "Hapus total tabel partisi pada drive ini")

        # Update Layout Balok Partisi
        layout_parts = disk_data.get("layout", []) or disk_data.get("partitions", [])
        self.part_bar.set_layout(layout_parts)
        self.lbl_part_count.setText(f"{len(layout_parts)} Sektor Fisik")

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
            self.val_part_status.setText("<span style='color:#F29A86; font-weight:700;'>Dilindungi (Sistem Linux)</span>")
            self.set_actions_state(format=False, create=False, resize=False, label=False, delete=False, reason="Partisi sistem operasi dilindungi demi keselamatan sistem")
        elif is_unalloc:
            self.val_part_status.setText("<span style='color:#38bdf8; font-weight:700;'>Ruang Kosong Siap Dibuat</span>")
            self.set_actions_state(format=False, create=True, resize=False, label=False, delete=False, reason="Pilih partisi fisik yang sudah terformat untuk aksi ini")
        else:
            fs_lower = (part_data.get("fstype") or "").lower()
            can_resize = fs_lower in disk_engine.SUPPORTED_RESIZE_FS
            self.val_part_status.setText("<span style='color:#7FD19F; font-weight:700;'>Siap Dikelola</span>")
            resize_reason = "" if can_resize else f"Resize aman hanya mendukung EXT2/3/4 & NTFS (bukan {fs_lower.upper() or 'RAW'})"
            self.set_actions_state(format=True, create=False, resize=can_resize, label=True, delete=True, resize_reason=resize_reason)

    def set_actions_state(self, format=False, create=False, resize=False, label=False, delete=False, reason="", resize_reason=""):
        self.btn_format.setEnabled(format)
        self.btn_create.setEnabled(create)
        self.btn_resize.setEnabled(resize)
        self.btn_label.setEnabled(label)
        self.btn_delete.setEnabled(delete)

        self.btn_format.setIcon(render_svg_icon("format", "#D2D3D7" if format else "#4C4E56", 16))
        self.btn_create.setIcon(render_svg_icon("plus", "#D2D3D7" if create else "#4C4E56", 16))
        self.btn_resize.setIcon(render_svg_icon("resize", "#D2D3D7" if resize else "#4C4E56", 16))
        self.btn_label.setIcon(render_svg_icon("tag", "#D2D3D7" if label else "#4C4E56", 16))
        self.btn_delete.setIcon(render_svg_icon("trash", "#F29A86" if delete else "#555760", 16))

        if not format:
            self.btn_format.setToolTip(reason or "Format tidak tersedia untuk partisi ini")
        else:
            self.btn_format.setToolTip("Format ulang partisi terpilih")

        if not create:
            self.btn_create.setToolTip(reason or "Hanya dapat membuat partisi baru di Free Space")
        else:
            self.btn_create.setToolTip("Buat partisi baru pada ruang bebas ini")

        if not resize:
            self.btn_resize.setToolTip(resize_reason or reason or "Resize tidak tersedia untuk partisi ini")
        else:
            self.btn_resize.setToolTip("Ubah kapasitas ukuran partisi terpilih")

        if not label:
            self.btn_label.setToolTip(reason or "Ganti label tidak tersedia")
        else:
            self.btn_label.setToolTip("Ganti nama label volume partisi ini")

        if not delete:
            self.btn_delete.setToolTip(reason or "Partisi tidak dapat dihapus")
        else:
            self.btn_delete.setToolTip("Hapus partisi terpilih dan kembalikan ke Free Space")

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
                "maxEndB": self.selected_part.get("end_b"),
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
            if new_mb == dlg.curr_mb:
                return
            self.pending_ops.append({
                "type": "resize",
                "desc": f"Resize /dev/{self.selected_part['name']} dari {dlg.curr_mb} MB ke {new_mb} MB",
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
        self.btn_apply.setIcon(render_svg_icon("check", "#FFFFFF" if count > 0 else "#555760", 15))
        if count > 0:
            self.btn_apply.setText(f" Terapkan ({count}) Perubahan")
        else:
            self.btn_apply.setText(" Terapkan Operasi")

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
        progress_dlg.setStyleSheet("""
            QDialog {
                background-color: #17181B;
                border: 1px solid #28292E;
                border-radius: 16px;
                color: #F1F2F4;
            }
            QLabel {
                color: #A3A4AA;
                font-size: 13px;
            }
            QProgressBar {
                background-color: #1F2024;
                border: 1px solid #28292E;
                border-radius: 8px;
                text-align: center;
                color: #F1F2F4;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #0284c7;
                border-radius: 5px;
                margin: 2px;
            }
            QTextEdit {
                background-color: #141518;
                border: 1px solid #28292E;
                border-radius: 8px;
                color: #A3A4AA;
                font-family: monospace;
                font-size: 11px;
                padding: 8px;
            }
        """)
        p_layout = QVBoxLayout(progress_dlg)
        p_layout.setContentsMargins(20, 20, 20, 20)
        p_layout.setSpacing(12)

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
                    msg = disk_engine.create_partition_task(op["disk"], op["startB"], op["sizeMb"], op["fsType"], op["label"], op.get("maxEndB"))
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
