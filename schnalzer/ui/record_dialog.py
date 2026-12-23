"""Aufnahme-Fenster: Mikrofon wählen, Pegel beobachten, aufnehmen, als WAV speichern."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf
from PySide6 import QtCore, QtWidgets

from ..audio.qt_audio import Recorder


def recordings_dir() -> Path:
    docs = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DocumentsLocation) or str(Path.home())
    d = Path(docs) / "SchnalzerPro" / "Aufnahmen"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_recording(y: np.ndarray, sr: int, folder: Path, when: datetime | None = None) -> Path:
    when = when or datetime.now()
    path = folder / f"Training_{when:%Y-%m-%d_%H-%M-%S}.wav"
    sf.write(str(path), y, sr, subtype="PCM_24")
    return path


class RecordDialog(QtWidgets.QDialog):
    """Nach dem Stoppen steht der Pfad der gespeicherten WAV-Datei in ``saved_path``."""

    def __init__(self, parent=None, recorder: Recorder | None = None, folder: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("Training aufnehmen")
        self.setMinimumWidth(520)
        self.recorder = recorder or Recorder(self)
        self.folder = folder
        self.saved_path: Path | None = None
        self._peak_hold = -90.0

        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.device_box = QtWidgets.QComboBox()
        default = Recorder.default_device()
        for d in Recorder.devices():
            self.device_box.addItem(d.description(), d)
            if not default.isNull() and d.id() == default.id():
                self.device_box.setCurrentIndex(self.device_box.count() - 1)
        form.addRow("Mikrofon:", self.device_box)
        lay.addLayout(form)

        self.meter = QtWidgets.QProgressBar()
        self.meter.setRange(-60, 0)
        self.meter.setValue(-60)
        self.meter.setFormat("–")
        self.meter.setTextVisible(True)
        lay.addWidget(self.meter)

        self.clip_label = QtWidgets.QLabel("")
        self.clip_label.setStyleSheet("color:#cf222e; font-weight:bold")
        lay.addWidget(self.clip_label)

        self.time_label = QtWidgets.QLabel("00:00")
        f = self.time_label.font()
        f.setPointSize(22)
        f.setBold(True)
        self.time_label.setFont(f)
        self.time_label.setAlignment(QtCore.Qt.AlignCenter)
        lay.addWidget(self.time_label)

        hint = QtWidgets.QLabel(
            "Tipp: Einfach die ganze Probe durchlaufen lassen, auch mit mehreren Durchgängen und Pausen. "
            "Das Programm findet die Durchgänge danach selbst.\n"
            "Mikrofon so weit weg stellen bzw. so leise einstellen, dass die lautesten Knaller unter −3 dB bleiben."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#57606a")
        lay.addWidget(hint)

        bb = QtWidgets.QHBoxLayout()
        self.btn_start = QtWidgets.QPushButton("● Aufnahme starten")
        self.btn_start.setStyleSheet("font-weight:bold")
        self.btn_start.clicked.connect(self.toggle)
        self.btn_cancel = QtWidgets.QPushButton("Abbrechen")
        self.btn_cancel.clicked.connect(self.reject)
        bb.addWidget(self.btn_start, 1)
        bb.addWidget(self.btn_cancel)
        lay.addLayout(bb)

        if self.device_box.count() == 0:
            self.btn_start.setEnabled(False)
            self.clip_label.setText("Kein Mikrofon gefunden. Bitte ein Mikrofon anschließen und das Fenster neu öffnen.")

        self.recorder.level.connect(self._level)
        self.recorder.failed.connect(self._failed)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._update_time)

    def toggle(self) -> None:
        if self.recorder.is_recording():
            self.finish()
        else:
            dev = self.device_box.currentData()
            if self.recorder.start(dev):
                self.btn_start.setText("■ Aufnahme beenden und auswerten")
                self.device_box.setEnabled(False)
                self.btn_cancel.setText("Verwerfen")
                self._timer.start()

    def finish(self) -> None:
        self._timer.stop()
        y = self.recorder.stop()
        if len(y) < self.recorder.sample_rate:  # weniger als 1 s
            QtWidgets.QMessageBox.warning(self, "Aufnahme zu kurz", "Es wurde (fast) nichts aufgenommen.")
            self.reject()
            return
        self.saved_path = save_recording(y, self.recorder.sample_rate, self.folder or recordings_dir())
        self.accept()

    def reject(self) -> None:
        self._timer.stop()
        if self.recorder.is_recording():
            if QtWidgets.QMessageBox.question(self, "Aufnahme verwerfen?",
                                              "Die laufende Aufnahme wird nicht gespeichert. Wirklich verwerfen?") \
                    != QtWidgets.QMessageBox.Yes:
                self._timer.start()
                return
            self.recorder.stop()
        super().reject()

    def _level(self, db: float, clipped: bool) -> None:
        self._peak_hold = max(db, self._peak_hold - 1.5)
        v = int(max(-60, min(0, self._peak_hold)))
        self.meter.setValue(v)
        self.meter.setFormat(f"{self._peak_hold:.0f} dB")
        color = "#cf222e" if self._peak_hold > -3 else ("#d4a72c" if self._peak_hold > -10 else "#2da44e")
        self.meter.setStyleSheet(f"QProgressBar::chunk {{ background:{color}; }}")
        if clipped or self.recorder.clipped_total:
            self.clip_label.setText("Übersteuert! Mikrofon weiter weg stellen oder Aufnahmepegel in Windows senken.")

    def _update_time(self) -> None:
        s = int(self.recorder.duration_s())
        self.time_label.setText(f"{s // 60:02d}:{s % 60:02d}")

    def _failed(self, msg: str) -> None:
        QtWidgets.QMessageBox.critical(self, "Aufnahme nicht möglich", msg)
