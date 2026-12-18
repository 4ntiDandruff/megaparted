"""AOMEI Royal Blue Matte borderless base dialog, Apply confirmation, and Properties."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import (
    DiskInfo,
    PartitionInfo,
    QueuedOp,
    format_bytes,
    format_int_id,
    format_pttype,
)
from megaparted.ui.icons import render_svg_pixmap
from megaparted.ui.palette import PALETTE


def fmt_int(value: int) -> str:
    """Format integer with dot thousands separator (e.g. 476940 -> '476.940')."""
    return format_int_id(value)


def build_aomei_dialog_header(
    heading: str,
    subtitle: str = "",
    icon_key: str = "disk",
    right_widget: QWidget | None = None,
) -> QFrame:
    """Create the AOMEI v10.10-v11.0 Royal Blue (#2665FF) flat matte dialog header banner."""
    banner = QFrame()
    banner.setObjectName("aomeiDialogBanner")
    banner.setMinimumHeight(74)
    hl = QHBoxLayout(banner)
    hl.setContentsMargins(16, 12, 16, 12)
    hl.setSpacing(12)

    ic = QLabel()
    ic.setPixmap(render_svg_pixmap(icon_key or "disk", "#FFFFFF", 28))
    ic.setFixedSize(34, 34)
    ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
    hl.addWidget(ic)

    vl = QVBoxLayout()
    vl.setContentsMargins(0, 0, 0, 0)
    vl.setSpacing(3)
    h = QLabel(heading)
    h.setStyleSheet("color: #FFFFFF; font-size: 15px; font-weight: 700;")
    vl.addWidget(h)
    sub_lbl: QLabel | None = None
    if subtitle:
        sub_lbl = QLabel(subtitle)
        sub_lbl.setStyleSheet("color: #E2EBFF; font-size: 12px;")
        sub_lbl.setWordWrap(True)
        vl.addWidget(sub_lbl)
    hl.addLayout(vl, 1)
    if right_widget is not None:
        hl.addWidget(right_widget)
    banner.subtitle_label = sub_lbl  # type: ignore[attr-defined]
    return banner


class ThemedDialog(QDialog):
    """Base 100% borderless solid matte AOMEI modal dialog."""

    def __init__(self, title: str, width: int = 480, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.setModal(True)

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(12, 12, 12, 12)
        self._outer.setSpacing(10)

        self._card = QFrame()
        self._card.setObjectName("panelCard")
        self.body = QVBoxLayout(self._card)
        self.body.setContentsMargins(16, 16, 16, 16)
        self.body.setSpacing(12)
        self._outer.addWidget(self._card)
        self.lbl_subtitle: QLabel | None = None

    def add_header(
        self,
        heading: str,
        subtitle: str = "",
        right_widget: QWidget | None = None,
        icon_key: str = "disk",
    ) -> QLabel | None:
        """Add AOMEI Royal Blue top banner header with optional right widget & subtitle."""
        banner = build_aomei_dialog_header(heading, subtitle, icon_key, right_widget)
        self.body.addWidget(banner)
        self.lbl_subtitle = getattr(banner, "subtitle_label", None)
        return self.lbl_subtitle

    def add_footer(
        self, ok_text: str = "OK", cancel_text: str = "Cancel", danger: bool = False
    ) -> QPushButton:
        """Add bottom Cancel / OK action buttons (>=44px height)."""
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        if cancel_text:
            btn_cancel = QPushButton(cancel_text)
            btn_cancel.setMinimumHeight(44)
            btn_cancel.setMinimumWidth(90)
            btn_cancel.clicked.connect(self.reject)
            row.addWidget(btn_cancel)
        btn_ok = QPushButton(ok_text)
        if cancel_text:
            btn_ok.setObjectName("dangerBtn" if danger else "primaryBtn")
        btn_ok.setMinimumHeight(44)
        btn_ok.setMinimumWidth(96)
        btn_ok.clicked.connect(self.accept)
        row.addWidget(btn_ok)
        self.body.addLayout(row)
        return btn_ok

    def _cleanup_before_close(self) -> bool:
        """Override in worker-backed dialogs to cancel/join QThreads on accept/reject/Esc/X."""
        return True

    def done(self, result: int) -> None:
        if not self._cleanup_before_close():
            return
        super().done(result)


class ConfirmApplyDialog(ThemedDialog):
    """Explicit Pending Operations confirmation modal before committing writes to disk."""

    def __init__(self, ops: list[QueuedOp], parent: QWidget | None = None) -> None:
        super().__init__("Pending Operations", width=560, parent=parent)
        self.add_header(
            f"Pending Operations ({len(ops)})",
            "Review all staged disk operations carefully before executing.",
            icon_key="apply",
        )
        warn = QFrame()
        warn.setObjectName("warnBanner")
        wl = QHBoxLayout(warn)
        wl.setContentsMargins(12, 8, 12, 8)
        wtxt = QLabel(
            "Warning: Writing partition changes to physical disks cannot be undone once started."
        )
        wtxt.setStyleSheet(f"color: {PALETTE['danger']}; font-weight: 600;")
        wtxt.setWordWrap(True)
        wl.addWidget(wtxt)
        self.body.addWidget(warn)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMaximumHeight(240)
        host = QWidget()
        vl = QVBoxLayout(host)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(6)
        for idx, op in enumerate(ops, 1):
            item = QLabel(f"{idx}. {op.desc}")
            item.setWordWrap(True)
            item.setStyleSheet(
                f"background-color: {PALETTE['bg_subtle']}; border-radius: 8px; padding: 8px 10px;"
            )
            vl.addWidget(item)
        vl.addStretch(1)
        scroll.setWidget(host)
        self.body.addWidget(scroll)

        est = max(5, len(ops) * 8)
        opt_row = QHBoxLayout()
        self.chk_check_before = QCheckBox("Check partitions before execution")
        self.chk_check_before.setChecked(True)
        lbl_est = QLabel(f"Estimated time: ~{est} sec")
        lbl_est.setObjectName("mutedLabel")
        opt_row.addWidget(self.chk_check_before, 1)
        opt_row.addWidget(lbl_est)
        self.body.addLayout(opt_row)

        self.btn_proceed = self.add_footer("Proceed", "Cancel", danger=True)


class PropertiesDialog(ThemedDialog):
    """Read-only Disk or Partition technical properties viewer (allowed on OS disks)."""

    def __init__(
        self, disk: DiskInfo, part: PartitionInfo | None, parent: QWidget | None = None
    ) -> None:
        title = "Disk Properties" if part is None else "Partition Properties"
        super().__init__(title, width=480, parent=parent)
        if part is None:
            pt = format_pttype(disk.pttype)
            self.add_header(
                f"Disk Properties - /dev/{disk.name}",
                disk.model or "Physical Storage Device",
                icon_key="disk",
            )
            rows = [
                ("Device Path", disk.path),
                ("Capacity", f"{disk.size_human} ({fmt_int(disk.size)} bytes)"),
                ("Partition Table", pt),
                ("Interface", (disk.tran or "Unknown").upper()),
                ("Serial Number", disk.serial or "-"),
                ("OS Protection", "Write-Locked (OS Disk)" if disk.is_system else "Unlocked"),
                ("Partitions", str(sum(1 for s in disk.layout if not s.is_unallocated))),
            ]
        else:
            lbl = f"Label: {part.label} · " if part.label else ""
            hdr_t = (
                "Unallocated Space"
                if part.is_unallocated
                else f"Partition Properties - /dev/{part.name}"
            )
            self.add_header(hdr_t, f"{lbl}On /dev/{disk.name}", icon_key="info")
            used_txt = format_bytes(part.fs_used) if part.fs_used is not None else "Unknown"
            free_txt = (
                format_bytes(max(0, part.size - part.fs_used))
                if part.fs_used is not None
                else "Unknown"
            )
            align_txt = "Aligned (4K)" if part.aligned_4k else "Unaligned (Performance Risk)"
            rows = [
                ("Partition", "Unallocated Space" if part.is_unallocated else f"/dev/{part.name}"),
                ("File System", "Free" if part.is_unallocated else (part.fstype or "RAW").upper()),
                ("Capacity", f"{part.size_human} ({fmt_int(part.size)} bytes)"),
                ("Used / Free", f"{used_txt} / {free_txt}"),
                (
                    "Start Offset",
                    f"{fmt_int(part.start_b)} B ({fmt_int(part.start_b // (1024 * 1024))} MiB)",
                ),
                ("End Offset", f"{fmt_int(part.end_b)} B"),
                ("4K Alignment", align_txt),
                ("Mountpoints", ", ".join(part.mountpoints) if part.mountpoints else "Unmounted"),
                ("Flags", ", ".join(part.flags) if part.flags else "-"),
            ]

        for key, val in rows:
            box = QFrame()
            box.setStyleSheet(
                f"QFrame {{ background-color: {PALETTE['bg_subtle']}; border-radius: 8px; }}"
            )
            hl = QHBoxLayout(box)
            hl.setContentsMargins(10, 7, 10, 7)
            k_lbl = QLabel(key)
            k_lbl.setObjectName("mutedLabel")
            v_lbl = QLabel(val)
            v_lbl.setStyleSheet("font-weight: 600;")
            v_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            v_lbl.setWordWrap(True)
            hl.addWidget(k_lbl, 1)
            hl.addWidget(v_lbl, 2)
            self.body.addWidget(box)

        self.add_footer("Close", "")


class MetricCard(QFrame):
    """Solid matte 2-layer telemetry card (12px muted caption + 16px bold value)."""

    def __init__(self, caption: str, value: str = "-", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(4)
        self.lbl_cap = QLabel(caption)
        self.lbl_cap.setObjectName("mutedLabel")
        self.lbl_val = QLabel(value)
        self.lbl_val.setStyleSheet("font-size: 16px; font-weight: 700;")
        lay.addWidget(self.lbl_cap)
        lay.addWidget(self.lbl_val)
        self.set_value(value)

    def set_value(
        self, text: str, bg: str | None = None, fg: str | None = None
    ) -> None:
        """Update card readout text and optional semantic tint background/foreground."""
        bg_c = bg or PALETTE["bg_subtle"]
        fg_c = fg or PALETTE["text_primary"]
        self.setStyleSheet(f"MetricCard {{ background-color: {bg_c}; border-radius: 10px; }}")
        self.lbl_val.setText(text)
        self.lbl_val.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {fg_c};")
