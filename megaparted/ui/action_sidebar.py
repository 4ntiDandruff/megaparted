"""AOMEI-style left sidebar: Target Card, calm contextual ops, Wizards, and Pending Queue."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.tool_caps import ToolCapabilities, missing_tool_hint
from megaparted.ui.context_menu import compute_actions
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.theme import PALETTE

_WIZARDS = (
    ("clone", "Clone Disk / Partition", "clone"),
    ("recover_part", "Partition Recovery", "recover"),
    ("win_tools", "Windows Servicing", "windows"),
)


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


def _make_row_btn(text: str, icon_name: str, color: str) -> QPushButton:
    btn = QPushButton(f"  {text}")
    btn.setObjectName("sidebarOpBtn")
    btn.setFixedHeight(38)
    btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    btn.setIcon(make_icon(icon_name, color, 18))
    btn.setIconSize(icon_size(18))
    return btn


class ActionSidebar(QFrame):
    """Left panel hosting Target Card, contextual operations, Wizards, and Pending Queue."""

    actionTriggered = pyqtSignal(str)
    wizardTriggered = pyqtSignal(str)
    removeOpRequested = pyqtSignal(str)
    undoDeleteRequested = pyqtSignal()
    applyClicked = pyqtSignal()
    discardClicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelCard")
        self.setMinimumWidth(262)
        self.setMaximumWidth(310)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        root.addWidget(self._build_target_card())

        self.lbl_ctx_title = QLabel("OPERATIONS")
        self.lbl_ctx_title.setObjectName("sectionEyebrow")
        self.lbl_ctx_title.setContentsMargins(2, 4, 0, 2)
        root.addWidget(self.lbl_ctx_title)
        self._ops_scroll, self._ops_layout = _scroll_box(2)
        root.addWidget(self._ops_scroll, 3)

        lbl_wiz = QLabel("WIZARDS")
        lbl_wiz.setObjectName("sectionEyebrow")
        lbl_wiz.setContentsMargins(2, 8, 0, 2)
        root.addWidget(lbl_wiz)
        self._wiz_btns: dict[str, QPushButton] = {}
        for key, text, icon_name in _WIZARDS:
            wb = _make_row_btn(text, icon_name, PALETTE["text_secondary"])
            wb.clicked.connect(lambda _c=False, k=key: self.wizardTriggered.emit(k))
            root.addWidget(wb)
            self._wiz_btns[key] = wb

        self.lbl_queue_title = QLabel("PENDING OPERATIONS (0)")
        self.lbl_queue_title.setObjectName("sectionEyebrow")
        self.lbl_queue_title.setContentsMargins(2, 8, 0, 2)
        root.addWidget(self.lbl_queue_title)
        root.addWidget(self._build_undo_banner())
        self._q_scroll, self._q_layout = _scroll_box(6)
        root.addWidget(self._q_scroll, 2)
        root.addWidget(self._build_queue_footer())

        self._action_buttons: dict[str, QPushButton] = {}
        self.set_queue([])

    def _build_target_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("targetCard")
        tc = QHBoxLayout(card)
        tc.setContentsMargins(10, 10, 10, 10)
        tc.setSpacing(10)
        self._target_icon = QLabel()
        self._target_icon.setFixedSize(26, 26)
        self._target_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tc.addWidget(self._target_icon)
        t_col = QVBoxLayout()
        t_col.setContentsMargins(0, 0, 0, 0)
        t_col.setSpacing(2)
        self.lbl_target = QLabel("No selection")
        self.lbl_target.setStyleSheet("font-weight: 700; font-size: 13px;")
        self.lbl_target.setWordWrap(True)
        self.lbl_target_meta = QLabel("Select a disk or partition")
        self.lbl_target_meta.setObjectName("mutedLabel")
        self.lbl_target_meta.setWordWrap(True)
        t_col.addWidget(self.lbl_target)
        t_col.addWidget(self.lbl_target_meta)
        tc.addLayout(t_col, 1)
        return card

    def _build_undo_banner(self) -> QFrame:
        self.undo_banner = QFrame()
        self.undo_banner.setObjectName("undoBanner")
        ub = QHBoxLayout(self.undo_banner)
        ub.setContentsMargins(8, 6, 8, 6)
        ub.setSpacing(6)
        self.lbl_undo_msg = QLabel("Removed operation")
        self.lbl_undo_msg.setStyleSheet(f"color: {PALETTE['warning']}; font-size: 12px;")
        self.lbl_undo_msg.setWordWrap(True)
        self.btn_undo_del = QPushButton("Undo")
        self.btn_undo_del.setMinimumHeight(34)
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
        qf.setSpacing(8)
        self.btn_side_apply = QPushButton("Apply")
        self.btn_side_apply.setObjectName("primaryBtn")
        self.btn_side_apply.setMinimumHeight(44)
        self.btn_side_apply.clicked.connect(self.applyClicked.emit)
        self.btn_side_discard = QPushButton("Discard")
        self.btn_side_discard.setMinimumHeight(44)
        self.btn_side_discard.clicked.connect(self.discardClicked.emit)
        qf.addWidget(self.btn_side_apply, 2)
        qf.addWidget(self.btn_side_discard, 1)
        self._q_footer.hide()
        return self._q_footer
    def _clear_layout(self, lay: QVBoxLayout) -> None:
        while lay.count():
            w = lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
    def _update_target_card(self, disk: DiskInfo | None, part: PartitionInfo | None) -> None:
        if disk is None:
            self._target_icon.setPixmap(make_icon("disk", PALETTE["text_muted"], 22).pixmap(22, 22))
            self.lbl_target.setText("No disk selected")
            self.lbl_target_meta.setText("Select a disk or partition to inspect")
            self.lbl_target_meta.setStyleSheet(f"font-size: 12px; color: {PALETTE['text_muted']};")
            return
        is_usb = (disk.tran or "").lower() == "usb"
        ic = "shield" if disk.is_system else ("usb" if is_usb else "disk")
        ic_col = PALETTE["danger"] if disk.is_system else PALETTE["accent"]
        meta_col = PALETTE["danger"] if disk.is_system else PALETTE["text_secondary"]
        self._target_icon.setPixmap(make_icon(ic, ic_col, 22).pixmap(22, 22))
        if part is None:
            pt = "MBR" if (disk.pttype or "").lower() == "dos" else (disk.pttype or "RAW").upper()
            self.lbl_target.setText(f"/dev/{disk.name}")
            self.lbl_target_meta.setText(
                "OS Disk - Read-Only" if disk.is_system else f"{pt} · {disk.size_human}"
            )
        elif part.is_unallocated:
            self.lbl_target.setText("Unallocated Space")
            self.lbl_target_meta.setText(f"/dev/{disk.name} · {part.size_human}")
        else:
            fs = (part.fstype or "RAW").upper()
            lock = " · OS Locked" if disk.is_system else ""
            self.lbl_target.setText(f"/dev/{part.name}")
            self.lbl_target_meta.setText(f"{fs} · {part.size_human}{lock}")
        self.lbl_target_meta.setStyleSheet(f"font-size: 12px; color: {meta_col};")

    def set_context(
        self,
        disk: DiskInfo | None,
        part: PartitionInfo | None,
        priv_ok: bool,
        busy: bool,
        caps: ToolCapabilities | None = None,
    ) -> None:
        """Rebuild target summary card, contextual action list, and wizard availability."""
        title, specs = compute_actions(disk, part, priv_ok, busy, caps)
        self.lbl_ctx_title.setText(title)
        self._update_target_card(disk, part)
        self._clear_layout(self._ops_layout)
        self._action_buttons.clear()
        for spec in specs:
            col = spec.color if spec.enabled else PALETTE["text_disabled"]
            btn = _make_row_btn(spec.label, spec.icon, col)
            btn.setEnabled(spec.enabled)
            if spec.tooltip:
                btn.setToolTip(spec.tooltip)
            btn.clicked.connect(lambda _c=False, k=spec.key: self.actionTriggered.emit(k))
            self._ops_layout.addWidget(btn)
            self._action_buttons[spec.key] = btn
        self._ops_layout.addStretch(1)
        if (h := self._ops_scroll.widget()) is not None:
            h.setMinimumHeight(max(44, len(specs) * 40))

        has_disk, readable = disk is not None, priv_ok and not busy
        has_cl = caps.has_clone if caps else True
        has_td = caps.testdisk if caps else True
        has_wt = caps.has_windows_tools if caps else True
        w_map = {
            "clone": (readable and has_disk and has_cl, "" if has_cl else "ddrescue"),
            "recover_part": (readable and has_disk and has_td, "" if has_td else "testdisk"),
            "win_tools": (readable and has_wt, "" if has_wt else "chntpw"),
        }
        for key, _text, ic_name in _WIZARDS:
            enabled, missing = w_map[key]
            wb = self._wiz_btns[key]
            wb.setEnabled(enabled)
            wb.setToolTip(missing_tool_hint(missing) if missing else "")
            col = PALETTE["text_secondary"] if enabled else PALETTE["text_disabled"]
            wb.setIcon(make_icon(ic_name, col, 18))
    def get_action_button(self, key: str) -> QPushButton | None:
        return self._action_buttons.get(key)

    def set_queue(self, ops: list[QueuedOp], busy: bool = False) -> None:
        """Render the staged Pending Operations list with instant remove & inline Apply bar."""
        self.lbl_queue_title.setText(f"PENDING OPERATIONS ({len(ops)})")
        self._clear_layout(self._q_layout)
        if not ops:
            empty = QLabel("No pending operations.\nChanges take effect only after clicking Apply.")
            empty.setObjectName("mutedLabel")
            empty.setWordWrap(True)
            empty.setContentsMargins(6, 6, 6, 6)
            self._q_layout.addWidget(empty)
            self._q_layout.addStretch(1)
            if (qh := self._q_scroll.widget()) is not None:
                qh.setMinimumHeight(48)
            self._q_footer.hide()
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
        if (qh := self._q_scroll.widget()) is not None:
            qh.setMinimumHeight(max(56, len(ops) * 58))
        self.btn_side_apply.setText(f"Apply ({len(ops)})")
        self.btn_side_apply.setEnabled(not busy)
        self.btn_side_discard.setEnabled(not busy)
        self._q_footer.show()
    def show_undo_banner(self, desc: str) -> None:
        """Display inline 6-second Undo banner after an instant single-op removal."""
        short = desc if len(desc) <= 30 else f"{desc[:27]}..."
        self.lbl_undo_msg.setText(f"Removed: {short}")
        self.undo_banner.show()
        self._undo_timer.start(6000)
    def hide_undo_banner(self) -> None:
        self._undo_timer.stop()
        self.undo_banner.hide()
    def _on_undo_clicked(self) -> None:
        self.hide_undo_banner()
        self.undoDeleteRequested.emit()
