"""Hauptfenster von Schnalzer Pro."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

import soundfile as sf

from ..audio.io import load_audio
from ..audio.qt_audio import Player
from ..evaluation.rules import Fault, SlotResult, TakeResult
from ..evaluation.scoring import estimate_score
from ..pipeline import AnalysisResult, analyze_signal
from ..storage.db import Database
from .style import COLORS, LABELS, SYMBOLS, fmt, schnalzer_label, slot_color, slot_key
from .waveform import WaveformView

AUDIO_FILTER = "Audiodateien (*.wav *.mp3 *.flac *.ogg);;Alle Dateien (*)"


class AnalysisWorker(QtCore.QObject):
    """Lädt und analysiert eine Datei im Hintergrund, damit das Fenster bedienbar bleibt."""

    finished = QtCore.Signal(object, object, int, object)  # pfad, signal, rate, ergebnis
    failed = QtCore.Signal(str, str)

    def __init__(self, path: str, take_ranges=None, x: np.ndarray | None = None, sr: int | None = None):
        super().__init__()
        self.path = path
        self.take_ranges = take_ranges
        self.x, self.sr = x, sr

    @QtCore.Slot()
    def run(self) -> None:
        try:
            if self.x is None:
                x, sr = load_audio(self.path)
            else:
                x, sr = self.x, self.sr
            res = analyze_signal(x, sr, take_ranges=self.take_ranges)
            self.finished.emit(self.path, x, sr, res)
        except Exception as e:  # noqa: BLE001 - jeder Fehler soll im Fenster ankommen
            self.failed.emit(self.path, str(e))


class NamesDialog(QtWidgets.QDialog):
    def __init__(self, pass_name: str, names: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Schnalzer der Pass {pass_name}")
        form = QtWidgets.QFormLayout(self)
        self.edits = []
        for p in range(1, 10):
            e = QtWidgets.QLineEdit(names[p - 1])
            e.setPlaceholderText("Name")
            form.addRow(f"Nr. {p}", e)
            self.edits.append(e)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def names(self) -> list[str]:
        return [e.text().strip() for e in self.edits]


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, db: Database | None = None):
        super().__init__()
        self.db = db or Database()
        self.setWindowTitle("Schnalzer Pro")
        self.resize(1400, 900)
        self.result: AnalysisResult | None = None
        self.audio_path: str | None = None
        self.take: TakeResult | None = None
        self._thread: QtCore.QThread | None = None
        self._save_next = True
        self._pending_training: int | None = None
        self._reanalysing = False
        self.training_id: int | None = None
        self.x: np.ndarray | None = None
        self.sr = 44100
        self.player = Player(self)
        self.player.positionChanged.connect(self.wave_playhead)
        self.player.playingChanged.connect(self._playing_changed)

        self._build_toolbar()
        self._build_central()
        self._build_history_dock()
        self.statusBar().showMessage("Aufnahme öffnen (Strg+O), um eine Pass auszuwerten.")
        self._reload_passes()

    # Aufbau ---------------------------------------------------------------
    def _build_toolbar(self) -> None:
        tb = self.addToolBar("Werkzeuge")
        tb.setMovable(False)
        tb.setToolButtonStyle(QtCore.Qt.ToolButtonTextOnly)
        self.act_open = QtGui.QAction("Aufnahme öffnen …", self)
        self.act_open.setShortcut(QtGui.QKeySequence.Open)
        self.act_open.triggered.connect(self.open_dialog)
        tb.addAction(self.act_open)
        tb.addSeparator()
        tb.addWidget(QtWidgets.QLabel(" Pass: "))
        self.pass_box = QtWidgets.QComboBox()
        self.pass_box.setMinimumWidth(160)
        self.pass_box.currentIndexChanged.connect(self._pass_changed)
        tb.addWidget(self.pass_box)
        act_names = QtGui.QAction("Schnalzer benennen …", self)
        act_names.triggered.connect(self.edit_names)
        tb.addAction(act_names)
        act_new_pass = QtGui.QAction("Neue Pass …", self)
        act_new_pass.triggered.connect(self.new_pass)
        tb.addAction(act_new_pass)
        tb.addSeparator()
        tb.addWidget(QtWidgets.QLabel(" Durchgang: "))
        self.take_box = QtWidgets.QComboBox()
        self.take_box.setMinimumWidth(130)
        self.take_box.currentIndexChanged.connect(self._take_changed)
        tb.addWidget(self.take_box)
        tb.addSeparator()
        a = QtGui.QAction("Ganzer Durchgang", self)
        a.triggered.connect(lambda: self.wave.zoom_take())
        tb.addAction(a)
        a = QtGui.QAction("Ganze Aufnahme", self)
        a.triggered.connect(lambda: self.wave.zoom_all())
        tb.addAction(a)

        # Zweite Zeile: Aufnehmen, Abspielen, Durchgänge
        self.addToolBarBreak()
        tb2 = self.addToolBar("Aufnahme und Wiedergabe")
        tb2.setMovable(False)
        tb2.setToolButtonStyle(QtCore.Qt.ToolButtonTextOnly)
        self.act_record = QtGui.QAction("● Aufnehmen …", self)
        self.act_record.setShortcut("Ctrl+R")
        self.act_record.triggered.connect(self.record)
        tb2.addAction(self.act_record)
        tb2.addSeparator()
        self.act_play = QtGui.QAction("▶ Abspielen", self)
        self.act_play.setShortcut(QtCore.Qt.Key_Space)
        self.act_play.setToolTip("Spielt den sichtbaren Ausschnitt der Wellenform ab (Leertaste)")
        self.act_play.triggered.connect(self.toggle_play)
        tb2.addAction(self.act_play)
        tb2.addWidget(QtWidgets.QLabel(" Tempo: "))
        self.speed_box = QtWidgets.QComboBox()
        for label, v in [("Original", 1.0), ("75 %", 0.75), ("50 %", 0.5), ("25 %", 0.25)]:
            self.speed_box.addItem(label, v)
        self.speed_box.setToolTip(
            "Langsamer abspielen: Jeder Knaller klingt original, nur die Abstände werden gedehnt.\n"
            "So hört man, wer zu früh oder zu spät kommt."
        )
        tb2.addWidget(self.speed_box)
        tb2.addSeparator()
        self.act_edit = QtGui.QAction("Durchgänge anpassen", self)
        self.act_edit.setCheckable(True)
        self.act_edit.setToolTip("Orange Bereiche verschieben oder in der Breite ziehen, dann „Übernehmen“")
        self.act_edit.toggled.connect(self._toggle_edit_mode)
        tb2.addAction(self.act_edit)
        self.act_add_take = QtGui.QAction("+ Durchgang", self)
        self.act_add_take.triggered.connect(self._add_take_region)
        self.act_del_take = QtGui.QAction("– Markierten entfernen", self)
        self.act_del_take.triggered.connect(lambda: self.wave.remove_selected_region())
        self.act_apply_takes = QtGui.QAction("✓ Übernehmen und neu auswerten", self)
        self.act_apply_takes.triggered.connect(lambda: self._end_edit_mode(apply=True))
        for a in (self.act_add_take, self.act_del_take, self.act_apply_takes):
            tb2.addAction(a)
            a.setVisible(False)
        tb2.addSeparator()
        self.act_export = QtGui.QAction("Durchgang als WAV speichern …", self)
        self.act_export.triggered.connect(self.export_take)
        tb2.addAction(self.act_export)

    def _build_central(self) -> None:
        self.summary = QtWidgets.QLabel()
        self.summary.setTextFormat(QtCore.Qt.RichText)
        self.summary.setWordWrap(True)
        self.summary.setContentsMargins(8, 6, 8, 6)

        self.wave = WaveformView()
        self.wave.slotClicked.connect(self.select_slot)
        self.wave.setMinimumHeight(220)

        legend = QtWidgets.QLabel(
            "  ".join(f'<span style="color:{COLORS[k]}">■</span> {LABELS[k]}' for k in LABELS)
            + '  &nbsp; <b>?</b> unsicher &nbsp; · · · nicht zugeordnet &nbsp;&nbsp; Mausrad = Zoom, Ziehen = verschieben, Klick auf Marker = Details'
        )
        legend.setContentsMargins(8, 0, 8, 4)

        top = QtWidgets.QWidget()
        tl = QtWidgets.QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.summary)
        tl.addWidget(self.wave, 1)
        tl.addWidget(legend)

        # Raster 11 Runden x 9 Schnalzer
        self.grid = QtWidgets.QTableWidget(11, 9)
        self.grid.setHorizontalHeaderLabels([str(p) for p in range(1, 10)])
        self.grid.setVerticalHeaderLabels([f"Runde {r}" for r in range(1, 12)])
        self.grid.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.grid.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.grid.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.grid.horizontalHeader().setMinimumSectionSize(24)
        self.grid.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.grid.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.grid.cellClicked.connect(lambda r, c: self.select_slot(r * 9 + c))
        grid_box = QtWidgets.QGroupBox("Raster: Runde × Schnalzer")
        QtWidgets.QVBoxLayout(grid_box).addWidget(self.grid)

        self.detail = QtWidgets.QLabel("Klick auf einen Marker oder ein Feld im Raster zeigt die Details.")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(QtCore.Qt.RichText)
        self.detail.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
        detail_box = QtWidgets.QGroupBox("Knaller")
        QtWidgets.QVBoxLayout(detail_box).addWidget(self.detail)

        left = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        left.addWidget(grid_box)
        left.addWidget(detail_box)
        left.setSizes([330, 140])

        # Einzelanalyse je Schnalzer
        cols = ["Schnalzer", "Knaller", "Pegel dBFS", "Soll-Pegel", "Abstand Vordermann",
                "Abweichung Ø", "Streuung", "früh", "spät", "fehlt", "leise"]
        self.table = QtWidgets.QTableWidget(9, len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._table_row_selected)
        table_box = QtWidgets.QGroupBox("Einzelanalyse je Schnalzer")
        tbl = QtWidgets.QVBoxLayout(table_box)
        tbl.addWidget(self.table, 3)

        self.advice = QtWidgets.QTextBrowser()
        self.advice.setOpenLinks(False)
        tbl.addWidget(QtWidgets.QLabel("<b>Was muss besser werden?</b>"))
        tbl.addWidget(self.advice, 2)
        self.notes = QtWidgets.QLabel()
        self.notes.setWordWrap(True)
        self.notes.setStyleSheet("color:#57606a")
        tbl.addWidget(self.notes)

        bottom = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        bottom.addWidget(left)
        bottom.addWidget(table_box)
        bottom.setSizes([470, 930])

        main = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        main.addWidget(top)
        main.addWidget(bottom)
        main.setSizes([380, 520])
        self.setCentralWidget(main)

    def _build_history_dock(self) -> None:
        dock = QtWidgets.QDockWidget("Trainingsverlauf", self)
        dock.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable | QtWidgets.QDockWidget.DockWidgetClosable)
        self.history = QtWidgets.QTableWidget(0, 5)
        self.history.setHorizontalHeaderLabels(["Datum", "Datei", "Streuung", "Takt", "Ton"])
        self.history.verticalHeader().setVisible(False)
        self.history.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.history.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.history.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.history.horizontalHeader().setStretchLastSection(True)
        self.history.cellDoubleClicked.connect(self._open_history_row)
        self.history.setToolTip("Doppelklick öffnet das Training erneut (die Audiodatei muss noch vorhanden sein).")
        dock.setWidget(self.history)
        self.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dock)
        dock.setMinimumWidth(340)
        self.history_dock = dock

    # Passen ---------------------------------------------------------------
    def _reload_passes(self, select: str | None = None) -> None:
        current = select or self.pass_box.currentText()
        self.pass_box.blockSignals(True)
        self.pass_box.clear()
        for pid, name in self.db.passes():
            self.pass_box.addItem(name, pid)
        idx = self.pass_box.findText(current) if current else -1
        self.pass_box.setCurrentIndex(max(idx, 0))
        self.pass_box.blockSignals(False)
        self._pass_changed()

    @property
    def pass_id(self) -> int:
        return int(self.pass_box.currentData())

    def names(self) -> list[str]:
        return self.db.member_names(self.pass_id)

    def _pass_changed(self, *args) -> None:
        if self.pass_box.count() == 0:
            return
        self._reload_history()
        self._render_take()

    def edit_names(self) -> None:
        dlg = NamesDialog(self.pass_box.currentText(), self.names(), self)
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            self.db.set_member_names(self.pass_id, dlg.names())
            self._render_take()

    def new_pass(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "Neue Pass", "Name der Pass:")
        if ok and name.strip():
            self.db.ensure_pass(name.strip())
            self._reload_passes(select=name.strip())

    # Verlauf --------------------------------------------------------------
    def _reload_history(self) -> None:
        rows = self.db.trainings(self.pass_id)
        self.history.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r.created_at.replace("T", " ")[:16], Path(r.audio_path).name,
                    fmt(r.best_gap_sd_ms, 1, " ms"), str(r.timing_faults), str(r.tone_faults)]
            for c, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(v)
                it.setData(QtCore.Qt.UserRole, r.audio_path)
                it.setData(QtCore.Qt.UserRole + 1, r.id)
                if c == 2:
                    it.setToolTip(r.rating)
                self.history.setItem(i, c, it)

    def _open_history_row(self, row: int, col: int) -> None:
        path = self.history.item(row, 0).data(QtCore.Qt.UserRole)
        tid = self.history.item(row, 0).data(QtCore.Qt.UserRole + 1)
        if not Path(path).exists():
            QtWidgets.QMessageBox.warning(self, "Datei fehlt", f"Die Aufnahme wurde nicht gefunden:\n{path}")
            return
        self.open_file(path, save=False, training_id=tid, take_ranges=self.db.take_ranges(tid))

    # Laden und Analysieren -------------------------------------------------
    def open_dialog(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Aufnahme öffnen", "", AUDIO_FILTER)
        if path:
            self.open_file(path)

    def open_file(self, path: str, save: bool = True, training_id: int | None = None, take_ranges=None) -> None:
        if self._thread is not None:
            return
        self.player.stop()
        self._save_next = save
        self._pending_training = training_id
        self._reanalysing = False
        self._start_worker(AnalysisWorker(path, take_ranges), f"Analysiere {Path(path).name} …")

    def reanalyse(self, take_ranges) -> None:
        """Neu auswerten mit von Hand festgelegten Durchgängen (ohne die Datei neu zu laden)."""
        if self._thread is not None or self.x is None:
            return
        self.player.stop()
        self._reanalysing = True
        self._start_worker(AnalysisWorker(self.audio_path, take_ranges, self.x, self.sr), "Werte die Durchgänge neu aus …")

    def _start_worker(self, worker: AnalysisWorker, message: str) -> None:
        self.statusBar().showMessage(message)
        self.act_open.setEnabled(False)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        self._thread = QtCore.QThread(self)
        self._worker = worker
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._analysis_done)
        self._worker.failed.connect(self._analysis_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._thread_cleanup)
        self._thread.start()

    def _thread_cleanup(self) -> None:
        QtWidgets.QApplication.restoreOverrideCursor()
        self.act_open.setEnabled(True)
        self._thread.deleteLater()
        self._worker.deleteLater()
        self._thread = None

    def _analysis_failed(self, path: str, msg: str) -> None:
        self.statusBar().showMessage("Analyse fehlgeschlagen.")
        QtWidgets.QMessageBox.critical(self, "Analyse fehlgeschlagen", f"{Path(path).name}:\n{msg}")

    def _analysis_done(self, path: str, x: np.ndarray, sr: int, res: AnalysisResult) -> None:
        if self._reanalysing:
            ranges = res.take_ranges
            if self.training_id is None:
                self.training_id = self.db.save_training(self.pass_id, path, res)
            self.db.update_training(self.training_id, res, ranges)
            self._reload_history()
            self.show_result(path, x, sr, res, save=False, training_id=self.training_id, keep_view=True)
            return
        self.show_result(path, x, sr, res, save=self._save_next, training_id=self._pending_training)

    @staticmethod
    def _pasch_text(res: AnalysisResult) -> str:
        if not res.pasch_ranges:
            return ""
        parts = ", ".join(f"{a:.0f}–{b:.0f} s" for a, b in res.pasch_ranges)
        return f", Pasch bei {parts} (nicht bewertet)"

    def show_result(self, path: str, x: np.ndarray, sr: int, res: AnalysisResult, save: bool = True,
                    training_id: int | None = None, keep_view: bool = False) -> None:
        self.player.stop()
        self._end_edit_mode(apply=False)
        self.audio_path = path
        self.result = res
        self.x, self.sr = x, sr
        self.training_id = training_id
        self.setWindowTitle(f"Schnalzer Pro – {Path(path).name}")
        if not keep_view:
            self.wave.set_audio(x, sr)
        self.wave.set_pasch(res.pasch_ranges)
        self.take_box.blockSignals(True)
        self.take_box.clear()
        for n, t in enumerate(res.takes, 1):
            short = t.rating.split(" (")[0]
            self.take_box.addItem(f"{n}: {short} ({t.start:.0f}–{t.end:.0f} s)")
        self.take_box.blockSignals(False)
        if save and res.takes:
            self.training_id = self.db.save_training(self.pass_id, path, res)
            self._reload_history()
        if res.takes:
            self.take_box.setCurrentIndex(0)
            self._take_changed(0)
            self.statusBar().showMessage(
                f"{len(res.takes)} Durchgang/Durchgänge erkannt{self._pasch_text(res)}. Stimmt etwas nicht? „Durchgänge anpassen“."
            )
        else:
            self.take = None
            self.wave.set_take(None)
            self._render_take()
            self.statusBar().showMessage(
                f"Keine Pass erkannt{self._pasch_text(res)}. Mit „Durchgänge anpassen“ kannst du sie selbst markieren."
            )

    def _take_changed(self, idx: int) -> None:
        if not self.result or idx < 0 or idx >= len(self.result.takes):
            return
        self.take = self.result.takes[idx]
        self.wave.set_take(self.take)
        self._render_take()

    # Anzeige --------------------------------------------------------------
    def _score_html(self, take: TakeResult) -> str:
        """Geschätzter Platz und Punkte (Maßstab: Rupertigau-Preisschnalzen 2026).

        Vorn steht die Schätzung für alle Durchgänge zusammen, denn so wird im Wettbewerb
        gewertet und so ist sie am genauesten. Der gewählte Durchgang steht klein darunter.
        """
        takes = self.result.takes if self.result else [take]
        total = estimate_score(takes)
        if total is None:
            return "<br>Keine Punkteschätzung: zu wenige Knaller für einen vollständigen Durchgang."
        scope = f"{total.takes} Durchgänge zusammen" if total.takes > 1 else "ein Durchgang"
        out = (f"<br><span style='font-size:13pt'><b>Geschätzt {total.headline}</b></span> "
               f"&nbsp;Preisschnalzen 2026, {scope}<br>{total.range_text}")
        single = estimate_score([take]) if total.takes > 1 else None
        if single is not None:
            out += f"<br>Nur dieser Durchgang: {single.headline}"
        if total.unusual:
            out += "<br><i>Werte außerhalb der Referenzaufnahmen, die Schätzung ist hier besonders unsicher.</i>"
        return out

    def _render_take(self) -> None:
        t = self.take
        names = self.names() if self.pass_box.count() else [""] * 9
        if t is None:
            self.summary.setText("<b>Keine Auswertung geladen.</b>" if self.result is None else
                                 "<b>In dieser Aufnahme wurde keine vollständige Pass erkannt.</b>")
            for tbl in (self.grid, self.table):
                tbl.clearContents()
            self.advice.clear()
            self.notes.setText("")
            return
        present = sum(s.time is not None for s in t.slots)
        timing = sum(s.fault in (Fault.EARLY, Fault.LATE) for s in t.slots)
        tone = sum(s.fault in (Fault.MISSING, Fault.WEAK) for s in t.slots)
        self.summary.setText(
            f"<span style='font-size:15pt'><b>{t.rating}</b></span> &nbsp; "
            f"Knaller {present}/99 · Soll-Abstand {t.interval_ms:.0f} ms · Streuung {t.gap_sd_ms:.1f} ms · "
            f"{t.within_hint_pct:.0f} % innerhalb ±15 ms · Taktfehler {timing} · Tonfehler {tone}"
            + self._score_html(t)
        )
        for s in t.slots:
            it = QtWidgets.QTableWidgetItem(("?" if s.uncertain and s.fault == Fault.OK else SYMBOLS[s.fault]))
            it.setTextAlignment(QtCore.Qt.AlignCenter)
            col = QtGui.QColor(slot_color(s))
            if slot_key(s) == "ok" and not s.uncertain:
                col.setAlpha(60)
            else:
                col.setAlpha(170)
            it.setBackground(col)
            it.setToolTip(self._slot_text(s, names, html=False))
            self.grid.setItem(s.round - 1, s.position - 1, it)
        self.grid.setHorizontalHeaderLabels([names[p - 1] or str(p) for p in range(1, 10)])

        for i, s in enumerate(t.schnalzer):
            vals = [schnalzer_label(s.position, names), f"{s.cracks}/11", fmt(s.median_level_db, 1),
                    fmt(s.expected_level_db, 1), fmt(s.mean_gap_ms, 0, " ms"),
                    fmt(s.mean_deviation_ms, 0, " ms", sign=True), fmt(s.sd_deviation_ms, 0, " ms"),
                    str(s.early), str(s.late), str(s.missing), str(s.weak)]
            for c, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(v)
                if c in (7, 8, 9, 10) and v != "0":
                    key = [Fault.EARLY, Fault.LATE, Fault.MISSING, Fault.WEAK][c - 7]
                    it.setForeground(QtGui.QColor(COLORS[key]))
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                it.setToolTip(s.recommendation)
                self.table.setItem(i, c, it)
        advice = []
        for s in t.schnalzer:
            ok = s.recommendation.endswith("Weiter so.")
            color = COLORS["ok"] if ok else "#24292f"
            advice.append(f"<p style='margin:2px 0; color:{color}'><b>{schnalzer_label(s.position, names)}:</b> {s.recommendation}</p>")
        if t.transition:
            advice.append(f"<p style='margin:6px 0 2px 0'><b>Übergang Nr. 9 → Nr. 1:</b> {t.transition}</p>")
        self.advice.setHtml("".join(advice))
        self.notes.setText("\n".join(t.notes))

    def _table_row_selected(self) -> None:
        rows = {i.row() for i in self.table.selectedItems()}
        if self.take is None or len(rows) != 1:
            return
        p = rows.pop() + 1
        # Grid-Spalte des Schnalzers markieren, ohne die Wellenform zu verschieben
        self.grid.setCurrentCell(self.grid.currentRow() if self.grid.currentRow() >= 0 else 0, p - 1)

    def _slot_text(self, s: SlotResult, names: list[str], html: bool = True) -> str:
        b = (lambda v: f"<b>{v}</b>") if html else (lambda v: v)
        lines = [
            f"{b(schnalzer_label(s.position, names))}, Runde {s.round}",
            f"Bewertung: {b(LABELS[slot_key(s)])}" + (" (unsicher)" if s.uncertain else ""),
            f"Zeit: {fmt(s.time, 3, ' s')}",
        ]
        if s.position == 1:
            if s.slot == 0:
                lines.append("Startknall: gibt den Takt vor, kann nicht zu früh oder zu spät sein")
            lines += [
                f"Abstand zum eigenen Knall der Runde davor: {fmt(s.round_gap_ms, 0, ' ms')}",
                f"Takt-Abweichung: {fmt(s.deviation_ms, 0, ' ms', sign=True)}"
                f" (eigene Linie {fmt(s.grid_deviation_ms, 0, ' ms', sign=True)}, Rundenabstand {fmt(s.gap_deviation_ms, 0, ' ms', sign=True)})",
            ]
        else:
            lines += [
                f"Abstand zum Vordermann: {fmt(s.gap_prev_ms, 0, ' ms')}",
                f"Eigene Abweichung: {fmt(s.deviation_ms, 0, ' ms', sign=True)}"
                f" (Raster {fmt(s.grid_deviation_ms, 0, ' ms', sign=True)}, Abstand {fmt(s.gap_deviation_ms, 0, ' ms', sign=True)})",
            ]
        lines += [
            f"Pegel: {fmt(s.level_db, 1, ' dBFS')} (erwartet {fmt(s.expected_level_db, 1, ' dBFS')})"
            + (" – übersteuert" if s.clipped else ""),
        ]
        return ("<br>" if html else "\n").join(lines)

    def select_slot(self, k: int) -> None:
        if self.take is None or not (0 <= k < len(self.take.slots)):
            return
        s = self.take.slots[k]
        self.detail.setText(self._slot_text(s, self.names()))
        self.grid.setCurrentCell(s.round - 1, s.position - 1)
        self.table.selectRow(s.position - 1)
        self.wave.show_slot(k)

    # Aufnehmen -------------------------------------------------------------
    def record(self) -> None:
        from .record_dialog import RecordDialog

        self.player.stop()
        dlg = RecordDialog(self)
        if dlg.exec() == QtWidgets.QDialog.Accepted and dlg.saved_path:
            self.statusBar().showMessage(f"Gespeichert: {dlg.saved_path}")
            self.open_file(str(dlg.saved_path))

    # Abspielen -------------------------------------------------------------
    def toggle_play(self) -> None:
        if self.player.is_playing():
            self.player.stop()
            return
        if self.x is None:
            return
        a, b = self.wave.visible_range()
        if b - a < 0.05:
            return
        onsets = self.result.crack_times if self.result else []
        if not self.player.play(self.x, self.sr, a, b, float(self.speed_box.currentData()), onsets):
            QtWidgets.QMessageBox.warning(self, "Kein Lautsprecher", "Es wurde kein Audio-Ausgabegerät gefunden.")

    def wave_playhead(self, t: float) -> None:
        self.wave.set_playhead(t)

    def _playing_changed(self, playing: bool) -> None:
        self.act_play.setText("■ Stopp" if playing else "▶ Abspielen")
        if not playing:
            self.wave.set_playhead(None)

    # Durchgänge anpassen ---------------------------------------------------
    def _toggle_edit_mode(self, on: bool) -> None:
        if on:
            if self.x is None:
                self.act_edit.setChecked(False)
                return
            ranges = self.result.take_ranges if self.result else []
            self.wave.begin_edit(ranges)
            self.statusBar().showMessage(
                "Durchgänge anpassen: orange Bereiche verschieben oder an den Rändern ziehen. "
                "Klick wählt einen Bereich aus. Danach „Übernehmen und neu auswerten“."
            )
        else:
            self._end_edit_mode(apply=False)
        for a in (self.act_add_take, self.act_del_take, self.act_apply_takes):
            a.setVisible(on)

    def _add_take_region(self) -> None:
        a, b = self.wave.visible_range()
        mid = (a + b) / 2
        half = min(5.0, (b - a) / 4)
        self.wave.add_region(max(0.0, mid - half), mid + half)

    def _end_edit_mode(self, apply: bool) -> None:
        if not self.wave.is_editing() and not self.act_edit.isChecked():
            return
        ranges = self.wave.edit_ranges()
        self.wave.end_edit()
        self.act_edit.blockSignals(True)
        self.act_edit.setChecked(False)
        self.act_edit.blockSignals(False)
        for a in (self.act_add_take, self.act_del_take, self.act_apply_takes):
            a.setVisible(False)
        if apply:
            self.reanalyse(ranges)

    # Zuschneiden -----------------------------------------------------------
    def export_take(self) -> None:
        if self.x is None or not self.result or not self.result.take_ranges:
            return
        idx = max(0, self.take_box.currentIndex())
        a, b = self.result.take_ranges[idx]
        stem = Path(self.audio_path).stem if self.audio_path else "Aufnahme"
        default = str(Path(self.audio_path).with_name(f"{stem}_Durchgang{idx + 1}.wav")) if self.audio_path else ""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Durchgang speichern", default, "WAV (*.wav)")
        if path:
            sf.write(path, self.x[int(a * self.sr): int(b * self.sr)], self.sr, subtype="PCM_24")
            self.statusBar().showMessage(f"Durchgang {idx + 1} gespeichert: {path}")

    def closeEvent(self, ev) -> None:
        self.player.stop()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(5000)
        super().closeEvent(ev)
