"""Base borderless matte dialog and in-memory chevron input widgets."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from megaparted.core.models import format_bytes
from megaparted.ui.icons import render_svg_pixmap
from megaparted.ui.theme import COLORS, build_dialog_qss


class MatteComboBox(QComboBox):
    """QComboBox drawing its chevron in-memory without temp SVG files."""

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        painter = QPainter(self)
        pix = render_svg_pixmap("chevron_down", COLORS["muted"], 14)
        x = self.width() - 24
        y = (self.height() - 14) // 2
        painter.drawPixmap(x, y, pix)
        painter.end()


class MatteSpinBox(QSpinBox):
    """QSpinBox drawing up/down chevrons in-memory without temp SVG files."""

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        painter = QPainter(self)
        up_pix = render_svg_pixmap("chevron_up", COLORS["muted"], 10)
        down_pix = render_svg_pixmap("chevron_down", COLORS["muted"], 10)
        x = self.width() - 17
        painter.drawPixmap(x, max(4, self.height() // 4 - 5), up_pix)
        painter.drawPixmap(x, min(self.height() - 14, (self.height() * 3) // 4 - 5), down_pix)
        painter.end()


class MatteDialog(QDialog):
    """Base 100% borderless OLED solid matte modal dialog."""

    def __init__(self, title: str, parent: QWidget | None = None, width: int = 440) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedWidth(width)
        self.setStyleSheet(build_dialog_qss())


class SizeSliderRow(QWidget):
    """Synchronized horizontal QSlider + MatteSpinBox + live human capacity readout."""

    valueChanged = pyqtSignal(int)

    def __init__(
        self,
        caption: str,
        min_mb: int,
        max_mb: int,
        initial_mb: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.addWidget(QLabel(caption, self))
        header.addStretch()
        self.lbl_human = QLabel("", self)
        self.lbl_human.setStyleSheet(
            f"color: {COLORS['accent_hi']}; font-weight: 700; font-size: 13px; "
            "font-family: monospace;"
        )
        header.addWidget(self.lbl_human)
        layout.addLayout(header)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.spin = MatteSpinBox(self)
        self.spin.setFixedWidth(148)
        self.spin.setSuffix(" MB")
        row.addWidget(self.slider, 1)
        row.addWidget(self.spin)
        layout.addLayout(row)

        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)
        self.set_bounds(min_mb, max_mb, initial_mb)

    def set_bounds(self, min_mb: int, max_mb: int, current_mb: int | None = None) -> None:
        lo = max(1, int(min_mb))
        hi = max(lo, int(max_mb))
        val = hi if current_mb is None else max(lo, min(hi, int(current_mb)))
        enabled = hi > lo
        self.slider.blockSignals(True)
        self.spin.blockSignals(True)
        self.slider.setRange(lo, hi)
        self.spin.setRange(lo, hi)
        self.slider.setValue(val)
        self.spin.setValue(val)
        self.slider.setEnabled(enabled)
        self.spin.setEnabled(enabled)
        self.slider.blockSignals(False)
        self.spin.blockSignals(False)
        self.lbl_human.setText(format_bytes(val * 1024 * 1024))

    def value(self) -> int:
        return self.spin.value()

    def _from_slider(self, val: int) -> None:
        self.spin.blockSignals(True)
        self.spin.setValue(val)
        self.spin.blockSignals(False)
        self.lbl_human.setText(format_bytes(val * 1024 * 1024))
        self.valueChanged.emit(val)

    def _from_spin(self, val: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(val)
        self.slider.blockSignals(False)
        self.lbl_human.setText(format_bytes(val * 1024 * 1024))
        self.valueChanged.emit(val)
