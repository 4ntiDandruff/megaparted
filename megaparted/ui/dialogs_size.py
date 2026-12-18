"""Size-aware dialogs for creating a new partition and safely resizing a partition."""

from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from megaparted.core.models import PartitionInfo, ResizeBounds, format_bytes
from megaparted.core.ops_partition import MIN_CREATE_MB
from megaparted.core.safety import sanitize_label
from megaparted.ui.dialogs_base import MatteComboBox, MatteDialog, SizeSliderRow
from megaparted.ui.theme import COLORS


class CreateDialog(MatteDialog):
    """Dialog to create a new partition in unallocated free space."""

    def __init__(self, free_seg: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__("Buat Partisi Baru", parent, width=450)
        self.free_seg = free_seg
        safe_start = max(1024 * 1024, free_seg.start_b)
        usable_b = (
            max(0, free_seg.end_b - safe_start + 1)
            if free_seg.end_b > free_seg.start_b
            else free_seg.size
        )
        self.max_mb = max(1, usable_b // (1024 * 1024))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        layout.addWidget(
            QLabel(
                f"Ruang Bebas: <b style='color:{COLORS['ink']};'>{free_seg.size_human}</b> "
                f"({self.max_mb:,} MB)",
                self,
            )
        )

        layout.addWidget(QLabel("File System:", self))
        self.fs_combo = MatteComboBox(self)
        self.fs_combo.addItems(["fat32", "exfat", "ntfs", "ext4"])
        self.fs_combo.currentTextChanged.connect(self._on_fs_changed)
        layout.addWidget(self.fs_combo)

        self.size_row = SizeSliderRow("Ukuran Partisi Baru:", 36, self.max_mb, self.max_mb, self)
        layout.addWidget(self.size_row)

        self.lbl_note = QLabel("", self)
        self.lbl_note.setStyleSheet(f"color: {COLORS['danger_ink']}; font-size: 12px;")
        self.lbl_note.setWordWrap(True)
        layout.addWidget(self.lbl_note)

        layout.addWidget(QLabel("Label Partisi (opsional):", self))
        self.label_edit = QLineEdit(self)
        self.label_edit.setText("DATA")
        layout.addWidget(self.label_edit)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Batal", self)
        btn_cancel.clicked.connect(self.reject)
        self.btn_ok = QPushButton("Tambah ke Antrean", self)
        self.btn_ok.setObjectName("primaryBtn")
        self.btn_ok.clicked.connect(self.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(self.btn_ok)
        layout.addLayout(btns)

        self._on_fs_changed(self.fs_combo.currentText())

    def _on_fs_changed(self, fs: str) -> None:
        min_mb = MIN_CREATE_MB.get(fs.lower(), 20)
        if self.max_mb < min_mb:
            self.size_row.set_bounds(min_mb, min_mb, min_mb)
            self.lbl_note.setText(
                f"Ruang bebas ({self.max_mb} MB) kurang dari minimum "
                f"{fs.upper()} ({min_mb} MB)."
            )
            self.btn_ok.setEnabled(False)
        else:
            self.size_row.set_bounds(min_mb, self.max_mb, self.max_mb)
            self.lbl_note.setText("")
            self.btn_ok.setEnabled(True)

    def get_data(self) -> dict[str, object]:
        fs = self.fs_combo.currentText()
        clean = sanitize_label(self.label_edit.text().strip(), fs)
        return {"size_mb": self.size_row.value(), "fs_type": fs, "label": clean}


class ResizeDialog(MatteDialog):
    """Dialog to shrink or expand an EXT2/3/4 or NTFS partition within safe bounds."""

    def __init__(
        self,
        part: PartitionInfo,
        bounds: ResizeBounds,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Resize Partisi - {part.name}", parent, width=460)
        self.bounds = bounds

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        fs_lbl = (bounds.fstype or "raw").upper()
        used_str = (
            format_bytes(bounds.used_bytes)
            if bounds.used_bytes is not None
            else "Tidak terbaca (hanya ekspansi)"
        )
        layout.addWidget(
            QLabel(
                f"Partisi: <b style='color:{COLORS['ink']}; font-family:monospace;'>"
                f"/dev/{part.name}</b> ({part.size_human} - {fs_lbl})",
                self,
            )
        )
        layout.addWidget(
            QLabel(
                f"Data Terpakai: <b style='color:{COLORS['ink']};'>{used_str}</b>  |  "
                f"Rentang Aman: <b style='color:{COLORS['accent_hi']};'>"
                f"{bounds.min_mb:,} - {bounds.max_mb:,} MB</b>",
                self,
            )
        )

        self.size_row = SizeSliderRow(
            "Target Kapasitas Baru:",
            bounds.min_mb,
            bounds.max_mb,
            bounds.curr_mb,
            self,
        )
        self.size_row.valueChanged.connect(self._sync_ok_state)
        layout.addWidget(self.size_row)

        if bounds.reason:
            note = QLabel(bounds.reason, self)
            note.setStyleSheet(f"color: {COLORS['muted_lo']}; font-size: 12px;")
            note.setWordWrap(True)
            layout.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Batal", self)
        btn_cancel.clicked.connect(self.reject)
        self.btn_ok = QPushButton("Tambah ke Antrean", self)
        self.btn_ok.setObjectName("primaryBtn")
        self.btn_ok.clicked.connect(self.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(self.btn_ok)
        layout.addLayout(btns)

        self._sync_ok_state(bounds.curr_mb)

    def _sync_ok_state(self, val: int) -> None:
        can_change = self.bounds.max_mb > self.bounds.min_mb and val != self.bounds.curr_mb
        self.btn_ok.setEnabled(can_change)

    def get_size_mb(self) -> int:
        return self.size_row.value()
