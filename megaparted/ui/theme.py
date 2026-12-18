"""100% borderless OLED solid matte design tokens and Fusion QSS builders."""

from __future__ import annotations

COLORS: dict[str, str] = {
    "ground": "#000000",
    "track": "#000000",
    "card": "#15171E",
    "surface": "#21242E",
    "active": "#2E3240",
    "ink": "#F5F5F7",
    "muted": "#A1A1A6",
    "muted_lo": "#98989F",
    "accent": "#0369A1",
    "accent_hover": "#075985",
    "accent_hi": "#38BDF8",
    "success": "#4ADE80",
    "danger_bg": "#3A1C1B",
    "danger_hover": "#4D2422",
    "danger_ink": "#F7ABA0",
    "disabled_bg": "#12141A",
    "disabled_ink": "#6B6E7A",
}

FS_COLORS: dict[str, str] = {
    "ext4": "#2563EB",
    "ext3": "#2563EB",
    "ext2": "#2563EB",
    "fat32": "#0D9488",
    "vfat": "#0D9488",
    "exfat": "#7C3AED",
    "ntfs": "#D97706",
    "swap": "#475569",
    "linux-swap": "#475569",
    "raw": "#374151",
    "unallocated": "#15171E",
}


def concentric_radius(outer_radius: int, padding: int) -> int:
    """Compute borderless concentric inner radius with 0.5x floor."""
    return max(outer_radius // 2, outer_radius - padding)


def get_fs_color(fs_type: str | None, is_unallocated: bool = False) -> str:
    """Return solid opaque flat matte color for a filesystem or unallocated space."""
    if is_unallocated:
        return FS_COLORS["unallocated"]
    return FS_COLORS.get((fs_type or "").lower(), FS_COLORS["raw"])


def build_app_qss() -> str:
    """Build 100% borderless solid matte QSS for the main window under Qt Fusion."""
    c = COLORS
    r_card = 20
    r_btn = concentric_radius(r_card, 10)
    return f"""
        QMainWindow, QWidget {{
            background-color: {c["ground"]}; color: {c["ink"]};
            font-family: "Ubuntu Sans", "IBM Plex Sans", sans-serif;
            font-size: 13px; border: none; outline: none;
        }}
        QSplitter::handle {{ background-color: {c["ground"]}; width: 8px; }}
        QListWidget#driveList {{
            background-color: {c["ground"]}; border: none; outline: none; padding: 2px 0;
        }}
        QListWidget#driveList::item {{ background: transparent; border: none; outline: none; }}
        QFrame.matteCard {{
            background-color: {c["card"]}; border: none; border-radius: {r_card}px;
        }}
        QFrame.matteCard QLabel {{ background-color: transparent; }}
        QFrame#privilegeBanner {{
            background-color: {c["danger_bg"]}; border: none; border-radius: 14px;
        }}
        QFrame#privilegeBanner QLabel {{
            background-color: transparent; color: {c["danger_ink"]};
            font-size: 13px; font-weight: 600;
        }}
        QPushButton.actionBtn {{
            background-color: {c["surface"]}; color: {c["ink"]}; border: none; outline: none;
            border-radius: {r_btn}px; padding: 0 16px; min-height: 44px;
            font-size: 13px; font-weight: 600;
        }}
        QPushButton.actionBtn:hover, QPushButton.actionBtn:focus {{
            background-color: {c["active"]};
        }}
        QPushButton.actionBtn:disabled {{
            background-color: {c["disabled_bg"]}; color: {c["disabled_ink"]};
        }}
        QPushButton#primaryBtn {{
            background-color: {c["accent"]}; color: {c["ink"]}; border: none; outline: none;
            border-radius: {r_btn}px; padding: 0 18px; min-height: 44px;
            font-size: 13px; font-weight: 700;
        }}
        QPushButton#primaryBtn:hover, QPushButton#primaryBtn:focus {{
            background-color: {c["accent_hover"]};
        }}
        QPushButton#primaryBtn:disabled {{
            background-color: {c["disabled_bg"]}; color: {c["disabled_ink"]};
        }}
        QPushButton#dangerBtn {{
            background-color: {c["danger_bg"]}; color: {c["danger_ink"]}; border: none;
            outline: none; border-radius: {r_btn}px; padding: 0 16px; min-height: 44px;
            font-size: 13px; font-weight: 600;
        }}
        QPushButton#dangerBtn:hover, QPushButton#dangerBtn:focus {{
            background-color: {c["danger_hover"]}; color: {c["ink"]};
        }}
        QPushButton#dangerBtn:disabled {{
            background-color: {c["disabled_bg"]}; color: {c["disabled_ink"]};
        }}
        QPushButton#iconBtn {{
            background-color: {c["card"]}; color: {c["ink"]}; border: none; outline: none;
            border-radius: 12px; min-width: 44px; min-height: 44px;
        }}
        QPushButton#iconBtn:hover, QPushButton#iconBtn:focus {{
            background-color: {c["surface"]};
        }}
        QToolTip {{
            background-color: {c["active"]}; color: {c["ink"]}; border: none;
            border-radius: 8px; padding: 6px 10px; font-size: 12px;
        }}
        QScrollBar:vertical {{ background-color: {c["ground"]}; width: 8px; border: none; }}
        QScrollBar::handle:vertical {{
            background-color: {c["surface"]}; border-radius: 4px; min-height: 28px;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
    """


def build_dialog_qss() -> str:
    """Build 100% borderless solid matte QSS for modal dialogs and controls."""
    c = COLORS
    r_dlg = 18
    r_ctrl = concentric_radius(r_dlg, 9)
    return f"""
        QDialog {{
            background-color: {c["card"]}; color: {c["ink"]};
            font-family: "Ubuntu Sans", "IBM Plex Sans", sans-serif;
            border: none; border-radius: {r_dlg}px;
        }}
        QDialog QLabel {{ background-color: transparent; color: {c["muted"]}; font-size: 13px; }}
        QLineEdit, QComboBox, QSpinBox {{
            background-color: {c["surface"]}; color: {c["ink"]}; border: none; outline: none;
            border-radius: {r_ctrl}px; padding: 0 12px; min-height: 44px; font-size: 13px;
        }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ background-color: {c["active"]}; }}
        QComboBox {{ padding-right: 34px; }}
        QComboBox::drop-down {{ border: none; width: 30px; background: transparent; }}
        QComboBox::down-arrow {{ image: none; width: 0px; height: 0px; }}
        QComboBox QAbstractItemView {{
            background-color: {c["surface"]}; color: {c["ink"]}; border: none; outline: none;
            selection-background-color: {c["active"]}; selection-color: {c["ink"]}; padding: 4px;
        }}
        QSpinBox {{ padding-right: 30px; }}
        QSpinBox::up-button, QSpinBox::down-button {{
            background-color: {c["active"]}; border: none; width: 24px;
        }}
        QSpinBox::up-button {{ border-top-right-radius: {r_ctrl}px; }}
        QSpinBox::down-button {{ border-bottom-right-radius: {r_ctrl}px; }}
        QSpinBox::up-arrow, QSpinBox::down-arrow {{ image: none; width: 0px; height: 0px; }}
        QSlider::groove:horizontal {{
            height: 6px; background-color: {c["ground"]}; border: none; border-radius: 3px;
        }}
        QSlider::sub-page:horizontal {{ background-color: {c["accent_hi"]}; border-radius: 3px; }}
        QSlider::handle:horizontal {{
            background-color: {c["ink"]}; border: none; width: 18px; height: 18px;
            margin: -6px 0; border-radius: 9px;
        }}
        QCheckBox {{
            background-color: transparent; color: {c["ink"]};
            spacing: 10px; font-size: 13px; min-height: 32px;
        }}
        QCheckBox::indicator {{
            width: 20px; height: 20px; border-radius: 6px;
            background-color: {c["surface"]}; border: none;
        }}
        QCheckBox::indicator:checked {{ background-color: {c["accent_hi"]}; }}
        QPushButton {{
            background-color: {c["surface"]}; color: {c["ink"]}; border: none; outline: none;
            border-radius: {r_ctrl}px; padding: 0 18px; min-height: 44px;
            font-size: 13px; font-weight: 600;
        }}
        QPushButton:hover, QPushButton:focus {{ background-color: {c["active"]}; }}
        QPushButton#primaryBtn {{
            background-color: {c["accent"]}; color: {c["ink"]}; font-weight: 700;
        }}
        QPushButton#primaryBtn:hover, QPushButton#primaryBtn:focus {{
            background-color: {c["accent_hover"]};
        }}
        QPushButton#primaryBtn:disabled {{
            background-color: {c["disabled_bg"]}; color: {c["disabled_ink"]};
        }}
        QPushButton#dangerBtn {{
            background-color: {c["danger_bg"]}; color: {c["danger_ink"]}; font-weight: 700;
        }}
        QPushButton#dangerBtn:hover, QPushButton#dangerBtn:focus {{
            background-color: {c["danger_hover"]}; color: {c["ink"]};
        }}
        QProgressBar {{
            background-color: {c["ground"]}; color: {c["ink"]}; border: none; border-radius: 8px;
            text-align: center; min-height: 22px; font-size: 12px; font-weight: 600;
        }}
        QProgressBar::chunk {{ background-color: {c["accent"]}; border-radius: 6px; }}
        QTextEdit {{
            background-color: {c["ground"]}; color: {c["muted"]}; border: none;
            border-radius: {r_ctrl}px; font-family: monospace; font-size: 12px; padding: 10px;
        }}
    """
