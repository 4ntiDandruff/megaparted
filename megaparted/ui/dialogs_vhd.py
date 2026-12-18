"""AOMEI Virtual Disk (VHD/VHDX/IMG/QCOW2) Create, Attach & Detach dialog."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.ops_vhd import (
    attach_virtual_disk,
    create_virtual_disk,
    detach_virtual_disk,
    list_attached_virtual_disks,
)
from megaparted.ui.dialogs_base import ThemedDialog


class VirtualDiskDialog(ThemedDialog):
    """AOMEI Virtual Disk manager supporting Create, Attach & Detach via losetup/qemu-img."""

    def __init__(self, initial_tab: str = "create", parent: QWidget | None = None) -> None:
        super().__init__("Virtual Disk (VHD / IMG)", width=580, parent=parent)
        self.did_mutate = False
        self.add_header(
            "Virtual Disk Manager (VHD / VHDX / IMG / QCOW2)",
            "Create virtual disk images or attach/detach them as live Linux block devices.",
            icon_key="vhd",
        )

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_create_tab(), "Create VHD")
        self.tabs.addTab(self._build_attach_tab(), "Attach VHD")
        self.tabs.addTab(self._build_detach_tab(), "Detach VHD")
        idx_map = {
            "create": 0, "vhd_create": 0,
            "attach": 1, "vhd_attach": 1,
            "detach": 2, "vhd_detach": 2,
        }
        self.tabs.setCurrentIndex(idx_map.get(initial_tab, 0))
        self.body.addWidget(self.tabs)

        self.lbl_status = QLabel("Ready.")
        self.lbl_status.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_status)
        self.add_footer("Close", "")

    def _build_create_tab(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        self.edit_create = QLineEdit(str(Path("/tmp/virtual-disk.img")))
        row = QHBoxLayout()
        row.addWidget(self.edit_create, 1)
        b_br = QPushButton("Save As...")
        b_br.clicked.connect(self._pick_create)
        row.addWidget(b_br)
        vl.addWidget(QLabel("Virtual Disk Image Path:"))
        vl.addLayout(row)

        opts = QHBoxLayout()
        self.spin_size = QSpinBox()
        self.spin_size.setRange(16, 1_048_576)
        self.spin_size.setValue(256)
        self.spin_size.setSuffix(" MB")
        self.combo_fmt = QComboBox()
        self.combo_fmt.addItem("RAW Disk Image (.img)", "raw")
        self.combo_fmt.addItem("VHD Fixed/Dynamic (.vhd)", "vpc")
        self.combo_fmt.addItem("VHDX (.vhdx)", "vhdx")
        self.combo_fmt.addItem("QEMU QCOW2 (.qcow2)", "qcow2")
        opts.addWidget(QLabel("Size:"))
        opts.addWidget(self.spin_size, 1)
        opts.addWidget(QLabel("Format:"))
        opts.addWidget(self.combo_fmt, 1)
        vl.addLayout(opts)

        btn = QPushButton("Create Virtual Disk")
        btn.setObjectName("primaryBtn")
        btn.setMinimumHeight(40)
        btn.clicked.connect(self._do_create)
        vl.addWidget(btn)
        return w

    def _build_attach_tab(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        self.edit_attach = QLineEdit()
        self.edit_attach.setPlaceholderText("Select .img, .vhd, .vhdx or .qcow2 file...")
        row = QHBoxLayout()
        row.addWidget(self.edit_attach, 1)
        b_br = QPushButton("Browse...")
        b_br.clicked.connect(self._pick_attach)
        row.addWidget(b_br)
        vl.addWidget(QLabel("Virtual Disk Image File:"))
        vl.addLayout(row)

        btn = QPushButton("Attach Now")
        btn.setObjectName("primaryBtn")
        btn.setMinimumHeight(40)
        btn.clicked.connect(self._do_attach)
        vl.addWidget(btn)
        return w

    def _build_detach_tab(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(["Device", "Backing Image File"])
        if h := self.tree.header():
            h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.setMinimumHeight(130)
        vl.addWidget(self.tree)

        row = QHBoxLayout()
        b_ref = QPushButton("Refresh")
        b_ref.clicked.connect(self._refresh_attached)
        b_det = QPushButton("Detach Selected")
        b_det.setObjectName("dangerBtn")
        b_det.clicked.connect(self._do_detach)
        row.addWidget(b_ref)
        row.addStretch(1)
        row.addWidget(b_det)
        vl.addLayout(row)
        self._refresh_attached()
        return w

    def _pick_create(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(self, "Create Virtual Disk", self.edit_create.text())
        if fp:
            self.edit_create.setText(fp)

    def _pick_attach(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self, "Attach Virtual Disk", str(Path.home()), "Images (*.img *.vhd *.vhdx *.qcow2)"
        )
        if fp:
            self.edit_attach.setText(fp)

    def _do_create(self) -> None:
        try:
            out = create_virtual_disk(
                self.edit_create.text().strip(),
                self.spin_size.value(),
                str(self.combo_fmt.currentData()),
            )
            self.lbl_status.setText(f"Created virtual disk: {out}")
        except Exception as exc:
            self.lbl_status.setText(str(exc))

    def _do_attach(self) -> None:
        try:
            dev = attach_virtual_disk(self.edit_attach.text().strip())
            self.did_mutate = True
            self.lbl_status.setText(f"Attached as {dev}")
            self._refresh_attached()
        except Exception as exc:
            self.lbl_status.setText(str(exc))

    def _refresh_attached(self) -> None:
        self.tree.clear()
        for dev, back in list_attached_virtual_disks():
            self.tree.addTopLevelItem(QTreeWidgetItem([dev, back]))

    def _do_detach(self) -> None:
        cur = self.tree.currentItem()
        if cur is None:
            return
        try:
            msg = detach_virtual_disk(cur.text(0))
            self.did_mutate = True
            self.lbl_status.setText(msg)
            self._refresh_attached()
        except Exception as exc:
            self.lbl_status.setText(str(exc))
