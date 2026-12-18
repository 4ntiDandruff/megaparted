"""AOMEI-style top action toolbar and inline privilege/notice status banners."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from megaparted.core.tool_caps import ToolCapabilities, missing_tool_hint
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.theme import PALETTE


class TopToolbar(QFrame):
    """Top action bar mirroring AOMEI Partition Assistant primary workflow controls."""

    applyClicked = pyqtSignal()
    undoClicked = pyqtSignal()
    redoClicked = pyqtSignal()
    discardClicked = pyqtSignal()
    refreshClicked = pyqtSignal()
    cloneClicked = pyqtSignal()
    recoverClicked = pyqtSignal()
    healthClicked = pyqtSignal()
    surfaceClicked = pyqtSignal()
    checkClicked = pyqtSignal()
    winToolsClicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("topToolbar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.btn_apply = self._btn("Apply", "apply", "#FFFFFF", "primaryBtn")
        self.btn_undo = self._btn("Undo", "undo")
        self.btn_redo = self._btn("Redo", "redo")
        self.btn_discard = self._btn("Discard", "discard")
        self.btn_refresh = self._btn("Refresh", "refresh")
        self.btn_clone = self._btn("Clone", "clone", PALETTE["accent"])
        self.btn_recover = self._btn("Recover", "recover", PALETTE["warning"])
        self.btn_health = self._btn("Health", "health", PALETTE["success"])
        self.btn_surface = self._btn("Surface", "surface", PALETTE["accent"])
        self.btn_check = self._btn("Check", "check", PALETTE["accent"])
        self.btn_wintools = self._btn("Win Tools", "windows", PALETTE["accent"])

        for b, sig in (
            (self.btn_apply, self.applyClicked),
            (self.btn_undo, self.undoClicked),
            (self.btn_redo, self.redoClicked),
            (self.btn_discard, self.discardClicked),
            (self.btn_refresh, self.refreshClicked),
        ):
            b.clicked.connect(sig.emit)
            layout.addWidget(b)

        layout.addSpacing(8)
        for b, sig in (
            (self.btn_clone, self.cloneClicked),
            (self.btn_recover, self.recoverClicked),
            (self.btn_health, self.healthClicked),
            (self.btn_surface, self.surfaceClicked),
            (self.btn_check, self.checkClicked),
            (self.btn_wintools, self.winToolsClicked),
        ):
            b.clicked.connect(sig.emit)
            layout.addWidget(b)

        layout.addStretch(1)
        self.lbl_status = QLabel("Ready")
        self.lbl_status.setObjectName("mutedLabel")
        layout.addWidget(self.lbl_status)
        self.update_state(pending_count=0, can_undo=False, can_redo=False, busy=False)

    def _btn(
        self, text: str, icon_name: str, color: str = PALETTE["text_primary"], obj_name: str = ""
    ) -> QPushButton:
        btn = QPushButton(f" {text}")
        if obj_name:
            btn.setObjectName(obj_name)
        btn.setMinimumHeight(44)
        btn.setIcon(make_icon(icon_name, color, 17))
        btn.setIconSize(icon_size(17))
        return btn

    def update_state(
        self,
        pending_count: int,
        can_undo: bool,
        can_redo: bool,
        busy: bool,
        has_disk: bool = False,
        has_part: bool = False,
        status_text: str = "",
        caps: ToolCapabilities | None = None,
    ) -> None:
        """Synchronize button labels, tooltips, and enabled states with staging & tool caps."""
        self.btn_apply.setText(f" Apply ({pending_count})" if pending_count else " Apply")
        self.btn_apply.setEnabled(not busy and pending_count > 0)
        self.btn_undo.setEnabled(not busy and can_undo)
        self.btn_redo.setEnabled(not busy and can_redo)
        self.btn_discard.setEnabled(not busy and pending_count > 0)
        self.btn_refresh.setEnabled(not busy)

        can_clone = caps.has_clone if caps else True
        can_rec = caps.testdisk if caps else True
        can_win = caps.has_windows_tools if caps else True
        self.btn_clone.setEnabled(not busy and has_disk and can_clone)
        self.btn_clone.setToolTip("" if can_clone else missing_tool_hint("ddrescue"))
        self.btn_recover.setEnabled(not busy and has_disk and can_rec)
        self.btn_recover.setToolTip("" if can_rec else missing_tool_hint("testdisk"))
        self.btn_health.setEnabled(not busy and has_disk)
        self.btn_surface.setEnabled(not busy and has_disk)
        self.btn_check.setEnabled(not busy and has_part)
        self.btn_wintools.setEnabled(not busy and can_win)
        self.btn_wintools.setToolTip("" if can_win else missing_tool_hint("efibootmgr"))
        if status_text:
            self.lbl_status.setText(status_text)


class StatusBannerArea(QWidget):
    """Inline privilege warning banner (with pkexec fallback) and dismissible notice bar."""

    pkexecRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.priv_banner = QFrame()
        self.priv_banner.setObjectName("warnBanner")
        pb_l = QHBoxLayout(self.priv_banner)
        pb_l.setContentsMargins(12, 8, 12, 8)
        self.lbl_priv = QLabel("")
        self.lbl_priv.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        self.lbl_priv.setWordWrap(True)
        self.btn_pkexec = QPushButton("Relaunch as Root (pkexec)")
        self.btn_pkexec.setObjectName("dangerBtn")
        self.btn_pkexec.setMinimumHeight(40)
        self.btn_pkexec.clicked.connect(self.pkexecRequested.emit)
        pb_l.addWidget(self.lbl_priv, 1)
        pb_l.addWidget(self.btn_pkexec)
        self.priv_banner.hide()
        lay.addWidget(self.priv_banner)

        self.notice_banner = QFrame()
        self.notice_banner.setObjectName("infoBanner")
        nb_l = QHBoxLayout(self.notice_banner)
        nb_l.setContentsMargins(12, 8, 12, 8)
        self.lbl_notice = QLabel("")
        self.lbl_notice.setWordWrap(True)
        btn_dismiss = QPushButton("Dismiss")
        btn_dismiss.setMinimumHeight(34)
        btn_dismiss.clicked.connect(self.notice_banner.hide)
        nb_l.addWidget(self.lbl_notice, 1)
        nb_l.addWidget(btn_dismiss)
        self.notice_banner.hide()
        lay.addWidget(self.notice_banner)

    def set_privilege_warning(self, msg: str) -> None:
        """Show or hide root/sudo warning banner with pkexec relaunch action."""
        if msg:
            self.lbl_priv.setText(msg)
            self.priv_banner.show()
        else:
            self.priv_banner.hide()

    def show_notice(self, msg: str, is_error: bool = False) -> None:
        """Show dismissible status or error notice banner."""
        self.notice_banner.setObjectName("warnBanner" if is_error else "infoBanner")
        col = PALETTE["danger"] if is_error else PALETTE["accent"]
        self.lbl_notice.setStyleSheet(f"color: {col}; font-weight: 600;")
        self.lbl_notice.setText(msg)
        st = self.notice_banner.style()
        if st is not None:
            st.unpolish(self.notice_banner)
            st.polish(self.notice_banner)
        self.notice_banner.show()
