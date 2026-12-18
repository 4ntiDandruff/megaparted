"""Refined Light Mode AOMEI Solid Matte 100% borderless QSS theme and semantic colors."""

from __future__ import annotations

from pathlib import Path

PALETTE = {
    "bg_canvas": "#E8EEF5",
    "bg_panel": "#FFFFFF",
    "bg_subtle": "#F3F6FA",
    "bg_track": "#E4EBF3",
    "bg_header": "#EDF2F8",
    "bg_hover": "#E2EAF4",
    "bg_selected": "#D6E7FD",
    "bg_disabled": "#EFF3F8",
    "bg_disk_row": "#EEF3F9",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
    "text_disabled": "#94A3B8",
    "accent": "#0B5ED7",
    "accent_hover": "#094DB1",
    "accent_soft": "#DCEBFE",
    "danger": "#C81E1E",
    "danger_hover": "#9B1C1C",
    "danger_soft": "#FDE8E8",
    "success": "#0E7A53",
    "success_soft": "#E2F5ED",
    "warning": "#B45309",
    "warning_soft": "#FEF3C7",
    "fs_ext": "#1D6FD8",
    "fs_ntfs": "#0D9488",
    "fs_fat": "#D97706",
    "fs_exfat": "#EA580C",
    "fs_btrfs": "#0284C7",
    "fs_swap": "#7C3AED",
    "fs_raw": "#64748B",
    "fs_unalloc": "#CBD5E1",
}


def fs_stripe_color(fstype: str | None, is_unallocated: bool, is_system: bool) -> str:
    """Return solid matte AOMEI top-stripe accent color for a partition segment."""
    if is_unallocated:
        return PALETTE["fs_unalloc"]
    if is_system:
        return PALETTE["danger"]
    fs = (fstype or "").lower()
    if fs in {"ext2", "ext3", "ext4"}:
        return PALETTE["fs_ext"]
    if fs == "ntfs":
        return PALETTE["fs_ntfs"]
    if fs in {"fat32", "vfat", "fat16"}:
        return PALETTE["fs_fat"]
    if fs == "exfat":
        return PALETTE["fs_exfat"]
    if fs == "btrfs":
        return PALETTE["fs_btrfs"]
    if "swap" in fs:
        return PALETTE["fs_swap"]
    return PALETTE["fs_raw"]


