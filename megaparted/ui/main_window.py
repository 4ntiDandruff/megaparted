"""Single Drive Focus main window coordinator for MegaParted v0.2.0."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from megaparted import __version__
from megaparted.core.errors import ERR_PRIVILEGE_REQUIRED, DiskEngineError
from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp
from megaparted.core.queue_validator import validate_enqueue
from megaparted.ui.drive_delegate import DriveItemDelegate
from megaparted.ui.icons import render_svg_icon
from megaparted.ui.op_prompts import (
    build_delete_op,
    prompt_create_op,
    prompt_format_op,
    prompt_label_op,
    prompt_resize_op,
    prompt_wipe_init_op,
)
from megaparted.ui.theme import COLORS, build_app_qss
from megaparted.ui.workspace_card import DriveWorkspacePanel


class MainWindow(QMainWindow):
    """Primary desktop window coordinating sidebar drives, workspace panel, and queue ops."""

    def __init__(self, auto_scan: bool = True) -> None:
        super().__init__()
        self.setWindowTitle(f"MegaParted v{__version__} - Partition Assistant")
        self.resize(1160, 740)
        self.setMinimumSize(980, 640)

        self.disks: list[DiskInfo] = []
        self.selected_disk: DiskInfo | None = None
        self.selected_part: PartitionInfo | None = None
        self.pending_ops: list[QueuedOp] = []
        self._busy = False

        self.setStyleSheet(build_app_qss())
        self._init_layout()
        if auto_scan:
            self.request_scan()

    def _init_layout(self) -> None:
        root = QWidget(self)
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)

        self.privilege_banner = QFrame(root)
        self.privilege_banner.setObjectName("privilegeBanner")
        pb_l = QHBoxLayout(self.privilege_banner)
        pb_l.setContentsMargins(16, 10, 16, 10)
        self.lbl_banner = QLabel("", self.privilege_banner)
        self.lbl_banner.setWordWrap(True)
        pb_l.addWidget(self.lbl_banner)
        self.privilege_banner.hide()
        outer.addWidget(self.privilege_banner)

        splitter = QSplitter(Qt.Orientation.Horizontal, root)
        splitter.setChildrenCollapsible(False)
        outer.addWidget(splitter, 1)

        sidebar = QWidget(splitter)
        sidebar.setMinimumWidth(290)
        sidebar.setMaximumWidth(360)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(0, 0, 8, 0)
        sb.setSpacing(12)

        brand = QHBoxLayout()
        lbl_app = QLabel("MegaParted", sidebar)
        lbl_app.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {COLORS['ink']};")
        self.btn_refresh = QPushButton(sidebar)
        self.btn_refresh.setObjectName("iconBtn")
        self.btn_refresh.setIcon(render_svg_icon("refresh", COLORS["ink"], 18))
        self.btn_refresh.setToolTip("Pindai ulang daftar drive fisik")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.request_scan)
        brand.addWidget(lbl_app)
        brand.addStretch()
        brand.addWidget(self.btn_refresh)
        sb.addLayout(brand)

        lbl_drv = QLabel("STORAGE FISIK", sidebar)
        lbl_drv.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {COLORS['muted_lo']}; letter-spacing: 1px;"
        )
        sb.addWidget(lbl_drv)

        self.drive_list = QListWidget(sidebar)
        self.drive_list.setObjectName("driveList")
        self.drive_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.drive_list.setItemDelegate(DriveItemDelegate(self.drive_list))
        self.drive_list.itemClicked.connect(self._on_drive_item_clicked)
        sb.addWidget(self.drive_list, 1)

        self.queue_slot = QVBoxLayout()
        self.queue_slot.setContentsMargins(0, 0, 0, 0)
        sb.addLayout(self.queue_slot)
        splitter.addWidget(sidebar)

        self.workspace = DriveWorkspacePanel(splitter)
        self.workspace.partitionSelected.connect(self._on_partition_selected)
        self.workspace.formatRequested.connect(self.on_format_clicked)
        self.workspace.createRequested.connect(self.on_create_clicked)
        self.workspace.resizeRequested.connect(self.on_resize_clicked)
        self.workspace.labelRequested.connect(self.on_label_clicked)
        self.workspace.deleteRequested.connect(self.on_delete_clicked)
        self.workspace.wipeRequested.connect(self.on_wipe_disk_clicked)
        splitter.addWidget(self.workspace)
        splitter.setSizes([310, 820])

    def show_banner(self, message: str, is_error: bool = True) -> None:
        if not message:
            self.privilege_banner.hide()
            return
        bg = COLORS["danger_bg"] if is_error else COLORS["surface"]
        fg = COLORS["danger_ink"] if is_error else COLORS["ink"]
        qss = (
            f"QFrame#privilegeBanner {{ background-color: {bg}; "
            "border: none; border-radius: 14px; }"
        )
        self.privilege_banner.setStyleSheet(qss)
        self.lbl_banner.setStyleSheet(f"color: {fg}; font-size: 13px; font-weight: 600;")
        self.lbl_banner.setText(message)
        self.privilege_banner.show()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.btn_refresh.setEnabled(not busy)
        self.drive_list.setEnabled(not busy)
        self.workspace.set_busy(busy)

    def request_scan(self) -> None:
        """Scan physical disks (upgraded to async ScanWorker in Fase 4)."""
        from megaparted.core.safety import check_sudo_ready
        from megaparted.core.scanner import scan_all_disks

        try:
            check_sudo_ready()
            self.show_banner("")
        except DiskEngineError as exc:
            if exc.code == ERR_PRIVILEGE_REQUIRED:
                self.show_banner(exc.message, is_error=True)
        try:
            self.apply_scanned_disks(scan_all_disks())
        except DiskEngineError as exc:
            self.show_banner(exc.message, is_error=True)

    def apply_scanned_disks(self, disks: list[DiskInfo]) -> None:
        """Populate sidebar and preserve current disk/partition selection across refreshes."""
        prev_disk = self.selected_disk.name if self.selected_disk else None
        prev_part = self.selected_part.name if self.selected_part else None
        self.disks = list(disks)

        self.drive_list.clear()
        for d in self.disks:
            item = QListWidgetItem(self.drive_list)
            item.setData(Qt.ItemDataRole.UserRole, d)

        if not self.disks:
            self.selected_disk = None
            self.selected_part = None
            self.workspace.show_disk(None)
            return

        target = next((d for d in self.disks if d.name == prev_disk), None)
        if target is None:
            target = next((d for d in self.disks if d.is_usb and not d.is_system), self.disks[0])
        self.select_disk_by_name(target.name, prefer_part=prev_part)

    def _on_drive_item_clicked(self, item: QListWidgetItem) -> None:
        disk: DiskInfo | None = item.data(Qt.ItemDataRole.UserRole)
        if disk is not None:
            self.select_disk(disk)

    def _on_partition_selected(self, part: PartitionInfo) -> None:
        self.selected_part = part

    def select_disk_by_name(self, name: str, prefer_part: str | None = None) -> None:
        for idx in range(self.drive_list.count()):
            item = self.drive_list.item(idx)
            d: DiskInfo | None = item.data(Qt.ItemDataRole.UserRole)
            if d and d.name == name:
                self.drive_list.setCurrentItem(item)
                self.select_disk(d, prefer_part=prefer_part)
                return

    def select_disk(self, disk: DiskInfo, prefer_part: str | None = None) -> None:
        self.selected_disk = disk
        self.selected_part = self.workspace.show_disk(disk, prefer_part=prefer_part)

    def enqueue_op(self, op: QueuedOp) -> bool:
        """Validate conflict matrix and append operation to pending_ops."""
        try:
            validate_enqueue(self.pending_ops, op)
        except DiskEngineError as exc:
            self.show_banner(exc.message, is_error=True)
            return False
        self.pending_ops.append(op)
        self.show_banner("")
        self.on_queue_changed()
        return True

    def on_queue_changed(self) -> None:
        """Hook notified when pending_ops changes (bound to QueuePanel in Fase 4)."""

    def on_format_clicked(self) -> None:
        if self.selected_disk and self.selected_part and not self.selected_part.is_unallocated:
            op = prompt_format_op(self.selected_disk, self.selected_part, self)
            if op:
                self.enqueue_op(op)

    def on_create_clicked(self) -> None:
        if self.selected_disk and self.selected_part and self.selected_part.is_unallocated:
            op = prompt_create_op(self.selected_disk, self.selected_part, self)
            if op:
                self.enqueue_op(op)

    def on_resize_clicked(self) -> None:
        if self.selected_disk and self.selected_part and not self.selected_part.is_unallocated:
            op = prompt_resize_op(self.selected_disk, self.selected_part, self)
            if op:
                self.enqueue_op(op)

    def on_label_clicked(self) -> None:
        if self.selected_disk and self.selected_part and not self.selected_part.is_unallocated:
            op = prompt_label_op(self.selected_disk, self.selected_part, self)
            if op:
                self.enqueue_op(op)

    def on_delete_clicked(self) -> None:
        if self.selected_disk and self.selected_part and not self.selected_part.is_unallocated:
            self.enqueue_op(build_delete_op(self.selected_disk, self.selected_part))

    def on_wipe_disk_clicked(self) -> None:
        if self.selected_disk and not self.selected_disk.is_system:
            op = prompt_wipe_init_op(self.selected_disk, self)
            if op:
                self.enqueue_op(op)
