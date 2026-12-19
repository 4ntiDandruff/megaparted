"""AOMEI v10.10-v11.0 right contextual sidebar: Summary card, ops, queue & Inline Inspector."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.tool_caps import ToolCapabilities
from megaparted.ui.context_menu import compute_actions, compute_advanced_actions
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.inspector_panel import InlineInspectorPanel
from megaparted.ui.palette import PALETTE
from megaparted.ui.pie_chart import SidebarSummaryCard


def _scroll_box(spacing: int) -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    host = QWidget()
    lay = QVBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    lay.addStretch(1)
    area.setWidget(host)
    return area, lay


def _row_btn(text: str, icon_name: str, color: str) -> QPushButton:
    btn = QPushButton(f"  {text}")
    btn.setObjectName("sidebarOpBtn")
    btn.setFixedHeight(36)
    btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    btn.setIcon(make_icon(icon_name, color, 17))
    btn.setIconSize(icon_size(17))
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    return btn


class ActionSidebar(QFrame):
    """Right-side AOMEI contextual panel with Pie/Disk card, ops list, queue & Inline Inspector."""

    actionTriggered = pyqtSignal(str)
    wizardTriggered = pyqtSignal(str)
    removeOpRequested = pyqtSignal(str)
    undoDeleteRequested = pyqtSignal()
    applyClicked = pyqtSignal()
    discardClicked = pyqtSignal()
    smartDetailsRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        self.setMinimumWidth(266)
        self.setMaximumWidth(316)
        self._cur_disk: DiskInfo | None = None
        self._cur_part: PartitionInfo | None = None
        self._temp_unit = "C"
        self._action_buttons: dict[str, QPushButton] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(0)

        self.stack = QStackedWidget()
        self.ops_page = self._build_ops_page()
        self.inspector_page = InlineInspectorPanel()
        self.inspector_page.backRequested.connect(self.hide_inspector)
        self.inspector_page.smartDetailsRequested.connect(self.smartDetailsRequested.emit)
        self.stack.addWidget(self.ops_page)
        self.stack.addWidget(self.inspector_page)
        outer.addWidget(self.stack)
        self.set_queue([])

    def _build_ops_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self.summary_card = SidebarSummaryCard()
        self.summary_card.propertiesClicked.connect(self.show_inspector)
        self.pie_chart = self.summary_card.pie_chart
        self.lbl_target = self.summary_card.lbl_target
        self.lbl_target_meta = self.summary_card.lbl_target_meta
        self.btn_properties = self.summary_card.btn_properties
        root.addWidget(self.summary_card)

        self.lbl_ctx_title = QLabel("OPERATIONS")
        self.lbl_ctx_title.setObjectName("sectionEyebrow")
        root.addWidget(self.lbl_ctx_title)
        self._ops_scroll, self._ops_layout = _scroll_box(2)
        root.addWidget(self._ops_scroll, 4)

        self.lbl_queue_title = QLabel("PENDING OPERATIONS (0)")
        self.lbl_queue_title.setObjectName("sectionEyebrow")
        root.addWidget(self.lbl_queue_title)
        root.addWidget(self._build_undo_banner())
        self._q_scroll, self._q_layout = _scroll_box(5)
        self._q_scroll.setMaximumHeight(156)
        root.addWidget(self._q_scroll, 2)
        root.addWidget(self._build_queue_footer())
        return page

    def _build_undo_banner(self) -> QFrame:
        self.undo_banner = QFrame()
        self.undo_banner.setObjectName("undoBanner")
        ub = QHBoxLayout(self.undo_banner)
        ub.setContentsMargins(8, 5, 8, 5)
        self.lbl_undo_msg = QLabel("Removed operation")
        self.lbl_undo_msg.setStyleSheet(f"color: {PALETTE['warning']}; font-size: 12px;")
        self.lbl_undo_msg.setWordWrap(True)
        self.btn_undo_del = QPushButton("Undo")
        self.btn_undo_del.setMinimumHeight(30)
        self.btn_undo_del.clicked.connect(self._on_undo_clicked)
        ub.addWidget(self.lbl_undo_msg, 1)
        ub.addWidget(self.btn_undo_del)
        self.undo_banner.hide()
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(self.undo_banner.hide)
        return self.undo_banner

    def _build_queue_footer(self) -> QWidget:
        self._q_footer = QWidget()
        qf = QHBoxLayout(self._q_footer)
        qf.setContentsMargins(0, 2, 0, 0)
        qf.setSpacing(6)
        self.btn_side_apply = QPushButton("Apply")
        self.btn_side_apply.setObjectName("primaryBtn")
        self.btn_side_apply.setMinimumHeight(40)
        self.btn_side_apply.clicked.connect(self.applyClicked.emit)
        self.btn_side_discard = QPushButton("Discard")
        self.btn_side_discard.setMinimumHeight(40)
        self.btn_side_discard.clicked.connect(self.discardClicked.emit)
        qf.addWidget(self.btn_side_apply, 2)
        qf.addWidget(self.btn_side_discard, 1)
        self._q_footer.hide()
        return self._q_footer

    def _clear_layout(self, lay: QVBoxLayout) -> None:
        while lay.count() > 1:
            item = lay.takeAt(0)
            if item and (w := item.widget()):
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def show_inspector(self) -> None:
        """Switch right sidebar to Inline Properties & S.M.A.R.T. Inspector."""
        if self._cur_disk is None:
            return
        if self._cur_part is None:
            self.inspector_page.show_disk(self._cur_disk, temp_unit=self._temp_unit)
        else:
            self.inspector_page.show_partition(self._cur_disk, self._cur_part)
        self.stack.setCurrentWidget(self.inspector_page)

    def hide_inspector(self) -> None:
        """Return right sidebar from Inline Inspector back to contextual Operations list."""
        self.stack.setCurrentWidget(self.ops_page)

    def set_context(
        self, disk: DiskInfo | None, part: PartitionInfo | None,
        priv_ok: bool, busy: bool, caps: ToolCapabilities | None = None,
        temp_unit: str = "C",
    ) -> None:
        """Rebuild target summary card, contextual action list, and sync inline inspector."""
        self._cur_disk, self._cur_part, self._temp_unit = disk, part, temp_unit
        title, specs = compute_actions(disk, part, priv_ok, busy, caps)
        self.lbl_ctx_title.setText(title)
        self.summary_card.update_target(disk, part)
        self._clear_layout(self._ops_layout)
        self._action_buttons.clear()
        for spec in specs:
            col = spec.color if spec.enabled else PALETTE["text_disabled"]
            btn = _row_btn(spec.label, spec.icon, col)
            btn.setEnabled(spec.enabled)
            if spec.tooltip:
                btn.setToolTip(spec.tooltip)
            btn.clicked.connect(lambda _c=False, k=spec.key: self.actionTriggered.emit(k))
            self._ops_layout.insertWidget(self._ops_layout.count() - 1, btn)
            self._action_buttons[spec.key] = btn
        if disk is not None and part is not None and not part.is_unallocated:
            adv_btn = _row_btn("Advanced >", "settings", PALETTE["accent"])
            adv_menu = QMenu(adv_btn)
            for sp in compute_advanced_actions(disk, part, priv_ok, busy):
                act = QAction(sp.label, adv_menu)
                col_a = sp.color if sp.enabled else PALETTE["text_disabled"]
                act.setIcon(make_icon(sp.icon, col_a, 16))
                act.setEnabled(sp.enabled)
                act.triggered.connect(lambda _c=False, k=sp.key: self.actionTriggered.emit(k))
                adv_menu.addAction(act)
            adv_btn.setMenu(adv_menu)
            self._ops_layout.insertWidget(self._ops_layout.count() - 1, adv_btn)
            self._action_buttons["advanced"] = adv_btn
        if self.stack.currentWidget() is self.inspector_page:
            self.hide_inspector() if disk is None else self.show_inspector()

    def get_action_button(self, key: str) -> QPushButton | None:
        return self._action_buttons.get(key)

    def set_queue(self, ops: list[QueuedOp], busy: bool = False) -> None:
        """Render staged Pending Operations list and bottom Apply/Discard controls."""
        self.lbl_queue_title.setText(f"PENDING OPERATIONS ({len(ops)})")
        self._clear_layout(self._q_layout)
        if not ops:
            empty = QLabel("No pending changes.")
            empty.setObjectName("mutedLabel")
            self._q_layout.insertWidget(0, empty)
            self._q_footer.hide()
            return
        for idx, op in enumerate(ops, 1):
            row = QFrame()
            row.setObjectName("targetCard")
            hl = QHBoxLayout(row)
            hl.setContentsMargins(8, 5, 6, 5)
            lbl = QLabel(f"{idx}. {op.desc}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 12px;")
            rm = QPushButton("x")
            rm.setFixedSize(26, 26)
            rm.setEnabled(not busy)
            rm.clicked.connect(lambda _c=False, oid=op.op_id: self.removeOpRequested.emit(oid))
            hl.addWidget(lbl, 1)
            hl.addWidget(rm)
            self._q_layout.insertWidget(self._q_layout.count() - 1, row)
        self.btn_side_apply.setText(f"Apply ({len(ops)})")
        self.btn_side_apply.setEnabled(not busy)
        self.btn_side_discard.setEnabled(not busy)
        self._q_footer.show()

    def show_undo_banner(self, desc: str) -> None:
        self.lbl_undo_msg.setText(f"Removed: {desc}")
        self.undo_banner.show()
        self._undo_timer.start(8000)

    def hide_undo_banner(self) -> None:
        self._undo_timer.stop()
        self.undo_banner.hide()

    def _on_undo_clicked(self) -> None:
        self.hide_undo_banner()
        self.undoDeleteRequested.emit()
