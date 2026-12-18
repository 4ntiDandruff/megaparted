"""AOMEI-style left sidebar: contextual Disk/Partition operations + Pending Operations queue."""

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

from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.tool_caps import ToolCapabilities
from megaparted.ui.context_menu import compute_actions
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.theme import PALETTE


class ActionSidebar(QFrame):
    """Left panel hosting contextual operations on top and staged Pending Operations below."""

    actionTriggered = pyqtSignal(str)
    removeOpRequested = pyqtSignal(str)
    undoDeleteRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        self.setMinimumWidth(250)
        self.setMaximumWidth(310)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 14, 12, 12)
        root.setSpacing(10)

        self.lbl_ctx_title = QLabel("OPERATIONS")
        self.lbl_ctx_title.setObjectName("sectionEyebrow")
        root.addWidget(self.lbl_ctx_title)

        self.lbl_target = QLabel("Select a disk or partition")
        self.lbl_target.setObjectName("mutedLabel")
        self.lbl_target.setWordWrap(True)
        root.addWidget(self.lbl_target)

        self._ops_scroll = QScrollArea()
        self._ops_scroll.setWidgetResizable(True)
        self._ops_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._ops_host = QWidget()
        self._ops_layout = QVBoxLayout(self._ops_host)
        self._ops_layout.setContentsMargins(0, 0, 0, 0)
        self._ops_layout.setSpacing(4)
        self._ops_layout.addStretch(1)
        self._ops_scroll.setWidget(self._ops_host)
        root.addWidget(self._ops_scroll, 3)

        # Pending operations section
        q_head = QHBoxLayout()
        self.lbl_queue_title = QLabel("PENDING OPERATIONS (0)")
        self.lbl_queue_title.setObjectName("sectionEyebrow")
        q_head.addWidget(self.lbl_queue_title)
        q_head.addStretch(1)
        root.addLayout(q_head)

        self.undo_banner = QFrame()
        self.undo_banner.setObjectName("undoBanner")
        ub_lay = QHBoxLayout(self.undo_banner)
        ub_lay.setContentsMargins(8, 6, 8, 6)
        ub_lay.setSpacing(6)
        self.lbl_undo_msg = QLabel("Removed operation")
        self.lbl_undo_msg.setStyleSheet(f"color: {PALETTE['warning']}; font-size: 12px;")
        self.lbl_undo_msg.setWordWrap(True)
        ub_lay.addWidget(self.lbl_undo_msg, 1)
        self.btn_undo_del = QPushButton("Undo")
        self.btn_undo_del.setMinimumHeight(32)
        self.btn_undo_del.clicked.connect(self._on_undo_clicked)
        ub_lay.addWidget(self.btn_undo_del)
        self.undo_banner.hide()
        root.addWidget(self.undo_banner)

        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(self.undo_banner.hide)

        self._q_scroll = QScrollArea()
        self._q_scroll.setWidgetResizable(True)
        self._q_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._q_host = QWidget()
        self._q_layout = QVBoxLayout(self._q_host)
        self._q_layout.setContentsMargins(0, 0, 0, 0)
        self._q_layout.setSpacing(6)
        self._q_layout.addStretch(1)
        self._q_scroll.setWidget(self._q_host)
        root.addWidget(self._q_scroll, 2)

        self._action_buttons: dict[str, QPushButton] = {}
        self.set_queue([])

    def _clear_layout(self, lay: QVBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def set_context(
        self,
        disk: DiskInfo | None,
        part: PartitionInfo | None,
        priv_ok: bool,
        busy: bool,
        caps: ToolCapabilities | None = None,
    ) -> None:
        """Rebuild contextual action buttons for the selected disk, partition, or gap."""
        title, specs = compute_actions(disk, part, priv_ok, busy, caps)
        self.lbl_ctx_title.setText(title)
        if disk is None:
            self.lbl_target.setText("Select a disk or partition")
        elif part is None:
            lock_note = " [OS Disk - Read-Only]" if disk.is_system else ""
            self.lbl_target.setText(f"/dev/{disk.name} ({disk.size_human}){lock_note}")
        elif part.is_unallocated:
            self.lbl_target.setText(f"Unallocated on /dev/{disk.name} ({part.size_human})")
        else:
            fs = (part.fstype or "RAW").upper()
            lock_note = " [OS Locked]" if disk.is_system else ""
            self.lbl_target.setText(f"{part.name} ({fs}, {part.size_human}){lock_note}")

        self._clear_layout(self._ops_layout)
        self._action_buttons.clear()
        for spec in specs:
            btn = QPushButton(f"  {spec.label}")
            btn.setObjectName("sidebarOpBtn")
            btn.setMinimumHeight(44)
            ic_color = spec.color if spec.enabled else PALETTE["text_disabled"]
            btn.setIcon(make_icon(spec.icon, ic_color, 18))
            btn.setIconSize(icon_size(18))
            btn.setEnabled(spec.enabled)
            if spec.tooltip:
                btn.setToolTip(spec.tooltip)
            btn.clicked.connect(lambda _c=False, k=spec.key: self.actionTriggered.emit(k))
            self._ops_layout.addWidget(btn)
            self._action_buttons[spec.key] = btn
        self._ops_layout.addStretch(1)

    def get_action_button(self, key: str) -> QPushButton | None:
        """Return contextual button widget for a given action key (used by tests)."""
        return self._action_buttons.get(key)

    def set_queue(self, ops: list[QueuedOp], busy: bool = False) -> None:
        """Render the staged Pending Operations list with instant remove buttons."""
        self.lbl_queue_title.setText(f"PENDING OPERATIONS ({len(ops)})")
        self._clear_layout(self._q_layout)

        if not ops:
            empty = QLabel("No pending operations.\nChanges take effect only after clicking Apply.")
            empty.setObjectName("mutedLabel")
            empty.setWordWrap(True)
            empty.setContentsMargins(6, 8, 6, 8)
            self._q_layout.addWidget(empty)
            self._q_layout.addStretch(1)
            return

        for idx, op in enumerate(ops, start=1):
            row = QFrame()
            row.setStyleSheet(
                f"QFrame {{ background-color: {PALETTE['bg_subtle']}; border-radius: 8px; }}"
            )
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 8, 6, 8)
            rl.setSpacing(6)
            lbl = QLabel(f"{idx}. {op.desc}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 12px;")
            rl.addWidget(lbl, 1)

            rm = QPushButton()
            rm.setIcon(make_icon("discard", PALETTE["text_secondary"], 14))
            rm.setIconSize(icon_size(14))
            rm.setFixedSize(36, 36)
            rm.setToolTip("Remove operation")
            rm.setEnabled(not busy)
            rm.clicked.connect(lambda _c=False, oid=op.op_id: self.removeOpRequested.emit(oid))
            rl.addWidget(rm)
            self._q_layout.addWidget(row)

        self._q_layout.addStretch(1)

    def show_undo_banner(self, desc: str) -> None:
        """Display inline 6-second Undo banner after an instant single-op removal."""
        short = desc if len(desc) <= 32 else f"{desc[:29]}..."
        self.lbl_undo_msg.setText(f"Removed: {short}")
        self.undo_banner.show()
        self._undo_timer.start(6000)

    def hide_undo_banner(self) -> None:
        """Dismiss inline Undo banner immediately."""
        self._undo_timer.stop()
        self.undo_banner.hide()

    def _on_undo_clicked(self) -> None:
        self.hide_undo_banner()
        self.undoDeleteRequested.emit()
