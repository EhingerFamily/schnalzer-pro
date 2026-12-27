"""Reiter „Lautstärke“: Mittelwert je Schnalzer als Tabelle und Diagramm."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..evaluation.levels import MAX_CLIPPED, LevelOverview, PositionLevel
from .style import fmt, schnalzer_label

INK, MUTED, SINGLE, WARN = "#24292f", "#57606a", "#b8c0c8", "#bc4c00"


def misplaced_text(p: PositionLevel, names: list[str]) -> str:
    diff = p.mean_db - p.target_db
    return (f"{schnalzer_label(p.position, names)} ist im Mittel {abs(diff):.0f} dB "
            f"{'lauter' if diff > 0 else 'leiser'} als für diesen Platz üblich "
            f"und passt von der Lautstärke eher auf Platz {p.suggested}.")


def verdict_lines(o: LevelOverview, names: list[str]) -> list[str]:
    """Einschätzung in Worten: wer fällt aus der Reihe, steigt die Lautstärke an, sind die Werte brauchbar?"""
    lines = [misplaced_text(p, names) for p in o.misplaced]
    if o.flat:
        lines.append(f"Die Lautstärke steigt von Nr. 1 bis Nr. {o.positions[-1].position} insgesamt kaum an.")
    elif o.slope_db is not None and not lines:
        lines.append(f"Die Lautstärke steigt nach hinten an, im Schnitt {o.slope_db:.1f} dB je Platz. "
                     "Niemand fällt deutlich aus der Reihe.")
    clipped = [p.position for p in o.positions if p.clipped > MAX_CLIPPED]
    if clipped:
        lines.append(f"Übersteuert: Bei Nr. {', '.join(map(str, clipped))} ist der Mittelwert zu niedrig gemessen, "
                     "deshalb gibt es dort keinen Hinweis zum Platz.")
    return lines


class LevelsView(QtWidgets.QWidget):
    COLS = ["Schnalzer", "Mittel dB", "Soll dB", "Diff. dB", "Passt zu", "Rang", "± dB"]
    TIPS = [
        "", "Mittlere Lautstärke der gehörten Knaller aus den 11 Runden (dBFS, näher an 0 = lauter)",
        "Gleichmäßig ansteigende Linie durch die Mittelwerte dieser Pass", "Mittelwert minus Soll",
        "Nur ausgefüllt, wenn die Lautstärke deutlich zu einem anderen Platz passt",
        "1 = leisester, 9 = lautester", "So stark schwankt die Lautstärke von Runde zu Runde",
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.verdict = QtWidgets.QLabel()
        self.verdict.setWordWrap(True)
        self.verdict.setTextFormat(QtCore.Qt.PlainText)

        self.table = QtWidgets.QTableWidget(9, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        for c, tip in enumerate(self.TIPS):
            self.table.horizontalHeaderItem(c).setToolTip(tip)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.table.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)

        self.plot = pg.PlotWidget()
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.showGrid(x=False, y=True, alpha=0.12)
        self.plot.setLabel("left", "Lautstärke (dBFS)")
        self.plot.getAxis("bottom").setTicks([[(p, str(p)) for p in range(1, 10)]])
        self.plot.setLabel("bottom", "Schnalzer Nr.")
        self.plot.setXRange(0.6, 9.4, padding=0)

        legend = QtWidgets.QLabel(
            f'<span style="color:{INK}">●</span> Mittelwert &nbsp; <span style="color:{SINGLE}">●</span> einzeln &nbsp; '
            f'<span style="color:{MUTED}">- - -</span> Soll &nbsp; <span style="color:{WARN}">◆</span> anderer Platz?'
        )
        legend.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        chart = QtWidgets.QWidget()
        cl = QtWidgets.QVBoxLayout(chart)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.plot, 1)
        cl.addWidget(legend)

        split = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        split.addWidget(self.table)
        split.addWidget(chart)
        split.setSizes([500, 430])
        hint = QtWidgets.QLabel("Vergleichbar nur, wenn das Mikrofon von allen etwa gleich weit weg steht.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{MUTED}")
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(self.verdict)
        lay.addWidget(split, 1)
        lay.addWidget(hint)

    def clear(self) -> None:
        self.verdict.clear()
        self.table.clearContents()
        self.plot.clear()

    def show_levels(self, o: LevelOverview, names: list[str]) -> None:
        self.clear()
        self.verdict.setText("\n".join(verdict_lines(o, names)))
        for i, p in enumerate(o.positions):
            diff = None if p.mean_db is None or p.target_db is None else p.mean_db - p.target_db
            vals = [schnalzer_label(p.position, names), fmt(p.mean_db, 1), fmt(p.target_db, 1),
                    fmt(diff, 1, sign=True), f"Platz {p.suggested}" if p.suggested else "",
                    str(p.rank or "–"), fmt(p.sd_db, 1)]
            for c, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(v)
                if c:
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                if p.suggested:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                    it.setForeground(QtGui.QColor(WARN))
                self.table.setItem(i, c, it)
        for i in range(len(o.positions), 9):  # Probe zu acht
            self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(f"Nr. {i + 1} · frei"))
        self._draw(o, names)

    def _draw(self, o: LevelOverview, names: list[str]) -> None:
        heard = [p for p in o.positions if p.mean_db is not None]
        if not heard:
            return
        xs = np.concatenate([np.full(len(p.levels_db), p.position) for p in heard]).astype(float)
        ys = np.concatenate([p.levels_db for p in heard])
        self.plot.addItem(pg.ScatterPlotItem(xs, ys, size=5, pen=None, brush=SINGLE))
        target = [p for p in o.positions if p.target_db is not None]
        if target:
            self.plot.plot([p.position for p in target], [p.target_db for p in target],
                           pen=pg.mkPen(MUTED, width=1.5, style=QtCore.Qt.DashLine))
        self.plot.plot([p.position for p in heard], [p.mean_db for p in heard], pen=pg.mkPen(INK, width=2))
        self.plot.addItem(pg.ScatterPlotItem(
            [p.position for p in heard], [p.mean_db for p in heard], size=[15 if p.suggested else 11 for p in heard],
            symbol=["d" if p.suggested else "o" for p in heard], pen=pg.mkPen("w", width=2),
            brush=[pg.mkBrush(WARN if p.suggested else INK) for p in heard],
            data=heard, hoverable=True, hoverPen=pg.mkPen(MUTED, width=2),
            tip=lambda x, y, data: f"{schnalzer_label(data.position, names)}\nMittelwert {y:.1f} dB\nSoll {data.target_db:.1f} dB",
        ))
        # Einzelne Ausreißer nach unten sollen das Diagramm nicht zusammendrücken
        lo = min(float(np.percentile(ys, 3)), min(p.mean_db for p in heard))
        self.plot.setYRange(lo - 1, float(ys.max()) + 1, padding=0)
