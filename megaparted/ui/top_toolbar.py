"""AOMEI v10.10-v11.0 2-layer Royal Blue Header, 9 Category Popovers & Status Banners."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from megaparted import __version__
from megaparted.core.tool_caps import ToolCapabilities, missing_tool_hint
from megaparted.ui.icons import icon_size, make_icon, render_app_logo
from megaparted.ui.palette import PALETTE
from megaparted.ui.ribbon_menus import CATEGORY_TABS, CategoryPopover, RibbonMenuButton


class TopToolbar(QFrame):
    """2-layer Royal Blue AOMEI Header (#2D54FF) + Action Ribbon (#2D66FF) with 9 popovers."""

    applyClicked = pyqtSignal()
    undoClicked = pyqtSignal()
    redoClicked = pyqtSignal()
    discardClicked = pyqtSignal()
    refreshClicked = pyqtSignal()
    settingsClicked = pyqtSignal()
    copyLogsClicked = pyqtSignal()
    aboutClicked = pyqtSignal()
    categoryActionTriggered = pyqtSignal(str)
    cloneClicked = pyqtSignal()
    recoverClicked = pyqtSignal()
    healthClicked = pyqtSignal()
    surfaceClicked = pyqtSignal()
    checkClicked = pyqtSignal()
    winToolsClicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("topToolbar")
        self.active_popover: CategoryPopover | None = None
        self._active_cat: str | None = None
        self._has_part = False
        self.category_buttons: dict[str, RibbonMenuButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_title_strip())
        root.addWidget(self._build_ribbon_strip())

        self.btn_clone = self.category_buttons["clone"]
        self.btn_recover = self.category_buttons["recover"]
        self.btn_wintools = self.category_buttons["tools"]
        self.btn_health = self.btn_surface = self.btn_check = self.category_buttons["test"]
        self.update_state(pending_count=0, can_undo=False, can_redo=False, busy=False)

    def _build_title_strip(self) -> QFrame:
        strip = QFrame()
        strip.setObjectName("aomeiTitleStrip")
        strip.setFixedHeight(36)
        hl = QHBoxLayout(strip)
        hl.setContentsMargins(12, 3, 12, 3)
        hl.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(render_app_logo(22))
        title = QLabel(f"MegaParted Partition Assistant  v{__version__}")
        title.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 700;")
        hl.addWidget(logo)
        hl.addWidget(title)
        hl.addStretch(1)

        self.btn_refresh = self._icon_btn("titleUtilBtn", "refresh", 16, "Reload disks (F5)")
        self.btn_refresh.clicked.connect(self.refreshClicked.emit)
        hl.addWidget(self.btn_refresh)

        self.btn_menu = self._icon_btn("titleUtilBtn", "menu", 16, "Menu (Settings, Logs, About)")
        self.hamburger_menu = QMenu(self)
        for text, sig in (
            ("Reload Disks (F5)", self.refreshClicked),
            ("Settings...", self.settingsClicked),
            ("Copy Logs", self.copyLogsClicked),
        ):
            self.hamburger_menu.addAction(text).triggered.connect(sig.emit)  # type: ignore[union-attr]
        self.hamburger_menu.addSeparator()
        self.hamburger_menu.addAction("About MegaParted").triggered.connect(  # type: ignore[union-attr]
            self.aboutClicked.emit
        )
        self.btn_menu.clicked.connect(
            lambda: self.hamburger_menu.exec(
                self.btn_menu.mapToGlobal(QPoint(0, self.btn_menu.height() + 2))
            )
        )
        hl.addWidget(self.btn_menu)
        return strip

    def _build_ribbon_strip(self) -> QFrame:
        strip = QFrame()
        strip.setObjectName("aomeiRibbonStrip")
        strip.setFixedHeight(58)
        hl = QHBoxLayout(strip)
        hl.setContentsMargins(12, 4, 12, 5)
        hl.setSpacing(4)

        apply_host = QWidget()
        apply_host.setFixedSize(98, 48)
        self.btn_apply = QToolButton(apply_host)
        self.btn_apply.setObjectName("ribbonApplyBtn")
        self.btn_apply.setText("Apply")
        self.btn_apply.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.btn_apply.setIcon(make_icon("apply", "#FFFFFF", 18))
        self.btn_apply.setIconSize(icon_size(18))
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.setGeometry(0, 1, 90, 46)
        self.btn_apply.setToolTip("Commit all staged Pending Operations (Ctrl+Return)")
        self.btn_apply.clicked.connect(self.applyClicked.emit)

        self.badge_apply = QLabel("0", apply_host)
        self.badge_apply.setObjectName("applyBadge")
        self.badge_apply.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge_apply.setFixedHeight(18)
        self.badge_apply.setMinimumWidth(18)
        self.badge_apply.move(74, 0)
        self.badge_apply.hide()
        hl.addWidget(apply_host)

        self.btn_undo = self._icon_btn("ribbonMiniBtn", "undo", 18, "Undo last op (Ctrl+Z)")
        self.btn_redo = self._icon_btn("ribbonMiniBtn", "redo", 18, "Redo op (Ctrl+Y)")
        self.btn_discard = self._icon_btn("ribbonMiniBtn", "discard", 18, "Discard pending ops")
        for b, s in ((self.btn_undo, self.undoClicked), (self.btn_redo, self.redoClicked),
                     (self.btn_discard, self.discardClicked)):
            b.clicked.connect(s.emit)
            hl.addWidget(b)

        sep = QFrame()
        sep.setObjectName("ribbonSep")
        sep.setFixedSize(1, 34)
        hl.addSpacing(4)
        hl.addWidget(sep)
        hl.addSpacing(4)

        for key, label, ic in CATEGORY_TABS:
            btn = RibbonMenuButton(key, label, ic)
            btn.clicked.connect(lambda _c=False, k=key: self.open_category_popover(k))
            self.category_buttons[key] = btn
            hl.addWidget(btn)
        hl.addStretch(1)
        return strip

    def _icon_btn(self, obj_name: str, icon_name: str, px: int, tip: str) -> QToolButton:
        btn = QToolButton()
        btn.setObjectName(obj_name)
        btn.setIcon(make_icon(icon_name, "#FFFFFF", px))
        btn.setIconSize(icon_size(px))
        btn.setToolTip(tip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def close_popovers(self) -> None:
        """Close any open category dropdown popover cleanly."""
        if self.active_popover is not None:
            self.active_popover.hide()
            self.active_popover = None
        if self._active_cat and self._active_cat in self.category_buttons:
            self.category_buttons[self._active_cat].set_active(False)
        self._active_cat = None

    def open_category_popover(self, category_key: str) -> None:
        """Open the flat matte dropdown popover anchored under the given category tab."""
        prev = self._active_cat
        self.close_popovers()
        if prev == category_key:
            return
        btn = self.category_buttons.get(category_key)
        if btn is None or not btn.isEnabled():
            return
        btn.set_active(True)
        self._active_cat = category_key
        pop = CategoryPopover(category_key, self)
        pop.actionSelected.connect(self.categoryActionTriggered.emit)
        pop.closed.connect(lambda k=category_key: self._on_popover_closed(k))
        self.active_popover = pop
        pop.move(btn.mapToGlobal(QPoint(0, btn.height() + 2)))
        pop.show()

    def _on_popover_closed(self, category_key: str) -> None:
        if category_key in self.category_buttons:
            self.category_buttons[category_key].set_active(False)
        if self._active_cat == category_key:
            self._active_cat = None
            self.active_popover = None

    def update_state(
        self, pending_count: int, can_undo: bool, can_redo: bool, busy: bool,
        has_disk: bool = False, has_part: bool = False, caps: ToolCapabilities | None = None,
    ) -> None:
        """Synchronize Apply badge, history buttons, and 9 category tab states."""
        self._has_part = has_part
        has_ops = not busy and pending_count > 0
        self.btn_apply.setText(f"Apply ({pending_count})" if pending_count else "Apply")
        self.btn_apply.setEnabled(has_ops)
        self.btn_apply.setProperty("active", has_ops)
        if st := self.btn_apply.style():
            st.unpolish(self.btn_apply)
            st.polish(self.btn_apply)
        self.badge_apply.setText(str(pending_count))
        self.badge_apply.adjustSize()
        self.badge_apply.setVisible(pending_count > 0)

        self.btn_undo.setEnabled(not busy and can_undo)
        self.btn_redo.setEnabled(not busy and can_redo)
        self.btn_discard.setEnabled(has_ops)
        self.btn_refresh.setEnabled(not busy)

        can_clone = caps.has_clone if caps else True
        can_rec = caps.testdisk if caps else True
        can_win = caps.has_windows_tools if caps else True
        cb = self.category_buttons
        cb["clone"].setEnabled(not busy and has_disk and can_clone)
        cb["clone"].setToolTip(
            "Migrate OS, Clone Disk & Partition" if can_clone else missing_tool_hint("ddrescue")
        )
        cb["convert"].setEnabled(not busy and has_disk)
        cb["free_up"].setEnabled(not busy)
        cb["recover"].setEnabled(not busy and has_disk and can_rec)
        cb["recover"].setToolTip(
            "Partition, Data & Boot Recovery" if can_rec else missing_tool_hint("testdisk")
        )
        cb["wipe"].setEnabled(not busy)
        cb["test"].setEnabled(not busy and has_disk)
        cb["tools"].setEnabled(not busy and can_win)
        cb["tools"].setToolTip(
            "Bootable Media, Extend, BitLocker, UEFI, Readiness, Users"
            if can_win else missing_tool_hint("efibootmgr")
        )
        cb["virtual_disk"].setEnabled(not busy)
        cb["backup"].setEnabled(not busy and has_disk)
        if busy:
            self.close_popovers()


class StatusBannerArea(QWidget):
    """Inline privilege warning banner (with pkexec fallback) and dismissible notice bar."""

    pkexecRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 0)
        lay.setSpacing(6)
        self.priv_banner, self.lbl_priv, self.btn_pkexec = self._mk_banner(
            "warnBanner", PALETTE["danger"], "Relaunch as Root (pkexec)", "dangerBtn", 36
        )
        self.btn_pkexec.clicked.connect(self.pkexecRequested.emit)
        self.notice_banner, self.lbl_notice, btn_dis = self._mk_banner(
            "infoBanner", PALETTE["accent"], "Dismiss", "", 32
        )
        btn_dis.clicked.connect(self.notice_banner.hide)
        lay.addWidget(self.priv_banner)
        lay.addWidget(self.notice_banner)

    def _mk_banner(
        self, obj: str, col: str, btn_txt: str, btn_obj: str, btn_h: int
    ) -> tuple[QFrame, QLabel, QPushButton]:
        fr = QFrame()
        fr.setObjectName(obj)
        hl = QHBoxLayout(fr)
        hl.setContentsMargins(12, 6, 12, 6)
        lbl = QLabel("")
        lbl.setStyleSheet(f"color: {col}; font-weight: 600;")
        lbl.setWordWrap(True)
        btn = QPushButton(btn_txt)
        if btn_obj:
            btn.setObjectName(btn_obj)
        btn.setMinimumHeight(btn_h)
        hl.addWidget(lbl, 1)
        hl.addWidget(btn)
        fr.hide()
        return fr, lbl, btn

    def set_privilege_warning(self, msg: str) -> None:
        self.lbl_priv.setText(msg)
        self.priv_banner.setVisible(bool(msg))

    def show_notice(self, msg: str, is_error: bool = False) -> None:
        self.notice_banner.setObjectName("warnBanner" if is_error else "infoBanner")
        col = PALETTE["danger"] if is_error else PALETTE["accent"]
        self.lbl_notice.setStyleSheet(f"color: {col}; font-weight: 600;")
        self.lbl_notice.setText(msg)
        if st := self.notice_banner.style():
            st.unpolish(self.notice_banner)
            st.polish(self.notice_banner)
        self.notice_banner.show()
