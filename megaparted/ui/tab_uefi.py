"""UEFI Boot Manager tab widget backed by efibootmgr."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.ops_uefi import (
    EfiBootEntry,
    EfiBootState,
    delete_uefi_entry,
    read_uefi_entries,
    set_uefi_boot_order,
    set_uefi_next_boot,
    toggle_uefi_entry_active,
)
from megaparted.ui.theme import PALETTE
from megaparted.workers.v04_worker import AsyncTaskWorker


class UefiBootTab(QWidget):
    """Interactive UEFI NVRAM Boot Order & Entry Manager panel."""

    def __init__(self, available: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._available = available
        self._state: EfiBootState | None = None
        self._worker: AsyncTaskWorker | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        self.lbl_info = QLabel(
            "Loading UEFI NVRAM boot entries..."
            if available
            else "efibootmgr is not installed on this host."
        )
        self.lbl_info.setObjectName("mutedLabel")
        self.lbl_info.setWordWrap(True)
        lay.addWidget(self.lbl_info)

        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setMinimumHeight(210)
        self.tree.setHeaderLabels(["Boot ID", "Label", "Status", "Device / EFI Path"])
        hdr = self.tree.header()
        assert hdr is not None
        for c, w in ((0, 82), (1, 190), (2, 118)):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
            hdr.resizeSection(c, w)
        hdr.setStretchLastSection(True)
        self.tree.currentItemChanged.connect(lambda *_: self._sync_btn_state())
        lay.addWidget(self.tree)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.btn_up = self._mk_btn("Move Up", lambda: self._shift_order(-1))
        self.btn_down = self._mk_btn("Move Down", lambda: self._shift_order(1))
        self.btn_next = self._mk_btn("Set Next Boot", self._set_next)
        self.btn_toggle = self._mk_btn("Toggle Active", self._toggle_active)
        self.btn_del = self._mk_btn("Delete Entry", self._delete_entry, danger=True)
        self.btn_ref = self._mk_btn("Refresh", self.refresh)
        self._item_btns = (self.btn_up, self.btn_down, self.btn_next, self.btn_toggle, self.btn_del)
        for b in (*self._item_btns, self.btn_ref):
            b.setEnabled(False)
            row.addWidget(b)
        self.btn_ref.setEnabled(available)
        row.addStretch(1)
        lay.addLayout(row)

        if available:
            self.refresh()

    def _mk_btn(self, text: str, slot: Callable[[], None], danger: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setMinimumHeight(40)
        if danger:
            btn.setObjectName("dangerBtn")
        btn.clicked.connect(slot)
        return btn

    def _run_async(self, fn: Callable[[], Any], on_ok: Callable[[Any], None]) -> None:
        if self._worker and self._worker.isRunning():
            return
        self._worker = AsyncTaskWorker(fn, self)
        self._worker.succeeded.connect(on_ok)
        self._worker.failed.connect(self._on_error)
        self._worker.start()

    def refresh(self, banner_msg: str = "") -> None:
        if not self._available:
            return
        self._post_banner = banner_msg
        if not banner_msg:
            self.lbl_info.setStyleSheet(f"color: {PALETTE['text_secondary']};")
            self.lbl_info.setText("Reading UEFI NVRAM via efibootmgr...")
        self._run_async(read_uefi_entries, self._on_loaded)

    def _on_loaded(self, state: EfiBootState) -> None:
        self._state = state
        self.tree.clear()
        by_id = {e.boot_num: e for e in state.entries}
        ordered: list[EfiBootEntry] = []
        for bid in state.order:
            if bid in by_id:
                ordered.append(by_id.pop(bid))
        ordered.extend(by_id.values())

        for e in ordered:
            tags = ["Active" if e.active else "Disabled"]
            if e.is_current:
                tags.append("Current")
            if e.is_next:
                tags.append("Next")
            item = QTreeWidgetItem([f"Boot{e.boot_num}", e.label, ", ".join(tags), e.path_info])
            item.setData(0, Qt.ItemDataRole.UserRole, e)
            self.tree.addTopLevelItem(item)

        order_txt = ", ".join(state.order) if state.order else "-"
        base = f"Current: Boot{state.current or '-'} · Order: {order_txt}"
        banner = getattr(self, "_post_banner", "")
        self._post_banner = ""
        if banner:
            self.lbl_info.setStyleSheet(f"color: {PALETTE['success']}; font-weight: 700;")
            self.lbl_info.setText(f"{banner} · {base}")
        else:
            self.lbl_info.setText(base)
        self._sync_btn_state()

    def _sync_btn_state(self) -> None:
        has_sel = self._available and self._selected_entry() is not None
        for b in self._item_btns:
            b.setEnabled(has_sel)

    def _selected_entry(self) -> EfiBootEntry | None:
        cur = self.tree.currentItem()
        return cur.data(0, Qt.ItemDataRole.UserRole) if cur is not None else None

    def _shift_order(self, delta: int) -> None:
        entry = self._selected_entry()
        if not entry or not self._state or entry.boot_num not in self._state.order:
            return
        order = list(self._state.order)
        idx = order.index(entry.boot_num)
        nxt = idx + delta
        if nxt < 0 or nxt >= len(order):
            return
        order[idx], order[nxt] = order[nxt], order[idx]
        self._run_async(lambda: set_uefi_boot_order(order), self._on_mutated)

    def _set_next(self) -> None:
        entry = self._selected_entry()
        if entry:
            self._run_async(lambda: set_uefi_next_boot(entry.boot_num), self._on_mutated)

    def _toggle_active(self) -> None:
        entry = self._selected_entry()
        if entry:
            self._run_async(
                lambda: toggle_uefi_entry_active(entry.boot_num, not entry.active), self._on_mutated
            )

    def _delete_entry(self) -> None:
        entry = self._selected_entry()
        if entry and not entry.is_current:
            self._run_async(lambda: delete_uefi_entry(entry.boot_num), self._on_mutated)
        elif entry and entry.is_current:
            self._on_error("Cannot delete the currently booted UEFI entry (BootCurrent).")

    def _on_mutated(self, msg: str) -> None:
        if self._worker is not None:
            self._worker.wait(1000)
        self.refresh(banner_msg=msg)

    def _on_error(self, err: str) -> None:
        self.lbl_info.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        self.lbl_info.setText(err)

    def shutdown_worker(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.wait(2500)
