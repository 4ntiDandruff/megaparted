"""Operation dialogs for Format, Change Label, and Wipe & Initialize Partition Table."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.safety import sanitize_label
from megaparted.ui.dialogs_base import MatteComboBox, MatteDialog
from megaparted.ui.theme import COLORS


class FormatDialog(MatteDialog):
    """Dialog to choose filesystem and optional volume label for formatting."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Format Partisi - {part.name}", parent, width=420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        info = QLabel(
            f"Target: <b style='color:{COLORS['ink']}; font-family:monospace;'>/dev/{part.name}</b>"
            f" ({part.size_human})",
            self,
        )
        layout.addWidget(info)

        layout.addWidget(QLabel("File System:", self))
        self.fs_combo = MatteComboBox(self)
        self.fs_combo.addItems(["fat32", "exfat", "ntfs", "ext4"])
        if part.fstype and part.fstype.lower() in {"fat32", "exfat", "ntfs", "ext4"}:
            self.fs_combo.setCurrentText(part.fstype.lower())
        layout.addWidget(self.fs_combo)

        layout.addWidget(QLabel("Label Volume (kosongkan jika tanpa label):", self))
        self.label_edit = QLineEdit(self)
        self.label_edit.setText(part.label or "DATA")
        layout.addWidget(self.label_edit)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Batal", self)
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Tambah ke Antrean", self)
        btn_ok.setObjectName("primaryBtn")
        btn_ok.clicked.connect(self.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        layout.addLayout(btns)

    def get_data(self) -> dict[str, str]:
        fs = self.fs_combo.currentText()
        clean = sanitize_label(self.label_edit.text().strip(), fs)
        return {"fs_type": fs, "label": clean}


class LabelDialog(MatteDialog):
    """Dialog to rename or clear a partition volume label."""

    def __init__(self, part: PartitionInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Ganti Label - {part.name}", parent, width=400)
        self._fs = (part.fstype or "fat32").lower()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        layout.addWidget(
            QLabel(
                f"Partisi: <b style='color:{COLORS['ink']}; font-family:monospace;'>"
                f"/dev/{part.name}</b> ({self._fs.upper()})",
                self,
            )
        )
        layout.addWidget(QLabel("Label Baru (kosongkan untuk hapus label):", self))
        self.label_edit = QLineEdit(self)
        self.label_edit.setText(part.label or "")
        layout.addWidget(self.label_edit)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Batal", self)
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Tambah ke Antrean", self)
        btn_ok.setObjectName("primaryBtn")
        btn_ok.clicked.connect(self.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        layout.addLayout(btns)

    def get_label(self) -> str:
        return sanitize_label(self.label_edit.text().strip(), self._fs)


class WipeInitDialog(MatteDialog):
    """Dialog to wipe disk signatures and initialize GPT, MBR (msdos), or raw none."""

    OPTIONS: tuple[tuple[str, str], ...] = (
        ("GPT - Modern & Disk > 2 TB (Rekomendasi)", "gpt"),
        ("MBR / DOS - Kompatibilitas Legacy", "msdos"),
        ("Bersihkan Total Tanpa Tabel Partisi (Raw)", "none"),
    )

    def __init__(self, disk: DiskInfo, parent: QWidget | None = None) -> None:
        super().__init__(f"Wipe & Inisialisasi - {disk.name}", parent, width=450)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        warn = QLabel(
            f"Seluruh partisi dan data pada "
            f"<b style='color:{COLORS['danger_ink']}; font-family:monospace;'>/dev/{disk.name}</b>"
            f" ({disk.size_human}) akan dihapus permanen.",
            self,
        )
        warn.setWordWrap(True)
        layout.addWidget(warn)

        layout.addWidget(QLabel("Skema Tabel Partisi Baru:", self))
        self.pt_combo = MatteComboBox(self)
        for text, value in self.OPTIONS:
            self.pt_combo.addItem(text, value)
        layout.addWidget(self.pt_combo)

        self.zero_chk = QCheckBox("Zero-fill 10 MiB awal disk (bersihkan residu bootloader)", self)
        layout.addWidget(self.zero_chk)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Batal", self)
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Tambah ke Antrean", self)
        btn_ok.setObjectName("dangerBtn")
        btn_ok.clicked.connect(self.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        layout.addLayout(btns)

    def get_data(self) -> dict[str, object]:
        return {
            "pttype": str(self.pt_combo.currentData()),
            "zero_fill": self.zero_chk.isChecked(),
        }
