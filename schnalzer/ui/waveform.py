"""Wellenform mit nummerierten Knaller-Markern, Rundenbändern und Zoom."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui

from ..evaluation.rules import Fault, TakeResult
from .style import slot_color

pg.setConfigOptions(antialias=False, background="w", foreground="#24292f")


MIN_SELECTION_S = 0.02  # kürzer ist ein verwackelter Klick


class _SelectViewBox(pg.ViewBox):
    """Ziehen markiert einen Ausschnitt, wenn das Markieren an ist oder die Umschalttaste gedrückt ist."""

    dragged = QtCore.Signal(float, float, bool)  # Anfang, Ende (s), Maustaste losgelassen?

    def __init__(self):
        super().__init__()
        self.select_mode = False
        self._selecting = False

    def mouseDragEvent(self, ev, axis=None) -> None:
        if ev.isStart():
            shift = bool(ev.modifiers() & QtCore.Qt.ShiftModifier)
            self._selecting = axis is None and ev.button() == QtCore.Qt.LeftButton and (self.select_mode or shift)
        if not self._selecting:
            super().mouseDragEvent(ev, axis)
            return
        ev.accept()
        a, b = sorted((self.mapToView(ev.buttonDownPos()).x(), self.mapToView(ev.pos()).x()))
        self.dragged.emit(a, b, ev.isFinish())
        if ev.isFinish():
            self._selecting = False


class WaveformView(pg.PlotWidget):
    """Zeigt die Aufnahme. Ein Klick auf einen Marker meldet den Platz (0..98)."""

    slotClicked = QtCore.Signal(int)
    selectionChanged = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent, viewBox=_SelectViewBox())
        self._selection = pg.LinearRegionItem((0, 0), movable=True, brush=pg.mkBrush(9, 105, 218, 55),
                                              hoverBrush=pg.mkBrush(9, 105, 218, 75), pen=pg.mkPen("#0969da", width=2))
        self._selection.setZValue(12)
        self._selection.hide()
        self.addItem(self._selection, ignoreBounds=True)
        self._has_selection = False
        self._selection.sigRegionChanged.connect(lambda: self.selectionChanged.emit())
        self.getViewBox().dragged.connect(self._drag_selection)
        self.setMenuEnabled(False)
        self.showGrid(x=True, y=False, alpha=0.15)
        self.setLabel("bottom", "Zeit", units="s")
        self.getAxis("left").setStyle(showValues=False)
        self.setMouseEnabled(x=True, y=False)
        self.getViewBox().setLimits(yMin=-1.3, yMax=1.3)
        self.setYRange(-1.15, 1.15, padding=0)
        self._curve = self.plot([], [], pen=pg.mkPen("#57606a", width=1))
        self._curve.setDownsampling(auto=True, method="peak")
        self._curve.setClipToView(True)
        self._items: list = []
        self._labels: list[pg.TextItem] = []
        self._take: TakeResult | None = None
        self._slot_times = np.array([])
        self._highlight = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#24292f", width=3))
        self._highlight.setZValue(20)
        self._highlight.hide()
        self.addItem(self._highlight)
        self._playhead = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#fb8500", width=2))
        self._playhead.setZValue(30)
        self._playhead.hide()
        self.addItem(self._playhead)
        self._regions: list[pg.LinearRegionItem] = []
        self._selected_region: pg.LinearRegionItem | None = None
        self.scene().sigMouseClicked.connect(self._on_click)
        self.getViewBox().sigXRangeChanged.connect(self._update_label_visibility)
        self._duration = 0.0
        self._pasch_items: list = []

    def set_pasch(self, ranges: list[tuple[float, float]]) -> None:
        """Erkannten Pasch grau hinterlegen und beschriften (wird nicht bewertet)."""
        for it in self._pasch_items:
            self.removeItem(it)
        self._pasch_items = []
        for a, b in ranges:
            band = pg.LinearRegionItem((a, b), movable=False, brush=pg.mkBrush(110, 119, 129, 40), pen=pg.mkPen(None))
            band.setZValue(-20)
            label = pg.TextItem("Pasch (nicht bewertet)", color="#57606a", anchor=(0.5, 0))
            label.setPos((a + b) / 2, 1.0)
            self.addItem(band)
            self.addItem(label)
            self._pasch_items += [band, label]

    # Daten ----------------------------------------------------------------
    def set_audio(self, x: np.ndarray, sr: int) -> None:
        peak = float(np.max(np.abs(x))) if len(x) else 1.0
        y = x / (peak or 1.0)
        t = np.arange(len(y), dtype=np.float64) / sr
        self._curve.setData(t, y)
        self._duration = len(y) / sr
        self.clear_selection()
        self._selection.setBounds((0, self._duration))
        self.getViewBox().setLimits(xMin=-0.5, xMax=self._duration + 0.5)
        self.setXRange(0, self._duration, padding=0.01)

    def clear_take(self) -> None:
        for it in self._items + self._labels:
            self.removeItem(it)
        self._items, self._labels = [], []
        self._take = None
        self._slot_times = np.array([])
        self._highlight.hide()

    def set_take(self, take: TakeResult | None) -> None:
        self.clear_take()
        if take is None:
            return
        self._take = take
        times = []
        # Rundenbänder abwechselnd hinterlegt
        for r in range(1, 12):
            row = [s for s in take.slots if s.round == r]
            starts = [s.time if s.time is not None else s.expected_time for s in row]
            starts = [v for v in starts if v is not None]
            if not starts:
                continue
            nxt = [s for s in take.slots if s.round == r + 1]
            nxt_t = [s.time if s.time is not None else s.expected_time for s in nxt]
            nxt_t = [v for v in nxt_t if v is not None]
            t0 = min(starts) - take.interval_ms / 2000
            t1 = (min(nxt_t) if nxt_t else max(starts)) - take.interval_ms / 2000
            if r == 11:
                t1 = max(starts) + take.interval_ms / 2000
            if r % 2 == 1:
                band = pg.LinearRegionItem((t0, t1), movable=False, brush=pg.mkBrush(9, 105, 218, 18), pen=pg.mkPen(None))
                band.setZValue(-10)
                self.addItem(band)
                self._items.append(band)
            lbl = pg.TextItem(f"R{r}", color="#57606a", anchor=(0, 1))
            lbl.setPos(t0, -1.12)
            self.addItem(lbl)
            self._labels.append(lbl)

        for s in take.slots:
            t = s.time if s.time is not None else s.expected_time
            times.append(np.nan if t is None else t)
            if t is None:
                continue
            color = slot_color(s)
            style = QtCore.Qt.DashLine if s.fault in (Fault.MISSING, Fault.VACANT) else QtCore.Qt.SolidLine
            line = pg.InfiniteLine(pos=t, angle=90, movable=False, pen=pg.mkPen(color, width=1.5, style=style))
            line.setZValue(5)
            self.addItem(line)
            self._items.append(line)
            text = "frei" if s.fault == Fault.VACANT else f"{s.position}?" if s.uncertain else str(s.position)
            lbl = pg.TextItem(text, color=color, anchor=(0.5, 0), fill=pg.mkBrush(255, 255, 255, 200))
            f = QtGui.QFont()
            f.setBold(s.fault not in (Fault.OK, Fault.VACANT))
            lbl.setFont(f)
            lbl.setPos(t, 1.12)
            lbl.setZValue(10)
            self.addItem(lbl)
            self._labels.append(lbl)
        for c in take.extras:
            line = pg.InfiniteLine(pos=c.time, angle=90, movable=False, pen=pg.mkPen("#afb8c1", width=1, style=QtCore.Qt.DotLine))
            self.addItem(line)
            self._items.append(line)
        for t in take.echo_times:
            line = pg.InfiniteLine(pos=t, angle=90, movable=False, pen=pg.mkPen("#afb8c1", width=1, style=QtCore.Qt.DotLine))
            self.addItem(line)
            self._items.append(line)
            lbl = pg.TextItem("E", color="#6e7781", anchor=(0.5, 0))
            lbl.setPos(t, 0.95)
            self.addItem(lbl)
            self._labels.append(lbl)
        self._slot_times = np.array(times, dtype=float)
        self.zoom_to(take.start - 0.3, take.end + 0.3)

    # Abspielen ------------------------------------------------------------
    def set_playhead(self, t: float | None) -> None:
        if t is None:
            self._playhead.hide()
            return
        self._playhead.setPos(t)
        self._playhead.show()
        (x0, x1), _ = self.viewRange()
        if t > x1 or t < x0:  # mitlaufen
            w = x1 - x0
            self.setXRange(t - 0.1 * w, t + 0.9 * w, padding=0)

    def visible_range(self) -> tuple[float, float]:
        (x0, x1), _ = self.viewRange()
        return max(0.0, x0), min(self._duration, x1)

    # Ausschnitt markieren -------------------------------------------------
    def set_select_mode(self, on: bool) -> None:
        self.getViewBox().select_mode = on
        self.viewport().setCursor(QtCore.Qt.IBeamCursor if on else QtCore.Qt.ArrowCursor)

    def _drag_selection(self, a: float, b: float, finished: bool) -> None:
        if self._regions:  # beim Anpassen der Durchgänge gibt es keinen Ausschnitt
            return
        a, b = max(0.0, a), min(self._duration, b)
        if b - a >= MIN_SELECTION_S:
            self.set_selection(a, b)
        elif finished:
            self.clear_selection()

    def set_selection(self, a: float, b: float) -> None:
        self._has_selection = True
        self._selection.show()
        self._selection.setRegion((a, b))
        self.selectionChanged.emit()

    def clear_selection(self) -> None:
        if self._has_selection:
            self._has_selection = False
            self._selection.hide()
            self.selectionChanged.emit()

    def selection(self) -> tuple[float, float] | None:
        """Markierter Ausschnitt in Sekunden, None ohne Markierung."""
        if not self._has_selection:
            return None
        a, b = (float(v) for v in self._selection.getRegion())
        return (a, b) if b - a >= MIN_SELECTION_S else None

    # Durchgänge von Hand anpassen ----------------------------------------
    REGION_BRUSH = (251, 133, 0, 45)
    SELECTED_BRUSH = (251, 133, 0, 110)

    def _set_markers_visible(self, on: bool) -> None:
        for it in self._items + self._labels:
            it.setVisible(on)
        if on:
            self._update_label_visibility()

    def begin_edit(self, ranges: list[tuple[float, float]]) -> None:
        self.end_edit()
        self.clear_selection()
        self._set_markers_visible(False)  # Marker würden die Bereiche verdecken
        for a, b in ranges:
            self.add_region(a, b)
        self.zoom_all()

    def add_region(self, a: float, b: float) -> None:
        r = pg.LinearRegionItem((a, b), movable=True, brush=pg.mkBrush(*self.REGION_BRUSH),
                                pen=pg.mkPen("#fb8500", width=2))
        r.setZValue(15)
        r.sigRegionChanged.connect(lambda reg=r: self._select_region(reg))
        self.addItem(r)
        self._regions.append(r)
        self._select_region(r)

    def _select_region(self, r) -> None:
        self._selected_region = r
        for reg in self._regions:
            reg.setBrush(pg.mkBrush(*(self.SELECTED_BRUSH if reg is r else self.REGION_BRUSH)))
            reg.update()

    def remove_selected_region(self) -> bool:
        r = self._selected_region
        if r is None or r not in self._regions:
            return False
        self.removeItem(r)
        self._regions.remove(r)
        self._selected_region = None
        if self._regions:
            self._select_region(self._regions[-1])
        return True

    def edit_ranges(self) -> list[tuple[float, float]]:
        return sorted(tuple(float(v) for v in r.getRegion()) for r in self._regions)

    def is_editing(self) -> bool:
        return bool(self._regions)

    def end_edit(self) -> None:
        for r in self._regions:
            self.removeItem(r)
        self._regions = []
        self._selected_region = None
        self._set_markers_visible(True)

    # Navigation -----------------------------------------------------------
    def zoom_to(self, t0: float, t1: float) -> None:
        self.setXRange(t0, t1, padding=0)
        self._update_label_visibility()

    def zoom_all(self) -> None:
        self.setXRange(0, max(self._duration, 1.0), padding=0.01)

    def zoom_take(self) -> None:
        if self._take:
            self.zoom_to(self._take.start - 0.3, self._take.end + 0.3)

    def show_slot(self, k: int, context_slots: int = 9) -> None:
        if self._take is None or k >= len(self._slot_times) or np.isnan(self._slot_times[k]):
            return
        t = self._slot_times[k]
        half = context_slots * self._take.interval_ms / 1000
        (x0, x1), _ = self.viewRange()
        if not (x0 < t < x1) or (x1 - x0) > 4 * half:
            self.zoom_to(t - half, t + half)
        self._highlight.setPos(t)
        self._highlight.show()

    def _update_label_visibility(self, *args) -> None:
        # Bei sehr weitem Herauszoomen würden sich die Nummern überlappen
        (x0, x1), _ = self.viewRange()
        width_px = max(self.width(), 1)
        interval = self._take.interval_ms / 1000 if self._take else 0.09
        if self._regions:  # beim Anpassen der Durchgänge bleiben die Marker ausgeblendet
            return
        sec_per_px = (x1 - x0) / width_px
        dense = sec_per_px * 14 > interval
        rounds_dense = sec_per_px * 30 > interval * 9
        for lbl in self._labels:
            is_round = lbl.textItem.toPlainText().startswith("R")
            lbl.setVisible(not rounds_dense if is_round else not dense)

    def _on_click(self, ev) -> None:
        vb = self.getViewBox()
        if not vb.sceneBoundingRect().contains(ev.scenePos()):
            return
        x = vb.mapSceneToView(ev.scenePos()).x()
        if self._regions:
            for r in self._regions:
                a, b = r.getRegion()
                if a <= x <= b:
                    self._select_region(r)
            return
        if self._take is None or not len(self._slot_times):
            return
        d = np.abs(self._slot_times - x)
        if np.all(np.isnan(d)):
            return
        k = int(np.nanargmin(d))
        (x0, x1), _ = self.viewRange()
        tol = max((x1 - x0) / max(self.width(), 1) * 8, 0.004)
        if d[k] <= tol:
            self.slotClicked.emit(k)
