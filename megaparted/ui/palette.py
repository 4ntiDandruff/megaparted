"""Pixel-sampled AOMEI v10.10-v11.0 Opsi A Solid Matte palette tokens."""

from __future__ import annotations

PALETTE: dict[str, str] = {
    # Core surfaces (flat matte luminance separation, zero borders)
    "bg_canvas": "#E8EEF5",
    "bg_panel": "#FFFFFF",
    "bg_subtle": "#F2F5FA",
    "bg_track": "#E6ECF2",
    "bg_header": "#EDF2F8",
    "bg_hover": "#F4F8FE",
    "bg_selected": "#D4E0EF",
    "bg_disabled": "#EFF3F8",
    "bg_disk_row": "#EEF3F9",
    "disk_cell_bg": "#E9ECF2",
    # AOMEI v10.10-v11.0 Royal Blue 2-layer chrome
    "header_blue": "#2D54FF",
    "ribbon_blue": "#2D66FF",
    "ribbon_hover": "#467AFF",
    "ribbon_sep": "#4E7DFF",
    "apply_idle": "#5B88FF",
    "apply_active": "#1530A5",
    "apply_active_hover": "#10268A",
    "badge_orange": "#FF8E47",
    "tab_active_text": "#2D63FF",
    "dialog_header_blue": "#2665FF",
    # Disk Map live temperature & 3-state partition usage bar
    "temp_pill_normal": "#B8BCC9",
    "temp_pill_warn": "#F59E0B",
    "temp_pill_hot": "#F63F42",
    "bar_normal": "#93A5C1",
    "bar_selected": "#2568FF",
    "bar_critical": "#F63F42",
    "selection_navy": "#24253A",
    # Analyzer warm amber
    "analyzer_bar": "#FFCC80",
    "analyzer_bar_bg": "#FFF3E0",
    # Typography & semantic states
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
    "text_disabled": "#94A3B8",
    "accent": "#2568FF",
    "accent_hover": "#1B52D8",
    "accent_soft": "#E2ECFF",
    "danger": "#E02424",
    "danger_hover": "#B91C1C",
    "danger_soft": "#FDE8E8",
    "success": "#0E7A53",
    "success_soft": "#E2F5ED",
    "warning": "#B45309",
    "warning_soft": "#FEF3C7",
    # Filesystem semantic accents
    "fs_ext": "#2568FF",
    "fs_ntfs": "#0D9488",
    "fs_fat": "#D97706",
    "fs_exfat": "#EA580C",
    "fs_btrfs": "#0284C7",
    "fs_swap": "#7C3AED",
    "fs_raw": "#64748B",
    "fs_unalloc": "#CBD5E1",
}


def fs_stripe_color(fstype: str | None, is_unallocated: bool, is_system: bool) -> str:
    """Return solid matte accent color for filesystem badges or legacy callers."""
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
