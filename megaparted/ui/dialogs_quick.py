"""AOMEI Quick Partition dialog (1-9 partitions, keys 1..9, lock/unlock, presets & live preview)."""

from __future__ import annotations

from PyQt6.QtCore import QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QKeyEvent, QPainter, QPainterPath, QPaintEvent
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, QueuedOp, format_int_id
from megaparted.core.ops_quick import (
    MIB,
    MIN_PART_MB,
    QuickPartitionItem,
    QuickPartitionSpec,
    distribute_quick_sizes,
    plan_quick_partition_ops,
)
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE, fs_stripe_color

_FS_LIST = ["ext4", "ntfs", "fat32", "exfat", "btrfs"]


class QuickPreviewStrip(QWidget):
    """Live horizontal preview layout bar at the bottom of Quick Partition."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[QuickPartitionItem] = []
        self.setFixedHeight(52)

    def set_items(self, items: list[QuickPartitionItem]) -> None:
        self._items = list(items)
        self.update()

    def paintEvent(self, event: QPaintEvent | None) -> None:
        _ = event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(self.rect(), QColor(PALETTE["bg_subtle"]))
        if not self._items:
            p.end()
            return
        total = max(1, sum(max(1, i.size_mb) for i in self._items))
        w = max(1, self.width() - 12)
        x = 6
        for it in self._items:
            sw = max(28, round((it.size_mb / total) * w))
            rect = QRect(x, 6, min(sw, max(12, self.width() - 6 - x)), self.height() - 12)
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), 5.0, 5.0)
            p.fillPath(path, QColor(PALETTE["bg_panel"]))
            col = fs_stripe_color(it.fs_type, False, False)
            p.fillRect(QRect(rect.x() + 4, rect.y() + 4, max(4, rect.width() - 8), 5), QColor(col))
            p.setPen(QColor(PALETTE["text_primary"]))
            lbl = it.label or f"P{it.index}"
            p.drawText(
                QRect(rect.x() + 4, rect.y() + 12, max(6, rect.width() - 8), 24),
                Qt.AlignmentFlag.AlignCenter,
                f"{lbl} ({format_int_id(it.size_mb)} MB)",
            )
            p.setPen(Qt.PenStyle.NoPen)
            x += rect.width() + 4
        p.end()


class QuickPartitionDialog(ThemedDialog):
    """AOMEI Quick Partition dialog with 1-9 number keys, GPT/MBR, lock/unlock & presets."""

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__("Quick Partition", width=660, parent=parent)
        self._disk = disk
        self._usable_mb = max(MIN_PART_MB, (disk.size // MIB) - 2)
        self._items: list[QuickPartitionItem] = []
        self._row_widgets: list[tuple[QSpinBox, QComboBox, QLineEdit, QPushButton]] = []
        self._count_btns: dict[int, QPushButton] = {}

        self.add_header(
            f"Quick Partition - /dev/{disk.name}",
            f"{disk.model or 'Storage'} ({disk.size_human}) · Press keys 1-9 to pick count.",
            icon_key="quick",
        )

        # Partition count selector 1..9
        cnt_row = QHBoxLayout()
        cnt_row.addWidget(QLabel("Partitions:"))
        for n in range(1, 10):
            b = QPushButton(str(n))
            b.setFixedSize(36, 34)
            b.clicked.connect(lambda _c=False, k=n: self.set_partition_count(k))
            self._count_btns[n] = b
            cnt_row.addWidget(b)
        cnt_row.addStretch(1)
        self.body.addLayout(cnt_row)

        # Disk Table, Alignment & Presets bar
        opt_row = QHBoxLayout()
        opt_row.addWidget(QLabel("Table:"))
        self.combo_pt = QComboBox()
        self.combo_pt.addItem("GPT (1-9 partitions)", "gpt")
        self.combo_pt.addItem("MBR (max 4 primary)", "msdos")
        self.combo_pt.currentIndexChanged.connect(self._on_pt_changed)
        opt_row.addWidget(self.combo_pt)

        opt_row.addWidget(QLabel("Preset:"))
        self.combo_preset = QComboBox()
        self.combo_preset.addItems(["Equal Split", "OS + Data (2)", "OS + Data + Backup (3)"])
        self.combo_preset.currentIndexChanged.connect(self._apply_preset)
        opt_row.addWidget(self.combo_preset)

        self.chk_align = QCheckBox("Align 4K (2048s)")
        self.chk_align.setChecked(True)
        opt_row.addWidget(self.chk_align)
        self.body.addLayout(opt_row)

        # Dynamic per-partition rows
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(180)
        scroll.setMaximumHeight(240)
        host = QWidget()
        self._rows_lay = QVBoxLayout(host)
        self._rows_lay.setContentsMargins(0, 0, 0, 0)
        self._rows_lay.setSpacing(6)
        self._rows_lay.addStretch(1)
        scroll.setWidget(host)
        self.body.addWidget(scroll)

        self.preview = QuickPreviewStrip()
        self.body.addWidget(self.preview)

        self.add_footer("Start Partitioning", "Cancel", danger=True)
        self.set_partition_count(2)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is not None and Qt.Key.Key_1 <= event.key() <= Qt.Key.Key_9:
            num = int(event.key() - Qt.Key.Key_0)
            self.set_partition_count(num)
            return
        super().keyPressEvent(event)

    def _on_pt_changed(self) -> None:
        pt = str(self.combo_pt.currentData())
        max_n = 4 if pt == "msdos" else 9
        for n, b in self._count_btns.items():
            b.setEnabled(n <= max_n)
        if len(self._items) > max_n:
            self.set_partition_count(max_n)

    def _apply_preset(self, idx: int) -> None:
        if idx == 1:
            self._items = distribute_quick_sizes(
                self._usable_mb,
                [
                    QuickPartitionItem(
                        1, max(MIN_PART_MB, self._usable_mb // 3), "ext4", "SYS", True
                    ),
                    QuickPartitionItem(2, MIN_PART_MB, "ext4", "DATA", False),
                ],
            )
            self._rebuild_rows()
        elif idx == 2:
            self._items = distribute_quick_sizes(
                self._usable_mb,
                [
                    QuickPartitionItem(
                        1, max(MIN_PART_MB, self._usable_mb // 4), "ext4", "SYS", True
                    ),
                    QuickPartitionItem(2, MIN_PART_MB, "ext4", "DATA", False),
                    QuickPartitionItem(3, MIN_PART_MB, "ntfs", "BACKUP", False),
                ],
            )
            self._rebuild_rows()
        else:
            self.set_partition_count(len(self._items) or 2)

    def set_partition_count(self, count: int) -> None:
        """Select 1..9 partitions and distribute usable space evenly."""
        pt = str(self.combo_pt.currentData())
        max_n = 4 if pt == "msdos" else 9
        n = max(1, min(max_n, count))
        raw = [
            QuickPartitionItem(i, MIN_PART_MB, "ext4", f"PART{i}", False)
            for i in range(1, n + 1)
        ]
        self._items = distribute_quick_sizes(self._usable_mb, raw)
        for k, btn in self._count_btns.items():
            btn.setObjectName("primaryBtn" if k == n else "")
            if st := btn.style():
                st.unpolish(btn)
                st.polish(btn)
        self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        while self._rows_lay.count() > 1:
            it = self._rows_lay.takeAt(0)
            if it and (w := it.widget()):
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._row_widgets.clear()
        for idx, item in enumerate(self._items):
            row = QFrame()
            row.setObjectName("targetCard")
            hl = QHBoxLayout(row)
            hl.setContentsMargins(8, 5, 8, 5)
            hl.setSpacing(6)
            hl.addWidget(QLabel(f"#{item.index}"))

            spin = QSpinBox()
            spin.setRange(MIN_PART_MB, self._usable_mb)
            spin.setSuffix(" MB")
            spin.setValue(item.size_mb)
            spin.valueChanged.connect(lambda v, i=idx: self._on_size_edited(i, v))
            hl.addWidget(spin, 2)

            cmb = QComboBox()
            cmb.addItems(_FS_LIST)
            cmb.setCurrentText(item.fs_type)
            cmb.currentTextChanged.connect(lambda s, i=idx: self._on_fs_edited(i, s))
            hl.addWidget(cmb, 1)

            edt = QLineEdit(item.label)
            edt.setPlaceholderText("Label")
            edt.textChanged.connect(lambda s, i=idx: self._on_label_edited(i, s))
            hl.addWidget(edt, 2)

            btn_lock = QPushButton("Locked" if item.locked else "Auto")
            btn_lock.setFixedWidth(68)
            btn_lock.clicked.connect(lambda _c=False, i=idx: self._toggle_lock(i))
            hl.addWidget(btn_lock)
            self._rows_lay.insertWidget(self._rows_lay.count() - 1, row)
            self._row_widgets.append((spin, cmb, edt, btn_lock))
        self.preview.set_items(self._items)

    def _on_size_edited(self, idx: int, val: int) -> None:
        if 0 <= idx < len(self._items):
            self._items[idx].size_mb = val
            self._items[idx].locked = True
            self._items = distribute_quick_sizes(self._usable_mb, self._items)
            for item, (spin, _cmb, _edt, btn_lock) in zip(
                self._items, self._row_widgets, strict=False
            ):
                spin.blockSignals(True)
                spin.setValue(item.size_mb)
                spin.blockSignals(False)
                btn_lock.setText("Locked" if item.locked else "Auto")
            self.preview.set_items(self._items)

    def _on_fs_edited(self, idx: int, fs: str) -> None:
        if 0 <= idx < len(self._items):
            self._items[idx].fs_type = fs
            self.preview.set_items(self._items)

    def _on_label_edited(self, idx: int, lbl: str) -> None:
        if 0 <= idx < len(self._items):
            self._items[idx].label = lbl.strip()
            self.preview.set_items(self._items)

    def _toggle_lock(self, idx: int) -> None:
        if 0 <= idx < len(self._items):
            self._items[idx].locked = not self._items[idx].locked
            self._items = distribute_quick_sizes(self._usable_mb, self._items)
            self._rebuild_rows()

    def current_items(self) -> list[QuickPartitionItem]:
        return list(self._items)

    def planned_ops(self) -> list[QueuedOp]:
        spec = QuickPartitionSpec(
            pttype=str(self.combo_pt.currentData()),
            align_4k=self.chk_align.isChecked(),
            items=list(self._items),
        )
        return plan_quick_partition_ops(self._disk, spec)
