"""AOMEI v10.10-v11.0 Opsi A Solid Matte 100% borderless QSS stylesheet."""

from __future__ import annotations

from pathlib import Path

from megaparted.ui.palette import PALETTE, fs_stripe_color

__all__ = ["PALETTE", "build_stylesheet", "fs_stripe_color"]


def build_stylesheet() -> str:
    """Build 100% borderless solid matte AOMEI Royal Blue + White QSS stylesheet."""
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
QFrame#panelCard, QWidget#panelCard {{
    background-color: {p["bg_panel"]}; border-radius: 10px; border: none;
}}
QFrame#topToolbar {{ background-color: {p["ribbon_blue"]}; border-radius: 0px; border: none; }}
QFrame#aomeiTitleStrip {{ background-color: {p["header_blue"]}; border: none; }}
QFrame#aomeiRibbonStrip {{ background-color: {p["ribbon_blue"]}; border: none; }}
QFrame#ribbonSep {{ background-color: {p["ribbon_sep"]}; border: none; }}
QFrame#aomeiPopover {{ background-color: {p["bg_panel"]}; border-radius: 10px; border: none; }}
QFrame#popoverRow {{ background-color: transparent; border-radius: 8px; border: none; }}
QFrame#popoverRow:hover {{ background-color: {p["bg_hover"]}; }}
QFrame#aomeiDialogBanner {{
    background-color: {p["dialog_header_blue"]}; border-radius: 10px; border: none;
}}
QFrame#statusBarFrame {{ background-color: {p["bg_panel"]}; border-radius: 6px; border: none; }}
QFrame#targetCard {{ background-color: {p["bg_subtle"]}; border-radius: 10px; border: none; }}
QFrame#warnBanner {{ background-color: {p["danger_soft"]}; border-radius: 8px; border: none; }}
QFrame#infoBanner {{ background-color: {p["accent_soft"]}; border-radius: 8px; border: none; }}
QFrame#undoBanner {{ background-color: {p["warning_soft"]}; border-radius: 8px; border: none; }}
QLabel {{ background: transparent; color: {p["text_primary"]}; font-size: 13px; }}
QLabel#sectionEyebrow {{
    color: {p["text_muted"]}; font-size: 12px; font-weight: 700; letter-spacing: 0.7px;
}}
QLabel#mutedLabel {{ color: {p["text_secondary"]}; font-size: 12px; }}
QLabel#monoLabel {{
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px; color: {p["text_secondary"]};
}}
QLabel#applyBadge {{
    background-color: {p["badge_orange"]}; color: #FFFFFF;
    border-radius: 9px; font-size: 11px; font-weight: 800; padding: 0px 5px;
}}
QToolButton#ribbonApplyBtn {{
    background-color: {p["apply_idle"]}; color: #FFFFFF; border: none; border-radius: 8px;
    padding: 4px 14px; min-width: 78px; min-height: 46px; font-size: 12px; font-weight: 700;
}}
QToolButton#ribbonApplyBtn[active="true"] {{
    background-color: {p["apply_active"]}; color: #FFFFFF;
}}
QToolButton#ribbonApplyBtn[active="true"]:hover {{ background-color: {p["apply_active_hover"]}; }}
QToolButton#ribbonApplyBtn:disabled {{ background-color: {p["apply_idle"]}; color: #D7E4FF; }}
QToolButton#ribbonMiniBtn {{
    background-color: transparent; color: #FFFFFF; border: none; border-radius: 6px;
    padding: 4px; min-width: 32px; min-height: 32px;
}}
QToolButton#ribbonMiniBtn:hover {{ background-color: {p["ribbon_hover"]}; }}
QToolButton#ribbonMiniBtn:disabled {{ color: #8BAEFF; background-color: transparent; }}
QToolButton#ribbonCatBtn {{
    background-color: transparent; color: #FFFFFF; border: none; border-radius: 8px;
    padding: 4px 10px; min-width: 64px; min-height: 48px; font-size: 12px; font-weight: 600;
}}
QToolButton#ribbonCatBtn:hover {{ background-color: {p["ribbon_hover"]}; }}
QToolButton#ribbonCatBtn[active="true"] {{
    background-color: {p["bg_panel"]}; color: {p["tab_active_text"]};
}}
QToolButton#ribbonCatBtn:disabled {{ color: #9DB7FF; background-color: transparent; }}
QToolButton#titleUtilBtn {{
    background-color: transparent; color: #FFFFFF; border: none; border-radius: 6px;
    padding: 3px 6px; min-width: 28px; min-height: 28px;
}}
QToolButton#titleUtilBtn:hover {{ background-color: {p["ribbon_hover"]}; }}
QPushButton {{
    background-color: {p["bg_subtle"]}; color: {p["text_primary"]}; border: none;
    border-radius: 8px; padding: 8px 14px; min-height: 28px; font-size: 13px; font-weight: 600;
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
    background-color: transparent; color: {p["text_primary"]}; text-align: left;
    padding: 6px 10px; min-height: 26px; border-radius: 6px; font-size: 13px; font-weight: 500;
}}
QPushButton#sidebarOpBtn:hover {{ background-color: {p["bg_hover"]}; }}
QPushButton#sidebarOpBtn:pressed {{ background-color: {p["bg_selected"]}; }}
QPushButton#sidebarOpBtn:disabled {{ background-color: transparent; color: {p["text_disabled"]}; }}
QPushButton#sidebarPropBtn {{
    background-color: {p["bg_subtle"]}; color: {p["text_primary"]}; border: none;
    border-radius: 6px; padding: 6px 12px; min-height: 30px; font-size: 12px; font-weight: 600;
}}
QPushButton#sidebarPropBtn:hover {{ background-color: {p["bg_selected"]}; color: {p["accent"]}; }}
QTreeWidget {{
    background-color: {p["bg_panel"]}; alternate-background-color: #F8FAFC;
    color: {p["text_primary"]}; border: none; border-radius: 8px;
    font-size: 13px; show-decoration-selected: 1;
}}
QTreeWidget::item {{ padding: 5px 8px; min-height: 30px; border: none; }}
QTreeWidget::item:hover {{ background-color: {p["bg_hover"]}; }}
QTreeWidget::item:selected {{ background-color: {p["bg_selected"]}; color: {p["text_primary"]}; }}
QHeaderView::section {{
    background-color: {p["bg_header"]}; color: {p["text_secondary"]};
    font-size: 12px; font-weight: 700; padding: 8px 10px; border: none;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {{
    background-color: {p["bg_subtle"]}; color: {p["text_primary"]}; border: none;
    border-radius: 8px; padding: 8px 10px; min-height: 24px; font-size: 13px;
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
    background-color: {p["bg_panel"]}; color: {p["text_primary"]};
    selection-background-color: {p["bg_selected"]}; selection-color: {p["text_primary"]};
    border: none; padding: 4px;
}}
QMenu {{
    background-color: {p["bg_panel"]}; color: {p["text_primary"]};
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
QSplitter::handle {{ background-color: {p["bg_canvas"]}; width: 6px; height: 6px; }}
QProgressBar {{
    background-color: {p["bg_track"]}; border: none; border-radius: 6px;
    text-align: center; color: {p["text_primary"]}; min-height: 22px; font-weight: 600;
}}
QProgressBar::chunk {{ background-color: {p["accent"]}; border-radius: 6px; }}
QCheckBox, QRadioButton {{ spacing: 8px; font-size: 13px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 4px;
    background-color: {p["bg_selected"]}; border: none;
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
    padding: 8px 16px; border: none; border-radius: 8px; margin-right: 4px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {p["bg_selected"]}; color: {p["accent"]}; }}
QTabBar::tab:hover {{ background: {p["bg_hover"]}; }}
QFrame#unitToggle {{ background-color: {p["bg_subtle"]}; border-radius: 8px; border: none; }}
QPushButton#unitSegBtn {{
    background-color: transparent; color: {p["text_secondary"]}; border: none;
    border-radius: 6px; padding: 4px 12px; min-height: 24px; min-width: 34px;
    font-size: 12px; font-weight: 700;
}}
QPushButton#unitSegBtn:hover {{ background-color: {p["bg_hover"]}; }}
QPushButton#unitSegBtn[active="true"] {{ background-color: {p["bg_panel"]}; color: {p["accent"]}; }}
QToolTip {{
    background-color: #0F172A; color: #F8FAFC;
    border: none; border-radius: 6px; padding: 6px 10px; font-size: 12px;
}}
"""
