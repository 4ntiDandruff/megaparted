"""AOMEI-style grouped command ribbon toolbar (icon-above-label) and status banners."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from megaparted import __version__
from megaparted.core.tool_caps import ToolCapabilities, missing_tool_hint
from megaparted.ui.icons import icon_size, make_icon, render_svg_pixmap
from megaparted.ui.theme import PALETTE


class TopToolbar(QFrame):
    """AOMEI Partition Assistant command bar with icon-above-label grouped tool buttons."""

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
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        # Clean compact brand mark
        brand = QHBoxLayout()
        brand.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(render_svg_pixmap("disk", PALETTE["accent"], 26))
        brand.addWidget(logo)
        btxt = QVBoxLayout()
        btxt.setSpacing(0)
        b_title = QLabel("MegaParted")
        b_title.setStyleSheet("font-size: 15px; font-weight: 700; letter-spacing: -0.3px;")
        b_sub = QLabel(f"Partition Assistant {__version__}")
        b_sub.setStyleSheet(f"font-size: 12px; color: {PALETTE['text_muted']};")
        btxt.addWidget(b_title)
        btxt.addWidget(b_sub)
        brand.addLayout(btxt)
        layout.addLayout(brand)
        layout.addSpacing(8)

        # Primary CTA Apply button (prominent solid AOMEI blue)
        self.btn_apply = self._tbtn("Apply", "apply", "#FFFFFF", "ribbonApplyBtn")
        self.btn_apply.setToolTip("Commit all staged Pending Operations to disk (Ctrl+Return)")
        self.btn_apply.clicked.connect(self.applyClicked.emit)
        layout.addWidget(self.btn_apply)

        # Group 1: Queue History
        self.btn_undo = self._tbtn("Undo", "undo")
        self.btn_undo.setToolTip("Undo last staged operation (Ctrl+Z)")
        self.btn_redo = self._tbtn("Redo", "redo")
        self.btn_redo.setToolTip("Redo staged operation (Ctrl+Y)")
        self.btn_discard = self._tbtn("Discard", "discard")
        self.btn_discard.setToolTip("Clear all pending operations")
        self.btn_refresh = self._tbtn("Refresh", "refresh")
        self.btn_refresh.setToolTip("Rescan all physical disks (F5)")
        layout.addWidget(
            self._group(
                [
                    (self.btn_undo, self.undoClicked),
                    (self.btn_redo, self.redoClicked),
                    (self.btn_discard, self.discardClicked),
                    (self.btn_refresh, self.refreshClicked),
                ]
            )
        )

        # Group 2: Clone, Recovery & Windows Wizards
        self.btn_clone = self._tbtn("Clone", "clone", PALETTE["text_secondary"])
        self.btn_recover = self._tbtn("Recover", "recover", PALETTE["text_secondary"])
        self.btn_wintools = self._tbtn("Win Tools", "windows", PALETTE["text_secondary"])
        layout.addWidget(
            self._group(
                [
                    (self.btn_clone, self.cloneClicked),
                    (self.btn_recover, self.recoverClicked),
                    (self.btn_wintools, self.winToolsClicked),
                ]
            )
        )

        # Group 3: Disk & FS Diagnostics
        self.btn_health = self._tbtn("Health", "health", PALETTE["text_secondary"])
        self.btn_surface = self._tbtn("Surface", "surface", PALETTE["text_secondary"])
        self.btn_check = self._tbtn("Check FS", "check", PALETTE["text_secondary"])
        layout.addWidget(
            self._group(
                [
                    (self.btn_health, self.healthClicked),
                    (self.btn_surface, self.surfaceClicked),
                    (self.btn_check, self.checkClicked),
                ]
            )
        )

        layout.addStretch(1)
        self.update_state(pending_count=0, can_undo=False, can_redo=False, busy=False)

    def _tbtn(
        self,
        text: str,
        icon_name: str,
        color: str = PALETTE["text_secondary"],
        obj_name: str = "ribbonBtn",
    ) -> QToolButton:
        btn = QToolButton()
        btn.setObjectName(obj_name)
        btn.setText(text)
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        btn.setIcon(make_icon(icon_name, color, 20))
        btn.setIconSize(icon_size(20))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _group(self, pairs: list[tuple[QToolButton, pyqtSignal]]) -> QFrame:
        frame = QFrame()
        frame.setObjectName("ribbonGroup")
        hl = QHBoxLayout(frame)
        hl.setContentsMargins(4, 2, 4, 2)
        hl.setSpacing(2)
        for btn, sig in pairs:
            btn.clicked.connect(sig.emit)
            hl.addWidget(btn)
        return frame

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
        """Synchronize ribbon button labels, icons, tooltips, and enabled states."""
        has_ops = not busy and pending_count > 0
        self.btn_apply.setText(f"Apply ({pending_count})" if pending_count else "Apply")
        self.btn_apply.setEnabled(has_ops)
        apply_ic_col = "#FFFFFF" if has_ops else PALETTE["text_disabled"]
        self.btn_apply.setIcon(make_icon("apply", apply_ic_col, 20))

        self.btn_undo.setEnabled(not busy and can_undo)
        self.btn_redo.setEnabled(not busy and can_redo)
        self.btn_discard.setEnabled(has_ops)
        self.btn_refresh.setEnabled(not busy)

        can_clone = caps.has_clone if caps else True
        can_rec = caps.testdisk if caps else True
        can_win = caps.has_windows_tools if caps else True
        self.btn_clone.setEnabled(not busy and has_disk and can_clone)
        self.btn_clone.setToolTip(
            "Clone selected Disk or Partition" if can_clone else missing_tool_hint("ddrescue")
        )
        self.btn_recover.setEnabled(not busy and has_disk and can_rec)
        self.btn_recover.setToolTip(
            "Scan and recover lost partitions" if can_rec else missing_tool_hint("testdisk")
        )
        self.btn_health.setEnabled(not busy and has_disk)
        self.btn_surface.setEnabled(not busy and has_disk)
        self.btn_check.setEnabled(not busy and has_part)
        self.btn_wintools.setEnabled(not busy and can_win)
        self.btn_wintools.setToolTip(
            "UEFI Boot Manager, Windows Password Reset, BitLocker"
            if can_win
            else missing_tool_hint("efibootmgr")
        )
        _ = status_text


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
        if msg:
            self.lbl_priv.setText(msg)
            self.priv_banner.show()
        else:
            self.priv_banner.hide()

    def show_notice(self, msg: str, is_error: bool = False) -> None:
        self.notice_banner.setObjectName("warnBanner" if is_error else "infoBanner")
        col = PALETTE["danger"] if is_error else PALETTE["accent"]
        self.lbl_notice.setStyleSheet(f"color: {col}; font-weight: 600;")
        self.lbl_notice.setText(msg)
        st = self.notice_banner.style()
        if st is not None:
            st.unpolish(self.notice_banner)
            st.polish(self.notice_banner)
        self.notice_banner.show()
