"""AOMEI Free up dialogs: Duplicate Files Finder, Delete Large Files, PC Cleaner & App Mover."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from megaparted.core.errors import DiskEngineError
from megaparted.core.models import format_bytes
from megaparted.core.ops_freeup import (
    clean_pc_junk,
    find_duplicate_files,
    find_large_files,
    move_folder_with_symlink,
    scan_pc_junk,
)
from megaparted.ui.dialogs_base import ThemedDialog


class DuplicateFinderDialog(ThemedDialog):
    """SHA-256 Duplicate Files Finder keeping 1 original per group by default."""

    def __init__(self, initial_dir: str = "", parent: QWidget | None = None) -> None:
        super().__init__("Duplicate Files Finder", width=660, parent=parent)
        self.add_header(
            "Duplicate Files Finder",
            "Scan folders by exact SHA-256 checksum and remove duplicate copies safely.",
            icon_key="duplicate",
        )
        bar = QHBoxLayout()
        self.edit_dir = QLineEdit(initial_dir or str(Path.home()))
        b_pick = QPushButton("Browse")
        b_pick.clicked.connect(lambda: self._pick(self.edit_dir))
        self.spin_kb = QSpinBox()
        self.spin_kb.setRange(1, 1_000_000)
        self.spin_kb.setValue(64)
        self.spin_kb.setSuffix(" KB+")
        b_scan = QPushButton("Scan")
        b_scan.setObjectName("primaryBtn")
        b_scan.clicked.connect(self._scan)
        for w in (self.edit_dir, b_pick, self.spin_kb, b_scan):
            bar.addWidget(w, 1 if w is self.edit_dir else 0)
        self.body.addLayout(bar)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(["Duplicate Group / Path", "Size"])
        if h := self.tree.header():
            h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setMinimumHeight(210)
        self.body.addWidget(self.tree)

        self.lbl_info = QLabel("Ready to scan.")
        self.lbl_info.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_info)
        btn_del = self.add_footer("Delete Checked", "Close", danger=True)
        btn_del.clicked.disconnect()
        btn_del.clicked.connect(self._delete_checked)

    def _pick(self, edit: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Folder", edit.text())
        if d:
            edit.setText(d)

    def _scan(self) -> None:
        self.tree.clear()
        target = self.edit_dir.text().strip()
        if not target or not Path(target).is_dir():
            self.lbl_info.setText(f"Folder not found: {target or '(empty)'}")
            return
        try:
            groups = find_duplicate_files([target], self.spin_kb.value() * 1024)
        except (DiskEngineError, OSError) as exc:
            self.lbl_info.setText(str(exc))
            return
        for idx, grp in enumerate(groups, 1):
            sz = grp[0].stat().st_size if grp[0].exists() else 0
            top = QTreeWidgetItem([f"Group #{idx} ({len(grp)} copies)", format_bytes(sz)])
            for ci, fp in enumerate(grp):
                ch = QTreeWidgetItem([str(fp), format_bytes(sz)])
                ch.setFlags(ch.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                ch.setCheckState(0, Qt.CheckState.Unchecked if ci == 0 else Qt.CheckState.Checked)
                top.addChild(ch)
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        self.lbl_info.setText(f"Found {len(groups)} duplicate group(s).")

    def _delete_checked(self) -> None:
        targets: list[str] = []
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top is None:
                continue
            for j in range(top.childCount()):
                ch = top.child(j)
                if ch is not None and ch.checkState(0) == Qt.CheckState.Checked:
                    targets.append(ch.text(0))
        if not targets:
            return
        try:
            n, freed = clean_pc_junk(targets)
            self.lbl_info.setText(f"Removed {n} duplicate file(s), freed {format_bytes(freed)}.")
            self._scan()
        except Exception as exc:
            self.lbl_info.setText(str(exc))


class LargeFilesDialog(ThemedDialog):
    """AOMEI Delete Large Files scanner & selective cleaner."""

    def __init__(self, initial_dir: str = "", parent: QWidget | None = None) -> None:
        super().__init__("Delete Large Files", width=640, parent=parent)
        self.add_header(
            "Delete Large Files",
            "Find oversized files by minimum MB threshold and optional extension filter.",
            icon_key="large_files",
        )
        bar = QHBoxLayout()
        self.edit_dir = QLineEdit(initial_dir or str(Path.home()))
        self.spin_mb = QSpinBox()
        self.spin_mb.setRange(1, 100_000)
        self.spin_mb.setValue(50)
        self.spin_mb.setSuffix(" MB+")
        self.edit_ext = QLineEdit()
        self.edit_ext.setPlaceholderText("exts e.g. .iso,.zip")
        self.edit_ext.setFixedWidth(130)
        b_scan = QPushButton("Scan")
        b_scan.setObjectName("primaryBtn")
        b_scan.clicked.connect(self._scan)
        for w in (self.edit_dir, self.spin_mb, self.edit_ext, b_scan):
            bar.addWidget(w, 1 if w is self.edit_dir else 0)
        self.body.addLayout(bar)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(["File Path", "Size"])
        if h := self.tree.header():
            h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setMinimumHeight(200)
        self.body.addWidget(self.tree)
        self.lbl_info = QLabel("Click Scan to find large files.")
        self.lbl_info.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_info)
        btn_del = self.add_footer("Delete Checked", "Close", danger=True)
        btn_del.clicked.disconnect()
        btn_del.clicked.connect(self._delete_checked)

    def _scan(self) -> None:
        self.tree.clear()
        target = self.edit_dir.text().strip()
        if not target or not Path(target).is_dir():
            self.lbl_info.setText(f"Folder not found: {target or '(empty)'}")
            return
        exts_raw = [x.strip() for x in self.edit_ext.text().split(",") if x.strip()]
        try:
            rows = find_large_files(
                [target], self.spin_mb.value() * 1024 * 1024, set(exts_raw) or None
            )
        except (DiskEngineError, OSError) as exc:
            self.lbl_info.setText(str(exc))
            return
        for fp, sz in rows:
            it = QTreeWidgetItem([str(fp), format_bytes(sz)])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(it)
        self.lbl_info.setText(f"Found {len(rows)} large file(s).")

    def _delete_checked(self) -> None:
        paths = [
            it.text(0)
            for i in range(self.tree.topLevelItemCount())
            if (it := self.tree.topLevelItem(i)) and it.checkState(0) == Qt.CheckState.Checked
        ]
        if not paths:
            return
        try:
            n, freed = clean_pc_junk(paths)
            self.lbl_info.setText(f"Deleted {n} file(s), freed {format_bytes(freed)}.")
            self._scan()
        except Exception as exc:
            self.lbl_info.setText(str(exc))


class PcCleanerDialog(ThemedDialog):
    """AOMEI PC Cleaner for safe Linux user caches & Trash."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("PC Cleaner", width=560, parent=parent)
        self.add_header(
            "PC Cleaner",
            "Reclaim disk space by removing safe ephemeral user caches and trash.",
            icon_key="free_up",
        )
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Cache Category", "Files", "Reclaimable"])
        if h := self.tree.header():
            h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setMinimumHeight(170)
        self.body.addWidget(self.tree)
        self.lbl_info = QLabel("")
        self.lbl_info.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_info)
        btn = self.add_footer("Clean Selected", "Close", danger=True)
        btn.clicked.disconnect()
        btn.clicked.connect(self._clean)
        self._refresh()

    def _refresh(self) -> None:
        self.tree.clear()
        total = 0
        for item in scan_pc_junk():
            sz = int(item["size_b"])
            total += sz
            row = QTreeWidgetItem([str(item["label"]), str(item["files"]), format_bytes(sz)])
            row.setData(0, Qt.ItemDataRole.UserRole, str(item["path"]))
            row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(0, Qt.CheckState.Checked if sz > 0 else Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(row)
        self.lbl_info.setText(f"Total reclaimable cache: {format_bytes(total)}")

    def _clean(self) -> None:
        paths = [
            str(it.data(0, Qt.ItemDataRole.UserRole))
            for i in range(self.tree.topLevelItemCount())
            if (it := self.tree.topLevelItem(i)) and it.checkState(0) == Qt.CheckState.Checked
        ]
        if not paths:
            return
        try:
            n, freed = clean_pc_junk(paths)
            self.lbl_info.setText(f"Cleaned {n} item(s), freed {format_bytes(freed)}.")
            self._refresh()
        except Exception as exc:
            self.lbl_info.setText(str(exc))


class AppMoverDialog(ThemedDialog):
    """AOMEI App/Folder Mover relocating large folders to another drive via symlink."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("App / Folder Mover", width=540, parent=parent)
        self.add_header(
            "App / Folder Mover",
            "Relocate a heavy directory to another drive and leave a transparent symlink behind.",
            icon_key="folder_move",
        )
        self.edit_src = QLineEdit()
        self.edit_src.setPlaceholderText("Source folder (e.g. ~/.local/share/Steam)")
        self.edit_dst = QLineEdit()
        self.edit_dst.setPlaceholderText("Destination parent folder (e.g. /mnt/data)")
        self.body.addWidget(QLabel("Source Folder:"))
        self.body.addLayout(self._row(self.edit_src))
        self.body.addWidget(QLabel("Target Drive / Parent Folder:"))
        self.body.addLayout(self._row(self.edit_dst))
        self.lbl_info = QLabel("Copy runs first; source is only replaced after full copy succeeds.")
        self.lbl_info.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_info)
        btn = self.add_footer("Move Folder", "Close")
        btn.clicked.disconnect()
        btn.clicked.connect(self._move)

    def _row(self, edit: QLineEdit) -> QHBoxLayout:
        hl = QHBoxLayout()
        hl.addWidget(edit, 1)
        b = QPushButton("Browse")
        b.clicked.connect(lambda: self._pick(edit))
        hl.addWidget(b)
        return hl

    def _pick(self, edit: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Folder", edit.text() or str(Path.home()))
        if d:
            edit.setText(d)

    def _move(self) -> None:
        try:
            moved = move_folder_with_symlink(
                self.edit_src.text().strip(), self.edit_dst.text().strip()
            )
            self.lbl_info.setText(f"Moved successfully -> {moved} (symlink created).")
        except Exception as exc:
            self.lbl_info.setText(str(exc))
