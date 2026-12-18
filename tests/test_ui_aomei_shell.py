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


@pytest.mark.usefixtures("qt_app")
def test_right_sidebar_pie_chart_and_inline_inspector(monkeypatch: pytest.MonkeyPatch) -> None:
    from PyQt6.QtWidgets import QApplication

    from megaparted.core.models import DiskInfo, PartitionInfo
    from megaparted.ui.inspector_panel import InlineInspectorPanel
    from megaparted.ui.main_window import MainWindow
    from megaparted.ui.pie_chart import UsagePieWidget

    mib = 1024 * 1024
    p1 = PartitionInfo(
        name="sdb1", disk="sdb", is_unallocated=False,
        start_b=1 * mib, end_b=501 * mib - 1, size=500 * mib, size_human="500,0 MB",
        fstype="ext4", label="DATA", mountpoints=[], flags=[], fs_used=200 * mib,
    )
    disk = DiskInfo(
        name="sdb", path="/dev/sdb", size=1000 * mib, size_human="1,0 GB",
        model="Samsung SSD 870", pttype="gpt", tran="sata", serial="S5Y12345",
        is_system=False, layout=[p1],
    )

    pie = UsagePieWidget()
    pie.set_usage(0.4, False)
    assert pie.used_ratio == pytest.approx(0.4)
    pie.set_usage(None, True)
    assert pie.is_unallocated is True

    win = MainWindow(auto_scan=False)
    win.load_disks([disk])
    # Sidebar MUST sit to the RIGHT of the main workspace (index 1 in horizontal splitter)
    assert win.main_splitter.widget(1) is win.sidebar
    assert win.sidebar.stack.currentWidget() is win.sidebar.ops_page

    # Selecting partition and clicking Properties opens Inline Inspector in right sidebar
    win._on_selection_changed("sdb", p1)
    assert win.sidebar.pie_chart.isHidden() is False
    win.sidebar.btn_properties.click()
    assert win.sidebar.stack.currentWidget() is win.sidebar.inspector_page
    assert isinstance(win.sidebar.inspector_page, InlineInspectorPanel)
    assert "/dev/sdb1" in win.sidebar.inspector_page.get_specs_text()

    # Copy specs copies text to clipboard
    win.sidebar.inspector_page.btn_copy.click()
    cb = QApplication.clipboard()
    assert cb is not None and "/dev/sdb1" in cb.text()

    # Back button returns to contextual operations page
    win.sidebar.inspector_page.btn_back.click()
    assert win.sidebar.stack.currentWidget() is win.sidebar.ops_page

    # Disk mode shows Properties & Health and S.M.A.R.T. card with Details signal
    win._on_selection_changed("sdb", None)
    assert "Health" in win.sidebar.btn_properties.text()
    win.sidebar.btn_properties.click()
    assert win.sidebar.inspector_page.smart_card.isHidden() is False
    routed: list[str] = []
    monkeypatch.setattr(win, "handle_action", routed.append)
    win.sidebar.inspector_page.btn_smart_details.click()
    assert routed == ["smart_health"]
    win.close()