def build_stylesheet() -> str:
    """Build 100% borderless solid matte Light Mode AOMEI QSS stylesheet."""
    p = PALETTE
    svg_dir = Path(__file__).resolve().parent / "svg"
    ic_down = (svg_dir / "chevron_down.svg").as_posix()
    ic_up = (svg_dir / "chevron_up.svg").as_posix()
    return f"""
QMainWindow, QDialog {{
    background-color: {p["bg_canvas"]};
    color: {p["text_primary"]};
    font-family: "Inter", "Ubuntu Sans", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QWidget {{ color: {p["text_primary"]}; border: none; outline: none; }}
QFrame#panelCard, QWidget#panelCard, QFrame#topToolbar {{
    background-color: {p["bg_panel"]};
    border-radius: 12px;
    border: none;
}}
QFrame#ribbonGroup {{ background-color: {p["bg_subtle"]}; border-radius: 10px; border: none; }}
QFrame#statusBarFrame {{ background-color: {p["bg_panel"]}; border-radius: 8px; border: none; }}
QFrame#targetCard {{ background-color: {p["bg_subtle"]}; border-radius: 10px; border: none; }}
QFrame#warnBanner {{ background-color: {p["danger_soft"]}; border-radius: 8px; border: none; }}
QFrame#infoBanner {{ background-color: {p["accent_soft"]}; border-radius: 8px; border: none; }}
QFrame#undoBanner {{ background-color: {p["warning_soft"]}; border-radius: 8px; border: none; }}
QLabel {{ background: transparent; color: {p["text_primary"]}; font-size: 13px; }}
QLabel#sectionEyebrow {{
    color: {p["text_muted"]};
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.8px;
}}
QLabel#mutedLabel {{ color: {p["text_secondary"]}; font-size: 12px; }}
QLabel#monoLabel {{
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    color: {p["text_secondary"]};
}}
QToolButton#ribbonBtn {{
    background-color: transparent;
    color: {p["text_primary"]};
    border: none;
    border-radius: 8px;
    padding: 6px 10px;
    min-width: 58px;
    min-height: 48px;
    font-size: 12px;
    font-weight: 600;
}}
QToolButton#ribbonBtn:hover {{ background-color: {p["bg_hover"]}; }}
QToolButton#ribbonBtn:pressed {{ background-color: {p["bg_selected"]}; }}
QToolButton#ribbonBtn:disabled {{ color: {p["text_disabled"]}; background-color: transparent; }}
QToolButton#ribbonApplyBtn {{
    background-color: {p["accent"]};
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 6px 16px;
    min-width: 78px;
    min-height: 48px;
    font-size: 12px;
    font-weight: 700;
}}
QToolButton#ribbonApplyBtn:hover {{ background-color: {p["accent_hover"]}; }}
QToolButton#ribbonApplyBtn:disabled {{
    background-color: {p["bg_disabled"]}; color: {p["text_disabled"]};
}}
QPushButton {{
    background-color: {p["bg_subtle"]};
    color: {p["text_primary"]};
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    min-height: 28px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton:hover {{ background-color: {p["bg_hover"]}; }}
QPushButton:pressed {{ background-color: {p["bg_selected"]}; }}
QPushButton:disabled {{ background-color: {p["bg_disabled"]}; color: {p["text_disabled"]}; }}
QPushButton#primaryBtn {{ background-color: {p["accent"]}; color: #FFFFFF; }}
QPushButton#primaryBtn:hover {{ background-color: {p["accent_hover"]}; }}
QPushButton#primaryBtn:disabled {{
    background-color: {p["bg_disabled"]}; color: {p["text_disabled"]};
}}
QPushButton#dangerBtn {{ background-color: {p["danger"]}; color: #FFFFFF; }}
QPushButton#dangerBtn:hover {{ background-color: {p["danger_hover"]}; }}
QPushButton#dangerBtn:disabled {{
    background-color: {p["bg_disabled"]}; color: {p["text_disabled"]};
}}
QPushButton#sidebarOpBtn {{
    background-color: transparent;
    color: {p["text_primary"]};
    text-align: left;
    padding: 6px 10px;
    min-height: 24px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#sidebarOpBtn:hover {{ background-color: {p["bg_hover"]}; }}
QPushButton#sidebarOpBtn:pressed {{ background-color: {p["bg_selected"]}; }}
QPushButton#sidebarOpBtn:disabled {{ background-color: transparent; color: {p["text_disabled"]}; }}
QTreeWidget {{
    background-color: {p["bg_panel"]};
    alternate-background-color: #F8FAFC;
    color: {p["text_primary"]};
    border: none;
    border-radius: 8px;
    font-size: 13px;
    show-decoration-selected: 1;
}}
QTreeWidget::item {{ padding: 6px 8px; min-height: 32px; border: none; }}
QTreeWidget::item:hover {{ background-color: {p["bg_hover"]}; }}
QTreeWidget::item:selected {{ background-color: {p["bg_selected"]}; color: {p["text_primary"]}; }}
QHeaderView::section {{
    background-color: {p["bg_header"]};
    color: {p["text_secondary"]};
    font-size: 12px;
    font-weight: 700;
    padding: 9px 10px;
    border: none;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {{
    background-color: {p["bg_subtle"]};
    color: {p["text_primary"]};
    border: none;
    border-radius: 8px;
    padding: 8px 10px;
    min-height: 24px;
    font-size: 13px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    background-color: {p["bg_selected"]};
}}
QComboBox {{ padding-right: 28px; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 26px; }}
QComboBox::drop-down {{ border: none; background: transparent; width: 28px; }}
QComboBox::down-arrow {{ image: url({ic_down}); width: 12px; height: 12px; }}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    border: none; background: transparent; width: 22px;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({ic_up}); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url({ic_down}); width: 10px; height: 10px;
}}
QComboBox QAbstractItemView {{
    background-color: {p["bg_panel"]};
    color: {p["text_primary"]};
    selection-background-color: {p["bg_selected"]};
    selection-color: {p["text_primary"]};
    border: none; padding: 4px;
}}
QMenu {{
    background-color: {p["bg_panel"]};
    color: {p["text_primary"]};
    border: none; border-radius: 10px; padding: 6px;
}}
QMenu::item {{ padding: 8px 16px; border-radius: 6px; font-size: 13px; }}
QMenu::item:selected {{ background-color: {p["bg_selected"]}; color: {p["text_primary"]}; }}
QMenu::item:disabled {{ color: {p["text_disabled"]}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical, QScrollBar:horizontal {{
    background: transparent; width: 8px; height: 8px; border: none;
}}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: #C4CFDE; border-radius: 4px; min-height: 28px;
}}
QScrollBar::handle:hover {{ background: #94A3B8; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; }}
QSplitter::handle {{ background-color: {p["bg_canvas"]}; width: 8px; height: 8px; }}
QProgressBar {{
    background-color: {p["bg_track"]};
    border: none; border-radius: 6px;
    text-align: center; color: {p["text_primary"]};
    min-height: 22px; font-weight: 600;
}}
QProgressBar::chunk {{ background-color: {p["accent"]}; border-radius: 6px; }}
QCheckBox {{ spacing: 8px; font-size: 13px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 4px;
    background-color: {p["bg_hover"]}; border: none;
}}
QCheckBox::indicator:checked {{ background-color: {p["accent"]}; }}
QSlider::groove:horizontal {{
    height: 6px; background: {p["bg_track"]}; border-radius: 3px; border: none;
}}
QSlider::sub-page:horizontal {{ background: {p["accent"]}; border-radius: 3px; }}
QSlider::handle:horizontal {{
    background: {p["accent"]}; width: 18px; height: 18px;
    margin: -6px 0; border-radius: 9px; border: none;
}}
QTabWidget::pane {{ background: {p["bg_panel"]}; border: none; border-radius: 8px; }}
QTabBar::tab {{
    background: {p["bg_subtle"]}; color: {p["text_secondary"]};
    padding: 9px 16px; border: none; border-radius: 8px; margin-right: 4px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {p["bg_selected"]}; color: {p["accent"]}; }}
QTabBar::tab:hover {{ background: {p["bg_hover"]}; }}
QFrame#unitToggle {{ background-color: {p["bg_subtle"]}; border-radius: 8px; border: none; }}
QPushButton#unitSegBtn {{
    background-color: transparent;
    color: {p["text_secondary"]};
    border: none;
    border-radius: 6px;
    padding: 4px 12px;
    min-height: 24px;
    min-width: 34px;
    font-size: 12px;
    font-weight: 700;
}}
QPushButton#unitSegBtn:hover {{ background-color: {p["bg_hover"]}; }}
QPushButton#unitSegBtn[active="true"] {{
    background-color: {p["bg_panel"]};
    color: {p["accent"]};
}}
QToolTip {{
    background-color: #0F172A;
    color: #F8FAFC;
    border: none;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
}}
"""
