"""AOMEI Disk Speed Test dialog with Simple Mode (2 giant cards + 5 green bars) & Pro Mode."""

from __future__ import annotations

import threading
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import DiskInfo, format_dec_id
from megaparted.core.ops_speed import (
    PRO_MODE_SPECS,
    SpeedResult,
    SpeedRowSpec,
    run_speed_benchmark,
)
from megaparted.ui.dialogs_base import ThemedDialog
from megaparted.ui.palette import PALETTE


class _SpeedWorker(QThread):
    rowResult = pyqtSignal(int, object)
    progressUpdated = pyqtSignal(int, str)
    finishedAll = pyqtSignal(str)

    def __init__(
        self, target_dir: str, specs: list[tuple[int, SpeedRowSpec]],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._dir = target_dir
        self._specs = specs
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            for row_idx, sp in self._specs:
                if self._cancel.is_set():
                    break
                res = run_speed_benchmark(
                    self._dir, sp, self._cancel, self.progressUpdated.emit
                )
                self.rowResult.emit(row_idx, res)
            self.finishedAll.emit("")
        except Exception as exc:
            self.finishedAll.emit(str(exc))


class DiskSpeedTestDialog(ThemedDialog):
    """AOMEI Disk Speed Test matching Simple Mode (Read/Write cards) & Pro Mode (4 rows)."""

    def __init__(self, disks: list[DiskInfo], parent: QWidget | None = None) -> None:
        super().__init__("Disk Speed Test", width=640, parent=parent)
        self._worker: _SpeedWorker | None = None
        self._results: dict[str, SpeedResult] = {}

        sw = QFrame()
        sw.setObjectName("unitToggle")
        sh = QHBoxLayout(sw)
        sh.setContentsMargins(3, 3, 3, 3)
        sh.setSpacing(2)
        self.btn_simple = QPushButton("Simple Mode")
        self.btn_simple.setObjectName("unitSegBtn")
        self.btn_pro = QPushButton("Pro Mode")
        self.btn_pro.setObjectName("unitSegBtn")
        self.btn_simple.clicked.connect(lambda: self.set_mode("simple"))
        self.btn_pro.clicked.connect(lambda: self.set_mode("pro"))
        sh.addWidget(self.btn_simple)
        sh.addWidget(self.btn_pro)

        self.add_header(
            "Disk Speed Test",
            "Measure sequential & random Read/Write speeds using auto-cleaned temp I/O.",
            right_widget=sw,
            icon_key="speed",
        )

        top = QHBoxLayout()
        top.addWidget(QLabel("Target Partition / Path:"))
        self.combo_target = QComboBox()
        seen: set[str] = set()
        for d in disks:
            for seg in d.layout:
                if not seg.is_unallocated and seg.mountpoints:
                    mp = seg.mountpoints[0]
                    if mp not in seen and Path(mp).is_dir():
                        seen.add(mp)
                        self.combo_target.addItem(f"/dev/{seg.name} ({mp})", mp)
        self.combo_target.addItem("System Temp (/tmp)", "/tmp")
        top.addWidget(self.combo_target, 1)

        self.combo_size = QComboBox()
        for sz in (16, 32, 64, 128, 256):
            self.combo_size.addItem(f"{sz} MB", sz)
        self.combo_size.setCurrentIndex(1)
        top.addWidget(QLabel("Size:"))
        top.addWidget(self.combo_size)
        self.body.addLayout(top)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_simple_page())
        self.stack.addWidget(self._build_pro_page())
        self.body.addWidget(self.stack)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.body.addWidget(self.pbar)
        self.lbl_status = QLabel("Ready to benchmark.")
        self.lbl_status.setObjectName("mutedLabel")
        self.body.addWidget(self.lbl_status)

        foot = QHBoxLayout()
        self.btn_export = QPushButton("Copy Results")
        self.btn_export.setMinimumHeight(40)
        self.btn_export.clicked.connect(self._export_results)
        foot.addWidget(self.btn_export)
        foot.addStretch(1)
        self.btn_stop = QPushButton("Close")
        self.btn_stop.setMinimumSize(90, 40)
        self.btn_stop.clicked.connect(self._on_stop_or_close)
        self.btn_start = QPushButton("Start")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_start.setMinimumSize(108, 40)
        self.btn_start.clicked.connect(self._start_all)
        foot.addWidget(self.btn_stop)
        foot.addWidget(self.btn_start)
        self.body.addLayout(foot)
        self.set_mode("simple")

    def _build_simple_page(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(0, 4, 0, 4)
        vl.setSpacing(10)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.lbl_read_big = self._big_card(cards, "Read Speed", "0,0 MB/s")
        self.lbl_write_big = self._big_card(cards, "Write Speed", "0,0 MB/s")
        vl.addLayout(cards)

        seg_row = QHBoxLayout()
        seg_row.setSpacing(6)
        self.speed_segments: list[QFrame] = []
        for _ in range(5):
            bar = QFrame()
            bar.setFixedHeight(10)
            bar.setStyleSheet(f"background-color: {PALETTE['bg_track']}; border-radius: 5px;")
            self.speed_segments.append(bar)
            seg_row.addWidget(bar, 1)
        vl.addLayout(seg_row)
        return page

    def _big_card(self, parent_lay: QHBoxLayout, caption: str, val: str) -> QLabel:
        box = QFrame()
        box.setObjectName("targetCard")
        box.setMinimumHeight(108)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(16, 14, 16, 14)
        c = QLabel(caption)
        c.setObjectName("mutedLabel")
        c.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v = QLabel(val)
        v.setStyleSheet(f"font-size: 26px; font-weight: 800; color: {PALETTE['accent']};")
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bl.addWidget(c)
        bl.addWidget(v)
        parent_lay.addWidget(box, 1)
        return v

    def _build_pro_page(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(0, 4, 0, 4)
        vl.setSpacing(6)
        self.pro_rows: list[tuple[QLabel, QLabel, QPushButton]] = []
        for idx, sp in enumerate(PRO_MODE_SPECS):
            row = QFrame()
            row.setObjectName("targetCard")
            hl = QHBoxLayout(row)
            hl.setContentsMargins(12, 8, 12, 8)
            name = QLabel(sp.name)
            name.setStyleSheet("font-weight: 700;")
            name.setFixedWidth(135)
            rd = QLabel("Read: -")
            wr = QLabel("Write: -")
            btn = QPushButton("Run")
            btn.setFixedWidth(68)
            btn.clicked.connect(lambda _c=False, i=idx: self._start_single(i))
            hl.addWidget(name)
            hl.addWidget(rd, 1)
            hl.addWidget(wr, 1)
            hl.addWidget(btn)
            vl.addWidget(row)
            self.pro_rows.append((rd, wr, btn))
        return page

    def set_mode(self, mode: str) -> None:
        is_pro = mode == "pro"
        self.stack.setCurrentIndex(1 if is_pro else 0)
        for btn, act in ((self.btn_simple, not is_pro), (self.btn_pro, is_pro)):
            btn.setProperty("active", act)
            if st := btn.style():
                st.unpolish(btn)
                st.polish(btn)

    def _start_single(self, idx: int) -> None:
        sp = PRO_MODE_SPECS[idx]
        sz = int(self.combo_size.currentData() or 32)
        blk_sz = min(sz, 8) if sp.mode == "rand" else sz
        run_sp = SpeedRowSpec(sp.name, sp.mode, sp.block_kb, sp.queue_depth, blk_sz)
        self._launch([(idx, run_sp)])

    def _start_all(self) -> None:
        sz = int(self.combo_size.currentData() or 32)
        if self.stack.currentIndex() == 0:
            self._launch([(0, SpeedRowSpec("Seq 1MB Q8 T1", "seq", 1024, 8, sz))])
        else:
            specs = [
                (i, SpeedRowSpec(s.name, s.mode, s.block_kb, s.queue_depth,
                                 min(sz, 8) if s.mode == "rand" else sz))
                for i, s in enumerate(PRO_MODE_SPECS)
            ]
            self._launch(specs)

    def _launch(self, specs: list[tuple[int, SpeedRowSpec]]) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self.btn_start.setEnabled(False)
        self.btn_stop.setText("Stop")
        self.pbar.setValue(0)
        target = str(self.combo_target.currentData() or "/tmp")
        self._worker = _SpeedWorker(target, specs, self)
        self._worker.progressUpdated.connect(self._on_progress)
        self._worker.rowResult.connect(self._on_row_result)
        self._worker.finishedAll.connect(self._on_done)
        self._worker.start()
    def _on_progress(self, pct: int, msg: str) -> None:
        self.pbar.setValue(pct)
        self.lbl_status.setText(msg)

    def _on_row_result(self, idx: int, res: SpeedResult) -> None:
        self._results[res.spec_name] = res
        if idx == 0:
            self.lbl_read_big.setText(f"{format_dec_id(res.read_mbs, 1)} MB/s")
            self.lbl_write_big.setText(f"{format_dec_id(res.write_mbs, 1)} MB/s")
            avg = (res.read_mbs + res.write_mbs) / 2.0
            lit = sum(1 for thr in (0, 60, 150, 450, 1500) if avg >= thr)
            for i, bar in enumerate(self.speed_segments):
                col = "#16A34A" if i < lit else PALETTE["bg_track"]
                bar.setStyleSheet(f"background-color: {col}; border-radius: 5px;")
        if 0 <= idx < len(self.pro_rows):
            rd, wr, _ = self.pro_rows[idx]
            rd.setText(f"Read: {format_dec_id(res.read_mbs, 1)} MB/s")
            wr.setText(f"Write: {format_dec_id(res.write_mbs, 1)} MB/s")

    def _on_done(self, err: str) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setText("Close")
        self.lbl_status.setText(err if err else "Benchmark complete.")

    def _export_results(self) -> None:
        lines = ["MegaParted Disk Speed Test"] + [
            f"{n}: Read {r.read_mbs:.1f} MB/s | Write {r.write_mbs:.1f} MB/s"
            for n, r in self._results.items()
        ]
        if cb := QApplication.clipboard():
            cb.setText("\n".join(lines))
        self.lbl_status.setText("Benchmark results copied to clipboard.")

    def _on_stop_or_close(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.lbl_status.setText("Stopping benchmark...")
            return
        self.accept()

    def _cleanup_before_close(self) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        return True
