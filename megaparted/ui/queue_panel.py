"""Zero-friction sidebar queue card with instant delete, 6s inline Undo, and Apply button."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import QueuedOp
from megaparted.ui.icons import render_svg_icon
from megaparted.ui.theme import COLORS


class QueuePanel(QFrame):
    """Borderless queue card listing pending ops with instant delete + 6s inline Undo."""

    removeRequested = pyqtSignal(str)
    clearRequested = pyqtSignal()
    undoRequested = pyqtSignal(list)
    applyRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None, undo_ms: int = 6000) -> None:
        super().__init__(parent)
        self.setProperty("class", "matteCard")
        self._busy = False
        self._ops: list[QueuedOp] = []
        self._last_snapshot: list[tuple[int, QueuedOp]] = []
        self._undo_ms = undo_ms

        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(self.dismiss_undo)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        head = QHBoxLayout()
        self.lbl_status = QLabel("0 Operasi Menunggu", self)
        self.lbl_status.setStyleSheet(
            f"color: {COLORS['muted']}; font-size: 12px; font-weight: 700;"
        )
        self.btn_clear = QPushButton("Kosongkan", self)
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {COLORS['danger_ink']}; "
            "border: none; font-size: 12px; font-weight: 600; padding: 4px 8px; "
            "min-height: 28px; border-radius: 8px; }}"
            f"QPushButton:hover {{ background-color: {COLORS['danger_bg']}; }}"
        )
        self.btn_clear.clicked.connect(self._on_clear_clicked)
        self.btn_clear.hide()
        head.addWidget(self.lbl_status)
        head.addStretch()
        head.addWidget(self.btn_clear)
        layout.addLayout(head)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMaximumHeight(168)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.list_host = QWidget(self.scroll)
        self.list_host.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(6)
        self.scroll.setWidget(self.list_host)
        self.scroll.hide()
        layout.addWidget(self.scroll)

        self.undo_bar = QFrame(self)
        self.undo_bar.setStyleSheet(
            f"QFrame {{ background-color: {COLORS['active']}; border: none; border-radius: 10px; }}"
        )
        ub_l = QHBoxLayout(self.undo_bar)
        ub_l.setContentsMargins(10, 6, 8, 6)
        ub_l.setSpacing(8)
        self.lbl_undo = QLabel("", self.undo_bar)
        self.lbl_undo.setStyleSheet(
            f"background: transparent; color: {COLORS['ink']}; font-size: 12px;"
        )
        self.btn_undo = QPushButton(" Urungkan", self.undo_bar)
        self.btn_undo.setIcon(render_svg_icon("undo", COLORS["ink"], 14))
        self.btn_undo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_undo.setStyleSheet(
            f"QPushButton {{ background-color: {COLORS['accent']}; color: {COLORS['ink']}; "
            "border: none; border-radius: 8px; padding: 0 10px; min-height: 32px; "
            "font-size: 12px; font-weight: 700; }}"
            f"QPushButton:hover {{ background-color: {COLORS['accent_hover']}; }}"
        )
        self.btn_undo.clicked.connect(self._on_undo_clicked)
        ub_l.addWidget(self.lbl_undo, 1)
        ub_l.addWidget(self.btn_undo)
        self.undo_bar.hide()
        layout.addWidget(self.undo_bar)

        self.btn_apply = QPushButton(" Terapkan Operasi", self)
        self.btn_apply.setObjectName("primaryBtn")
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.setIcon(render_svg_icon("check", COLORS["disabled_ink"], 16))
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self._on_apply_clicked)
        layout.addWidget(self.btn_apply)

    def set_ops(self, ops: list[QueuedOp]) -> None:
        self._ops = list(ops)
        self._rebuild_rows()
        self._sync_buttons()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        if busy:
            self.dismiss_undo()
        self._rebuild_rows()
        self._sync_buttons()

    def show_undo_snapshot(self, removed: list[tuple[int, QueuedOp]]) -> None:
        if not removed or self._busy:
            return
        self._last_snapshot = list(removed)
        n = len(removed)
        self.lbl_undo.setText("1 item dihapus" if n == 1 else f"{n} item dihapus")
        self.undo_bar.show()
        self._undo_timer.start(self._undo_ms)

    def dismiss_undo(self) -> None:
        self._undo_timer.stop()
        self._last_snapshot = []
        self.undo_bar.hide()

    def _rebuild_rows(self) -> None:
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

        for op in self._ops:
            row = QFrame(self.list_host)
            row.setStyleSheet(
                f"QFrame {{ background-color: {COLORS['surface']}; "
                "border: none; border-radius: 10px; }}"
            )
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 6, 6, 6)
            rl.setSpacing(6)

            lbl = QLabel(op.desc, row)
            lbl.setWordWrap(True)
            lbl.setStyleSheet(
                f"background: transparent; color: {COLORS['ink']}; font-size: 12px;"
            )
            btn_rm = QPushButton(row)
            btn_rm.setFixedSize(36, 36)
            btn_rm.setEnabled(not self._busy)
            btn_rm.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_rm.setToolTip("Hapus item ini dari antrean")
            btn_rm.setIcon(
                render_svg_icon(
                    "close",
                    COLORS["muted"] if not self._busy else COLORS["disabled_ink"],
                    14,
                )
            )
            btn_rm.setStyleSheet(
                "QPushButton { background: transparent; border: none; border-radius: 8px; }"
                f"QPushButton:hover {{ background-color: {COLORS['danger_bg']}; }}"
            )
            btn_rm.clicked.connect(
                lambda _checked=False, oid=op.op_id: self.removeRequested.emit(oid)
            )
            rl.addWidget(lbl, 1)
            rl.addWidget(btn_rm)
            self.list_layout.addWidget(row)

        self.scroll.setVisible(bool(self._ops))

    def _sync_buttons(self) -> None:
        count = len(self._ops)
        self.lbl_status.setText(f"{count} Operasi Menunggu")
        can_apply = count > 0 and not self._busy
        self.btn_clear.setVisible(count > 0 and not self._busy)
        self.btn_apply.setEnabled(can_apply)
        self.btn_apply.setIcon(
            render_svg_icon("check", COLORS["ink"] if can_apply else COLORS["disabled_ink"], 16)
        )
        self.btn_apply.setText(
            f" Terapkan ({count}) Perubahan" if count > 0 else " Terapkan Operasi"
        )

    def _on_clear_clicked(self) -> None:
        if not self._busy and self._ops:
            self.clearRequested.emit()

    def _on_undo_clicked(self) -> None:
        if self._busy or not self._last_snapshot:
            return
        snap = list(self._last_snapshot)
        self.dismiss_undo()
        self.undoRequested.emit(snap)

    def _on_apply_clicked(self) -> None:
        if not self._busy and self._ops:
            self.dismiss_undo()
            self.applyRequested.emit()
