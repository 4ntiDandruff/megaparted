"""AOMEI-style top action toolbar (Apply, Undo, Redo, Discard, Refresh, Quick Tools)."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.theme import PALETTE


class TopToolbar(QFrame):
    """Top action bar mirroring AOMEI Partition Assistant primary workflow controls."""

    applyClicked = pyqtSignal()
    undoClicked = pyqtSignal()
    redoClicked = pyqtSignal()
    discardClicked = pyqtSignal()
    refreshClicked = pyqtSignal()
    healthClicked = pyqtSignal()
    surfaceClicked = pyqtSignal()
    checkClicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("topToolbar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)

        self.btn_apply = self._btn("Apply", "apply", "#FFFFFF", "primaryBtn")
        self.btn_apply.setMinimumHeight(44)
        self.btn_apply.clicked.connect(self.applyClicked.emit)
        layout.addWidget(self.btn_apply)

        self.btn_undo = self._btn("Undo", "undo")
        self.btn_undo.setMinimumHeight(44)
        self.btn_undo.clicked.connect(self.undoClicked.emit)
        layout.addWidget(self.btn_undo)

        self.btn_redo = self._btn("Redo", "redo")
        self.btn_redo.setMinimumHeight(44)
        self.btn_redo.clicked.connect(self.redoClicked.emit)
        layout.addWidget(self.btn_redo)

        self.btn_discard = self._btn("Discard", "discard")
        self.btn_discard.setMinimumHeight(44)
        self.btn_discard.clicked.connect(self.discardClicked.emit)
        layout.addWidget(self.btn_discard)

        self.btn_refresh = self._btn("Refresh", "refresh")
        self.btn_refresh.setMinimumHeight(44)
        self.btn_refresh.clicked.connect(self.refreshClicked.emit)
        layout.addWidget(self.btn_refresh)

        layout.addSpacing(12)

        self.btn_health = self._btn("Disk Health", "health", PALETTE["success"])
        self.btn_health.setMinimumHeight(44)
        self.btn_health.clicked.connect(self.healthClicked.emit)
        layout.addWidget(self.btn_health)

        self.btn_surface = self._btn("Surface Test", "surface", PALETTE["accent"])
        self.btn_surface.setMinimumHeight(44)
        self.btn_surface.clicked.connect(self.surfaceClicked.emit)
        layout.addWidget(self.btn_surface)

        self.btn_check = self._btn("Check Partition", "check", PALETTE["accent"])
        self.btn_check.setMinimumHeight(44)
        self.btn_check.clicked.connect(self.checkClicked.emit)
        layout.addWidget(self.btn_check)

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
        btn.setIcon(make_icon(icon_name, color, 18))
        btn.setIconSize(icon_size(18))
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
    ) -> None:
        """Synchronize button labels and enabled states with staging and scan state."""
        self.btn_apply.setText(f" Apply ({pending_count})" if pending_count else " Apply")
        self.btn_apply.setEnabled(not busy and pending_count > 0)
        self.btn_undo.setEnabled(not busy and can_undo)
        self.btn_redo.setEnabled(not busy and can_redo)
        self.btn_discard.setEnabled(not busy and pending_count > 0)
        self.btn_refresh.setEnabled(not busy)
        self.btn_health.setEnabled(not busy and has_disk)
        self.btn_surface.setEnabled(not busy and has_disk)
        self.btn_check.setEnabled(not busy and has_part)
        if status_text:
            self.lbl_status.setText(status_text)
