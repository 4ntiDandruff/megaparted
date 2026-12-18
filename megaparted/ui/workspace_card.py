"""Right-hand Single Drive Focus workspace panel (drive header + partition card)."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, PartitionInfo
from megaparted.core.scanner import SUPPORTED_LABEL_FS, SUPPORTED_RESIZE_FS
from megaparted.ui.icons import render_svg_icon, render_svg_pixmap
from megaparted.ui.partition_bar import PartitionBarWidget
from megaparted.ui.theme import COLORS


class DriveWorkspacePanel(QWidget):
    """Consolidated drive header, visual partition bar, action bar, and property details."""

    partitionSelected = pyqtSignal(object)
    formatRequested = pyqtSignal()
    createRequested = pyqtSignal()
    resizeRequested = pyqtSignal()
    labelRequested = pyqtSignal()
    deleteRequested = pyqtSignal()
    wipeRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._disk: DiskInfo | None = None
        self._part: PartitionInfo | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        rl = QVBoxLayout(self)
        rl.setContentsMargins(8, 0, 0, 0)
        rl.setSpacing(16)

        self.card_header = QFrame(self)
        self.card_header.setProperty("class", "matteCard")
        dh = QHBoxLayout(self.card_header)
        dh.setContentsMargins(20, 18, 20, 18)
        dh.setSpacing(16)

        self.lbl_drive_icon = QLabel(self.card_header)
        self.lbl_drive_icon.setFixedSize(36, 36)
        dh.addWidget(self.lbl_drive_icon)

        info_v = QVBoxLayout()
        info_v.setSpacing(4)
        self.lbl_drive_name = QLabel("Memuat drive fisik...", self.card_header)
        self.lbl_drive_name.setStyleSheet(
            f"font-size: 19px; font-weight: 700; color: {COLORS['ink']};"
        )
        self.lbl_drive_meta = QLabel("-", self.card_header)
        self.lbl_drive_meta.setStyleSheet(
            f"font-size: 12px; color: {COLORS['muted']}; font-family: monospace;"
        )
        info_v.addWidget(self.lbl_drive_name)
        info_v.addWidget(self.lbl_drive_meta)
        dh.addLayout(info_v, 1)

        self.btn_wipe_disk = QPushButton(" Wipe && Inisialisasi", self.card_header)
        self.btn_wipe_disk.setObjectName("dangerBtn")
        self.btn_wipe_disk.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_wipe_disk.clicked.connect(self.wipeRequested.emit)
        dh.addWidget(self.btn_wipe_disk)
        rl.addWidget(self.card_header)

        self.card_workspace = QFrame(self)
        self.card_workspace.setProperty("class", "matteCard")
        ws = QVBoxLayout(self.card_workspace)
        ws.setContentsMargins(20, 20, 20, 20)
        ws.setSpacing(18)

        eyebrow = (
            f"font-size: 12px; font-weight: 700; color: {COLORS['muted_lo']}; "
            "letter-spacing: 1px;"
        )
        sec = QHBoxLayout()
        lbl_sec = QLabel("PARTISI & VOLUME", self.card_workspace)
        lbl_sec.setStyleSheet(eyebrow)
        self.lbl_part_count = QLabel("0 Sektor", self.card_workspace)
        self.lbl_part_count.setStyleSheet(
            f"font-size: 12px; color: {COLORS['muted']}; font-weight: 600;"
        )
        sec.addWidget(lbl_sec)
        sec.addStretch()
        sec.addWidget(self.lbl_part_count)
        ws.addLayout(sec)

        self.part_bar = PartitionBarWidget(self.card_workspace)
        self.part_bar.partitionSelected.connect(self._on_bar_selected)
        ws.addWidget(self.part_bar)

        act = QHBoxLayout()
        act.setSpacing(10)
        self.btn_format = self._make_btn(" Format", "format", self.formatRequested.emit)
        self.btn_create = self._make_btn(" Partisi Baru", "plus", self.createRequested.emit)
        self.btn_resize = self._make_btn(" Resize", "resize", self.resizeRequested.emit)
        self.btn_label = self._make_btn(" Ganti Label", "tag", self.labelRequested.emit)
        self.btn_delete = QPushButton(" Hapus", self.card_workspace)
        self.btn_delete.setObjectName("dangerBtn")
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.clicked.connect(self.deleteRequested.emit)
        btns = (self.btn_format, self.btn_create, self.btn_resize, self.btn_label, self.btn_delete)
        for btn in btns:
            act.addWidget(btn)
        act.addStretch()
        ws.addLayout(act)

        lbl_prop = QLabel("DETAIL PARTISI", self.card_workspace)
        lbl_prop.setStyleSheet(eyebrow)
        ws.addWidget(lbl_prop)

        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(12)
        self.val_name = self._add_prop(grid, 0, 0, "Perangkat", mono=True)
        self.val_fs = self._add_prop(grid, 1, 0, "File System", accent=True)
        self.val_size = self._add_prop(grid, 2, 0, "Kapasitas", mono=True)
        self.val_label = self._add_prop(grid, 0, 2, "Label Volume")
        self.val_mount = self._add_prop(grid, 1, 2, "Mount Point", mono=True)
        self.val_status = self._add_prop(grid, 2, 2, "Status")
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        ws.addLayout(grid)

        rl.addWidget(self.card_workspace)
        rl.addStretch()

    def _make_btn(self, text: str, icon: str, slot) -> QPushButton:
        btn = QPushButton(text, self.card_workspace)
        btn.setProperty("class", "actionBtn")
        btn.setIcon(render_svg_icon(icon, COLORS["ink"], 16))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(slot)
        return btn

    def _add_prop(
        self, grid: QGridLayout, row: int, col: int, key: str,
        mono: bool = False, accent: bool = False,
    ) -> QLabel:
        k = QLabel(key, self.card_workspace)
        k.setStyleSheet(f"color: {COLORS['muted_lo']}; font-size: 13px;")
        v = QLabel("-", self.card_workspace)
        color = COLORS["accent_hi"] if accent else COLORS["ink"]
        ff = "font-family: monospace;" if mono else ""
        v.setStyleSheet(f"color: {color}; font-size: 13px; font-weight: 600; {ff}")
        grid.addWidget(k, row, col)
        grid.addWidget(v, row, col + 1)
        return v

    def _on_bar_selected(self, part: PartitionInfo) -> None:
        self.show_partition(part)
        self.partitionSelected.emit(part)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        if self._disk is not None:
            self.show_disk(self._disk, prefer_part=self._part.name if self._part else None)

    def show_disk(
        self, disk: DiskInfo | None, prefer_part: str | None = None
    ) -> PartitionInfo | None:
        self._disk = disk
        if disk is None:
            self.lbl_drive_name.setText("Tidak ada drive fisik")
            self.lbl_drive_meta.setText("-")
            self.btn_wipe_disk.setEnabled(False)
            self.part_bar.set_layout([], is_uninitialized=False)
            self.show_partition(None)
            return None

        icon_name = "shield" if disk.is_system else ("usb" if disk.is_usb else "disk")
        icon_col = (
            COLORS["danger_ink"] if disk.is_system
            else (COLORS["accent_hi"] if disk.is_usb else COLORS["muted"])
        )
        self.lbl_drive_icon.setPixmap(render_svg_pixmap(icon_name, icon_col, 32))
        self.lbl_drive_name.setText(f"{disk.model or 'Storage Fisik'} ({disk.size_human})")
        pt = disk.pttype.upper() if disk.pttype else "BELUM DIINISIALISASI"
        kind = "Disk Sistem OS" if disk.is_system else ("USB" if disk.is_usb else "Internal")
        self.lbl_drive_meta.setText(f"{disk.path}  -  {pt}  -  {kind}")

        can_wipe = (not disk.is_system) and (not self._busy)
        self.btn_wipe_disk.setEnabled(can_wipe)
        w_col = COLORS["danger_ink"] if can_wipe else COLORS["disabled_ink"]
        self.btn_wipe_disk.setIcon(render_svg_icon("wipe", w_col, 16))
        self.btn_wipe_disk.setToolTip(
            "Disk sistem operasi dilindungi"
            if disk.is_system
            else "Hapus total dan inisialisasi ulang tabel partisi (GPT/MBR)"
        )

        is_uninit = disk.pttype is None
        chosen = next((p for p in disk.layout if p.name == prefer_part), None)
        if chosen is None and disk.layout:
            chosen = disk.layout[0]
        self.part_bar.set_layout(disk.layout, selected=chosen, is_uninitialized=is_uninit)
        self.lbl_part_count.setText(
            "Belum Terinisialisasi" if is_uninit else f"{len(disk.layout)} Sektor Fisik"
        )
        self.show_partition(chosen)
        return chosen

    def show_partition(self, part: PartitionInfo | None) -> None:
        self._part = part
        self.part_bar.select_partition(part)
        disk = self._disk
        if disk is None or part is None:
            for lbl in (self.val_name, self.val_fs, self.val_size, self.val_label, self.val_mount):
                lbl.setText("-")
            if disk is not None and disk.pttype is None:
                c_hi = COLORS["accent_hi"]
                self.val_status.setText(f"<span style='color:{c_hi};'>Perlu Inisialisasi</span>")
                reason = "Inisialisasi tabel partisi (GPT/MBR) lewat Wipe & Inisialisasi"
            else:
                self.val_status.setText("-")
                reason = "Pilih partisi pada bar visual"
            self._set_actions(reason=reason)
            return

        is_sys = disk.is_system or part.is_system
        fs_lower = (part.fstype or "").lower()
        fs_disp = "FREE SPACE" if part.is_unallocated else (fs_lower.upper() or "RAW")
        self.val_name.setText("Unallocated" if part.is_unallocated else f"/dev/{part.name}")
        self.val_fs.setText(fs_disp)
        self.val_size.setText(part.size_human)
        self.val_label.setText(part.label or "-")
        mnt = ", ".join(part.mountpoints) if part.mountpoints else "Tidak Ter-mount"
        self.val_mount.setText(mnt)

        if is_sys:
            c_err = COLORS["danger_ink"]
            self.val_status.setText(f"<span style='color:{c_err};'>Dilindungi (Sistem OS)</span>")
            self._set_actions(reason="Partisi pada disk sistem OS dilindungi")
        elif part.is_unallocated:
            c_hi = COLORS["accent_hi"]
            self.val_status.setText(f"<span style='color:{c_hi};'>Ruang Kosong Siap Dibuat</span>")
            self._set_actions(create=True, reason="Pilih partisi terformat untuk aksi ini")
        else:
            can_resize = fs_lower in SUPPORTED_RESIZE_FS
            can_label = fs_lower in SUPPORTED_LABEL_FS
            c_ok = COLORS["success"]
            self.val_status.setText(f"<span style='color:{c_ok};'>Siap Dikelola</span>")
            self._set_actions(
                fmt=True, resize=can_resize, label=can_label, delete=True,
                resize_reason="" if can_resize else f"Resize hanya EXT2/3/4 & NTFS ({fs_disp})",
                label_reason="" if can_label else f"Ganti label belum didukung untuk {fs_disp}",
            )

    def _set_actions(
        self, fmt: bool = False, create: bool = False, resize: bool = False,
        label: bool = False, delete: bool = False,
        reason: str = "", resize_reason: str = "", label_reason: str = "",
    ) -> None:
        lock = not self._busy
        states = [
            (self.btn_format, fmt and lock, "format", "Format ulang partisi", reason),
            (self.btn_create, create and lock, "plus", "Buat partisi baru", reason),
            (self.btn_resize, resize and lock, "resize", "Ubah kapasitas", resize_reason or reason),
            (self.btn_label, label and lock, "tag", "Ganti label volume", label_reason or reason),
            (self.btn_delete, delete and lock, "trash", "Hapus partisi", reason),
        ]
        for btn, enabled, icon, ok_tip, fail_tip in states:
            btn.setEnabled(enabled)
            color = (
                (COLORS["danger_ink"] if btn is self.btn_delete else COLORS["ink"])
                if enabled else COLORS["disabled_ink"]
            )
            btn.setIcon(render_svg_icon(icon, color, 16))
            btn.setToolTip(ok_tip if enabled else (fail_tip or "Aksi tidak tersedia"))
