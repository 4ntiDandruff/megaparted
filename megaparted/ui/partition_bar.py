"""100% borderless proportional partition bar with solid flat matte legends."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPolygonF
from PyQt6.QtWidgets import QSizePolicy, QWidget

from megaparted.core.models import PartitionInfo
from megaparted.ui.theme import COLORS, get_fs_color


class PartitionBarWidget(QWidget):
    """Segmented visual partition bar with accurate QFontMetrics legend and zero outer strokes."""

    partitionSelected = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.partitions: list[PartitionInfo] = []
        self.selected_partition: PartitionInfo | None = None
        self.is_uninitialized: bool = False
        self._segment_rects: list[tuple[QRectF, PartitionInfo]] = []
        self._legend_rects: list[tuple[QRectF, PartitionInfo]] = []
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def set_layout(
        self,
        partitions: list[PartitionInfo],
        selected: PartitionInfo | None = None,
        is_uninitialized: bool = False,
    ) -> None:
        """Update displayed segments and optional pre-selected partition."""
        self.partitions = list(partitions or [])
        self.is_uninitialized = is_uninitialized
        if selected in self.partitions:
            self.selected_partition = selected
        else:
            self.selected_partition = self.partitions[0] if self.partitions else None
        self._update_preferred_height()
        self.update()

    def select_partition(self, part: PartitionInfo | None) -> None:
        """Highlight a specific partition segment and legend chip."""
        self.selected_partition = part
        self.update()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._update_preferred_height()

    def _legend_font(self, bold: bool = False) -> QFont:
        f = QFont("Ubuntu Sans")
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Medium)
        return f

    def _build_legend_rows(self, max_w: int) -> list[list[tuple[PartitionInfo, str, int]]]:
        fm = QFontMetrics(self._legend_font(bold=True))
        rows: list[list[tuple[PartitionInfo, str, int]]] = []
        cur_row: list[tuple[PartitionInfo, str, int]] = []
        cur_x = 0
        gap = 10

        for p in self.partitions:
            label_str = f"{p.name} - {p.size_human}"
            chip_w = 28 + fm.horizontalAdvance(label_str) + 12
            if cur_row and cur_x + chip_w > max_w:
                rows.append(cur_row)
                cur_row = []
                cur_x = 0
            cur_row.append((p, label_str, chip_w))
            cur_x += chip_w + gap
        if cur_row:
            rows.append(cur_row)
        return rows

    def _update_preferred_height(self) -> None:
        w = max(self.width(), 520)
        rows = self._build_legend_rows(w)
        bar_h = 46
        legend_top = bar_h + 14
        row_count = len(rows) if self.partitions else 0
        total_h = max(62 if row_count == 0 else 96, legend_top + row_count * 32 + 4)
        if self.minimumHeight() != total_h:
            self.setMinimumHeight(total_h)
            self.updateGeometry()

    def _compute_widths(self, total_w: int, gap: int) -> list[int]:
        n = len(self.partitions)
        if n == 0 or total_w <= 0:
            return []
        usable = max(total_w - gap * (n - 1), n * 16)
        min_w = 20 if usable >= n * 24 else max(8, usable // n)
        sizes = [max(p.size, 1) for p in self.partitions]
        total_b = sum(sizes)

        raw = [max(min_w, (s / total_b) * usable) for s in sizes]
        excess = sum(raw) - usable
        if excess > 0:
            adj = [max(0.0, rw - min_w) for rw in raw]
            adj_sum = sum(adj)
            if adj_sum > 0:
                raw = [rw - excess * (a / adj_sum) for rw, a in zip(raw, adj, strict=True)]

        widths = [max(min_w, int(round(rw))) for rw in raw]
        diff = usable - sum(widths)
        if widths:
            idx_max = max(range(len(widths)), key=lambda i: widths[i])
            widths[idx_max] = max(min_w, widths[idx_max] + diff)
        return widths

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        track_h = 46
        pad = 4
        seg_h = track_h - pad * 2
        gap = 4
        self._segment_rects = []
        self._legend_rects = []

        track_path = QPainterPath()
        track_path.addRoundedRect(QRectF(0, 0, w, track_h), 12, 12)
        painter.fillPath(track_path, QColor(COLORS["track"]))

        if self.is_uninitialized or not self.partitions:
            msg = (
                "Drive belum memiliki tabel partisi - gunakan Wipe & Inisialisasi"
                if self.is_uninitialized
                else "Tidak ada data partisi pada drive ini"
            )
            f_msg = QFont("Ubuntu Sans")
            f_msg.setPixelSize(13)
            f_msg.setWeight(QFont.Weight.Medium)
            painter.setFont(f_msg)
            painter.setPen(QColor(COLORS["muted"]))
            painter.drawText(QRectF(12, 0, w - 24, track_h), Qt.AlignmentFlag.AlignCenter, msg)
            return

        inner_w = max(0, w - pad * 2)
        widths = self._compute_widths(inner_w, gap)
        cur_x = float(pad)

        for p, seg_w in zip(self.partitions, widths, strict=True):
            rect = QRectF(cur_x, pad, seg_w, seg_h)
            self._segment_rects.append((rect, p))
            is_sel = self.selected_partition == p

            seg_path = QPainterPath()
            seg_path.addRoundedRect(rect, 8, 8)
            base_col = QColor(get_fs_color(p.fstype, p.is_unallocated))

            painter.save()
            painter.setClipPath(seg_path)
            painter.fillPath(seg_path, base_col)

            if p.is_unallocated:
                stripe_col = QColor(COLORS["surface"])
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(stripe_col)
                step = 12
                for off in range(-seg_h, int(seg_w) + seg_h, step):
                    poly = QPolygonF(
                        [
                            QPointF(cur_x + off, pad),
                            QPointF(cur_x + off + 4, pad),
                            QPointF(cur_x + off + 4 + seg_h, pad + seg_h),
                            QPointF(cur_x + off + seg_h, pad + seg_h),
                        ]
                    )
                    painter.drawPolygon(poly)

            # Solid bottom selection indicator inside clip (100% borderless)
            if is_sel:
                painter.fillRect(
                    QRectF(cur_x, pad + seg_h - 4, seg_w, 4),
                    QColor(COLORS["accent_hi"]),
                )
            painter.restore()
            cur_x += seg_w + gap

        rows = self._build_legend_rows(w)
        legend_y = track_h + 14
        chip_gap = 10
        for r_idx, row in enumerate(rows):
            lx = 0.0
            ly = float(legend_y + r_idx * 32)
            for p, label_str, chip_w in row:
                is_sel = self.selected_partition == p
                chip_rect = QRectF(lx, ly, chip_w, 26)
                if is_sel:
                    chip_path = QPainterPath()
                    chip_path.addRoundedRect(chip_rect, 8, 8)
                    painter.fillPath(chip_path, QColor(COLORS["surface"]))

                dot_col = QColor(
                    COLORS["accent_hi"]
                    if is_sel
                    else (COLORS["muted"] if p.is_unallocated else get_fs_color(p.fstype))
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(dot_col)
                painter.drawEllipse(QPointF(lx + 12, ly + 13), 4, 4)

                painter.setFont(self._legend_font(bold=is_sel))
                painter.setPen(QColor(COLORS["ink"] if is_sel else COLORS["muted"]))
                painter.drawText(
                    QRectF(lx + 24, ly, chip_w - 28, 26),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    label_str,
                )
                self._legend_rects.append((chip_rect, p))
                lx += chip_w + chip_gap

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self.partitions:
            pos = event.position()
            for rect, part in self._segment_rects + self._legend_rects:
                if rect.contains(pos):
                    self.selected_partition = part
                    self.update()
                    self.partitionSelected.emit(part)
                    return
