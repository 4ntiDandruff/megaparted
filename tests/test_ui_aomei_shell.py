"""TDD tests for AOMEI v10.10-v11.0 Royal Blue shell, 9 category popovers & dialog banner."""

from __future__ import annotations

import re

import pytest
from PyQt6.QtWidgets import QFrame

EXPECTED_TABS = [
    ("clone", "Clone"),
    ("convert", "Convert"),
    ("free_up", "Free up"),
    ("recover", "Recover"),
    ("wipe", "Wipe"),
    ("test", "Test"),
    ("tools", "Tools"),
    ("virtual_disk", "Virtual Disk"),
    ("backup", "Backup"),
]


@pytest.mark.usefixtures("qt_app")
def test_aomei_palette_tokens_and_r3_borderless_qss() -> None:
    from megaparted.ui.palette import PALETTE
    from megaparted.ui.theme import PALETTE as THEME_PALETTE
    from megaparted.ui.theme import build_stylesheet

    assert THEME_PALETTE is PALETTE
    assert PALETTE["header_blue"] == "#2D54FF"
    assert PALETTE["ribbon_blue"] == "#2D66FF"
    assert PALETTE["apply_idle"] == "#5B88FF"
    assert PALETTE["apply_active"] == "#1530A5"
    assert PALETTE["badge_orange"] == "#FF8E47"
    assert PALETTE["bg_selected"] == "#D4E0EF"
    assert PALETTE["disk_cell_bg"] == "#E9ECF2"
    assert PALETTE["temp_pill_normal"] == "#B8BCC9"
    assert PALETTE["bar_normal"] == "#93A5C1"
    assert PALETTE["bar_selected"] == "#2568FF"
    assert PALETTE["bar_critical"] == "#F63F42"
    assert PALETTE["dialog_header_blue"] == "#2665FF"
    assert PALETTE["analyzer_bar"] == "#FFCC80"

    qss = build_stylesheet()
    assert "box-shadow" not in qss.lower()
    assert "backdrop-filter" not in qss.lower()
    border_re = re.compile(
        r"\b(border(?:-(?:top|right|bottom|left))?|outline)\s*:\s*([^;}\n]+)", re.I
    )
    for m in border_re.finditer(qss):
        assert m.group(2).strip().lower() in {"none", "0", "0px"}, f"Forbidden {m.group(0)}"


@pytest.mark.usefixtures("qt_app")
def test_top_toolbar_9_categories_apply_badge_and_popovers() -> None:
    from megaparted.ui.ribbon_menus import CATEGORY_ITEMS
    from megaparted.ui.top_toolbar import TopToolbar

    tb = TopToolbar()
    keys = list(tb.category_buttons.keys())
    assert keys == [k for k, _ in EXPECTED_TABS]
    for key, label in EXPECTED_TABS:
        btn = tb.category_buttons[key]
        assert btn.text() == label
        assert len(CATEGORY_ITEMS[key]) >= 2

    # Idle Apply hides orange badge, active Apply shows count & active state
    tb.update_state(pending_count=0, can_undo=False, can_redo=False, busy=False)
    assert tb.badge_apply.isHidden() is True
    assert tb.btn_apply.property("active") is False

    tb.update_state(pending_count=3, can_undo=True, can_redo=False, busy=False)
    assert tb.badge_apply.isHidden() is False
    assert tb.badge_apply.text() == "3"
    assert tb.btn_apply.property("active") is True
    assert "Apply (3)" in tb.btn_apply.text()

    # Category popover emits action key and toggles active white tab state
    fired: list[str] = []
    tb.categoryActionTriggered.connect(fired.append)
    tb.open_category_popover("wipe")
    assert tb.category_buttons["wipe"].property("active") is True
    pop = tb.active_popover
    assert pop is not None
    pop.trigger_action("wipe_disk")
    assert fired == ["wipe_disk"]
    assert tb.category_buttons["wipe"].property("active") is False

    # Hamburger menu exposes Settings, Copy Logs, About, Refresh
    menu_texts = [a.text() for a in tb.hamburger_menu.actions() if not a.isSeparator()]
    assert any("Settings" in t for t in menu_texts)
    assert any("Copy Logs" in t for t in menu_texts)
    assert any("About" in t for t in menu_texts)
    tb.close()


@pytest.mark.usefixtures("qt_app")
def test_aomei_royal_blue_dialog_header() -> None:
    from megaparted.ui.dialogs_base import build_aomei_dialog_header

    banner = build_aomei_dialog_header(
        "Resize/Move Partition",
        "Drag the handle or enter the exact partition size.",
        "resize",
    )
    assert isinstance(banner, QFrame)
    assert banner.objectName() == "aomeiDialogBanner"
    assert banner.minimumHeight() >= 70
