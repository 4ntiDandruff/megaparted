"""Unified GB/MB segmented toggle, Indonesian number formatting, and smart binary size spinbox."""

from __future__ import annotations

from PyQt6.QtCore import QLocale, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QDoubleSpinBox, QFrame, QHBoxLayout, QPushButton, QWidget

from megaparted.core.models import format_dec_id, format_int_id

_ID_LOCALE = QLocale(QLocale.Language.Indonesian, QLocale.Country.Indonesia)


def default_unit_for_mb(total_mb: int) -> str:
    """Choose GB automatically when total capacity >= 1 GiB (1024 MiB), else MB."""
    return "GB" if total_mb >= 1024 else "MB"


def format_mb_unit(mb: int, unit: str) -> str:
    """Format a MiB integer consistently in the active unit (GB binary 1024 or MB)."""
    val = max(0, int(mb))
    if unit == "GB":
        return f"{format_dec_id(val / 1024.0, 2)} GB"
    return f"{format_int_id(val)} MB"


def format_ruler_unit(mb: int, unit: str) -> str:
    """Compact scale-ruler label in the active unit (0 GB / 116,4 GB or 250.000 MB)."""
    val = max(0, int(mb))
    if val == 0:
        return f"0 {unit}"
    if unit == "GB":
        return f"{format_dec_id(val / 1024.0, 1)} GB"
    return f"{format_int_id(val)} MB"


def snap_drag_mb(raw_mb: float, total_mb: int, unit: str, lo: int, hi: int) -> int:
    """Snap drag position cleanly in GB mode (0.5 GB / 1 GB steps) and exact 1 MiB in MB mode."""
    clamped = max(lo, min(hi, round(raw_mb)))
    if unit != "GB":
        return clamped
    step = 1024 if total_mb >= 500 * 1024 else 512
    if raw_mb <= lo + (step / 3.0):
        return lo
    if raw_mb >= hi - (step / 3.0):
        return hi
    snapped = round(raw_mb / step) * step
    return max(lo, min(hi, int(snapped)))


class UnitToggle(QFrame):
    """1-click borderless solid matte segmented toggle switching between GB and MB."""

    unitChanged = pyqtSignal(str)

    def __init__(self, initial: str = "GB", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("unitToggle")
        self._unit = "GB" if initial == "GB" else "MB"

        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)

        self._btns: dict[str, QPushButton] = {}
        for code in ("GB", "MB"):
            btn = QPushButton(code)
            btn.setObjectName("unitSegBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, u=code: self.set_unit(u))
            lay.addWidget(btn)
            self._btns[code] = btn
        self._refresh_visuals()

    @property
    def unit(self) -> str:
        return self._unit

    def set_unit(self, unit: str) -> None:
        u = "GB" if unit == "GB" else "MB"
        if u == self._unit:
            return
        self._unit = u
        self._refresh_visuals()
        self.unitChanged.emit(u)

    def _refresh_visuals(self) -> None:
        for code, btn in self._btns.items():
            btn.setProperty("active", "true" if code == self._unit else "false")
            st = btn.style()
            if st is not None:
                st.unpolish(btn)
                st.polish(btn)


class SmartSizeSpinBox(QDoubleSpinBox):
    """Binary GB/MB size spinbox keeping exact MiB internally and accepting numpad '.' as ','."""

    mbChanged = pyqtSignal(int)

    def __init__(self, unit: str = "GB", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._unit = "GB" if unit == "GB" else "MB"
        self._lo_mb = 0
        self._hi_mb = 0
        self._exact_mb = 0
        self._updating = False

        self.setLocale(_ID_LOCALE)
        self.setGroupSeparatorShown(True)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setMinimumWidth(174)
        self._apply_unit_format()
        self.valueChanged.connect(self._on_float_changed)

    def _apply_unit_format(self) -> None:
        self._updating = True
        if self._unit == "GB":
            self.setDecimals(2)
            self.setSuffix(" GB")
            self.setSingleStep(1.0)
            self.setRange(self._lo_mb / 1024.0, self._hi_mb / 1024.0)
            self.setValue(self._exact_mb / 1024.0)
        else:
            self.setDecimals(0)
            self.setSuffix(" MB")
            self.setSingleStep(100.0 if self._hi_mb >= 10240 else 10.0)
            self.setRange(float(self._lo_mb), float(self._hi_mb))
            self.setValue(float(self._exact_mb))
        self._updating = False

    def set_unit(self, unit: str) -> None:
        """Switch display between GB and MB without losing exact MiB precision."""
        u = "GB" if unit == "GB" else "MB"
        if u == self._unit:
            return
        self._unit = u
        self._apply_unit_format()

    def set_mb_range(self, lo_mb: int, hi_mb: int) -> None:
        """Update allowed MiB bounds and sync the widget display range."""
        self._lo_mb = max(0, int(lo_mb))
        self._hi_mb = max(self._lo_mb, int(hi_mb))
        self._exact_mb = max(self._lo_mb, min(self._hi_mb, self._exact_mb))
        self._apply_unit_format()

    def set_mb_value(self, val_mb: int) -> None:
        """Set exact MiB value silently without emitting mbChanged."""
        clamped = max(self._lo_mb, min(self._hi_mb, int(val_mb)))
        self._exact_mb = clamped
        self._updating = True
        self.setValue((clamped / 1024.0) if self._unit == "GB" else float(clamped))
        self._updating = False

    def mb_value(self) -> int:
        """Return exact integer MiB value."""
        return self._exact_mb

    def _on_float_changed(self, fval: float) -> None:
        if self._updating:
            return
        if self._unit == "GB":
            if fval >= self.maximum() - 1e-6:
                raw_mb = self._hi_mb
            elif fval <= self.minimum() + 1e-6:
                raw_mb = self._lo_mb
            else:
                raw_mb = round(fval * 1024.0)
        else:
            raw_mb = round(fval)
        clamped = max(self._lo_mb, min(self._hi_mb, int(raw_mb)))
        if clamped != self._exact_mb:
            self._exact_mb = clamped
            self.mbChanged.emit(clamped)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Accept both '.' (numpad) and ',' as decimal separator in GB mode."""
        if self._unit == "GB" and event.text() == ".":
            mapped = QKeyEvent(
                event.type(),
                Qt.Key.Key_Comma,
                event.modifiers(),
                ",",
                event.isAutoRepeat(),
                event.count(),
            )
            super().keyPressEvent(mapped)
            return
        super().keyPressEvent(event)
