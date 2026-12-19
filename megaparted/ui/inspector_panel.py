"""Inline right-sidebar Properties & S.M.A.R.T. Inspector matching AOMEI v10.10-v11.0."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import (
    DiskInfo,
    PartitionInfo,
    format_bytes,
    format_int_id,
    format_pttype,
    format_temp,
)
from megaparted.ui.icons import icon_size, make_icon
from megaparted.ui.palette import PALETTE


class InlineInspectorPanel(QWidget):
    """Right-sidebar inline Properties & S.M.A.R.T. Health card with Back & Copy actions."""

    backRequested = pyqtSignal()
    smartDetailsRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._specs_lines: list[str] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Header row: <- Back | Title | Copy clipboard
        hdr = QFrame()
        hdr.setObjectName("targetCard")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(6, 6, 6, 6)
        hl.setSpacing(6)

        self.btn_back = QToolButton()
        self.btn_back.setIcon(make_icon("back", PALETTE["text_primary"], 16))
        self.btn_back.setIconSize(icon_size(16))
        self.btn_back.setFixedSize(32, 32)
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setToolTip("Back to Operations")
        self.btn_back.clicked.connect(self.backRequested.emit)
        hl.addWidget(self.btn_back)

        self.lbl_title = QLabel("Properties")
        self.lbl_title.setStyleSheet("font-size: 13px; font-weight: 700;")
        hl.addWidget(self.lbl_title, 1)

        self.btn_copy = QToolButton()
        self.btn_copy.setIcon(make_icon("copy", PALETTE["accent"], 16))
        self.btn_copy.setIconSize(icon_size(16))
        self.btn_copy.setFixedSize(32, 32)
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.setToolTip("Copy specifications to clipboard")
        self.btn_copy.clicked.connect(self._copy_specs)
        hl.addWidget(self.btn_copy)
        root.addWidget(hdr)

        self.lbl_copied = QLabel("Copied to clipboard")
        self.lbl_copied.setStyleSheet(
            f"background-color: {PALETTE['success_soft']}; color: {PALETTE['success']};"
            "border-radius: 6px; padding: 4px 8px; font-size: 12px; font-weight: 600;"
        )
        self.lbl_copied.hide()
        root.addWidget(self.lbl_copied)
        self._copy_timer = QTimer(self)
        self._copy_timer.setSingleShot(True)
        self._copy_timer.timeout.connect(self.lbl_copied.hide)

        # Scrollable key-value rows
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        self._rows_lay = QVBoxLayout(host)
        self._rows_lay.setContentsMargins(0, 0, 0, 0)
        self._rows_lay.setSpacing(4)
        self._rows_lay.addStretch(1)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        # Bottom S.M.A.R.T. Health Card (visible in Disk mode)
        self.smart_card = QFrame()
        self.smart_card.setObjectName("targetCard")
        sc = QVBoxLayout(self.smart_card)
        sc.setContentsMargins(10, 10, 10, 10)
        sc.setSpacing(6)
        sc_top = QHBoxLayout()
        sc_lbl = QLabel("DISK HEALTH (S.M.A.R.T.)")
        sc_lbl.setObjectName("sectionEyebrow")
        self.lbl_smart_status = QLabel("Good")
        self.lbl_smart_status.setStyleSheet(
            f"color: {PALETTE['success']}; font-weight: 700; font-size: 12px;"
        )
        sc_top.addWidget(sc_lbl, 1)
        sc_top.addWidget(self.lbl_smart_status)
        sc.addLayout(sc_top)

        self.lbl_smart_meta = QLabel("Inspect live temperature, wear & attributes")
        self.lbl_smart_meta.setObjectName("mutedLabel")
        self.lbl_smart_meta.setWordWrap(True)
        sc.addWidget(self.lbl_smart_meta)

        self.btn_smart_details = QPushButton("View S.M.A.R.T. Details")
        self.btn_smart_details.setObjectName("sidebarPropBtn")
        self.btn_smart_details.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_smart_details.clicked.connect(self.smartDetailsRequested.emit)
        sc.addWidget(self.btn_smart_details)
        self.smart_card.hide()
        root.addWidget(self.smart_card)

    def _clear_rows(self) -> None:
        while self._rows_lay.count() > 1:
            item = self._rows_lay.takeAt(0)
            if item and (w := item.widget()):
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _populate(self, title: str, rows: list[tuple[str, str]]) -> None:
        self.lbl_title.setText(title)
        self._clear_rows()
        self._specs_lines = [f"{title}"] + [f"{k}: {v}" for k, v in rows]
        for key, val in rows:
            box = QFrame()
            box.setStyleSheet(
                f"QFrame {{ background-color: {PALETTE['bg_subtle']}; border-radius: 6px; }}"
            )
            vl = QVBoxLayout(box)
            vl.setContentsMargins(8, 5, 8, 5)
            vl.setSpacing(1)
            k_lbl = QLabel(key)
            k_lbl.setObjectName("mutedLabel")
            v_lbl = QLabel(val)
            v_lbl.setStyleSheet("font-size: 12px; font-weight: 600;")
            v_lbl.setWordWrap(True)
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            vl.addWidget(k_lbl)
            vl.addWidget(v_lbl)
            self._rows_lay.insertWidget(self._rows_lay.count() - 1, box)

    def show_partition(self, disk: DiskInfo, part: PartitionInfo) -> None:
        """Render Partition or Unallocated Space specs inline."""
        self.smart_card.hide()
        is_u = part.is_unallocated
        title = "Unallocated Properties" if is_u else "Partition Properties"
        used = format_bytes(part.fs_used) if part.fs_used is not None else "Unknown"
        free = (
            format_bytes(max(0, part.size - part.fs_used))
            if part.fs_used is not None else "Unknown"
        )
        pct = ""
        if part.fs_used is not None and part.size > 0:
            pct = f" ({round((part.fs_used / part.size) * 100)}% used)"
        start_sec = part.start_b // 512
        end_sec = part.end_b // 512
        total_sec = max(0, part.size // 512)
        rows = [
            ("Device", "Unallocated Space" if is_u else f"/dev/{part.name}"),
            ("Parent Disk", f"/dev/{disk.name} ({disk.model or 'Storage'})"),
            ("Label", part.label or "-"),
            ("File System", "Unallocated" if is_u else (part.fstype or "RAW").upper()),
            ("Capacity", f"{part.size_human} ({format_int_id(part.size)} B)"),
            ("Used / Free", f"{used} / {free}{pct}"),
            (
                "Start Sector",
                f"{format_int_id(start_sec)} ({format_int_id(part.start_b // 1048576)} MiB)",
            ),
            ("End Sector", format_int_id(end_sec)),
            ("Total Sectors", format_int_id(total_sec)),
            ("4K Alignment", "Aligned (4K)" if part.aligned_4k else "Unaligned"),
            ("Mountpoints", ", ".join(part.mountpoints) if part.mountpoints else "Unmounted"),
            ("Flags", ", ".join(part.flags) if part.flags else "-"),
        ]
        self._populate(title, rows)

    def show_disk(
        self, disk: DiskInfo, smart_summary: str | None = None, temp_unit: str = "C"
    ) -> None:
        """Render Disk hardware specifications + S.M.A.R.T. Health summary card inline."""
        bus = getattr(disk, "bus_type", "") or (disk.tran or "Unknown").upper()
        fw = getattr(disk, "firmware", "") or "-"
        temp_c = getattr(disk, "temp_c", None)
        poh = getattr(disk, "power_on_hours", None)
        poc = getattr(disk, "power_on_count", None)
        temp_txt = format_temp(temp_c, temp_unit)
        rows = [
            ("Device Path", disk.path),
            ("Model", disk.model or "Physical Storage Device"),
            ("Capacity", f"{disk.size_human} ({format_int_id(disk.size)} B)"),
            ("Partition Table", format_pttype(disk.pttype)),
            ("Bus / Interface", str(bus)),
            ("Serial Number", disk.serial or "-"),
            ("Firmware", str(fw)),
            ("Temperature", temp_txt),
            ("Partitions", str(sum(1 for s in disk.layout if not s.is_unallocated))),
            ("OS Protection", "Write-Locked (OS Disk)" if disk.is_system else "Unlocked"),
        ]
        if isinstance(poh, int):
            rows.append(("Power-On Hours", f"{format_int_id(poh)} hrs"))
        if isinstance(poc, int):
            rows.append(("Power-On Count", format_int_id(poc)))
        self._populate("Disk Properties", rows)

        hot = isinstance(temp_c, int) and temp_c >= 55
        status = smart_summary or ("Caution" if hot else "Good")
        col = PALETTE["success"]
        if status.lower() in {"bad", "failed"}:
            col = PALETTE["danger"]
        elif status.lower() in {"caution", "warning"}:
            col = PALETTE["warning"]
        self.lbl_smart_status.setText(status)
        self.lbl_smart_status.setStyleSheet(f"color: {col}; font-weight: 700; font-size: 12px;")
        self.lbl_smart_meta.setText(
            f"Temperature: {temp_txt} · Click below for full S.M.A.R.T. attributes."
        )
        self.smart_card.show()

    def get_specs_text(self) -> str:
        """Return plain-text formatted specifications for clipboard export."""
        return "\n".join(self._specs_lines)

    def _copy_specs(self) -> None:
        if cb := QApplication.clipboard():
            cb.setText(self.get_specs_text())
        self.lbl_copied.show()
        self._copy_timer.start(2200)
