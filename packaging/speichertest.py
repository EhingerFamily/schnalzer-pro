"""Prüft unter Windows, dass „Durchgang als WAV speichern“ mit dem echten Windows-Dialog funktioniert.

Klickt die Aktion im Hauptfenster an, bestätigt den Speichern-Dialog von außen und
kontrolliert die geschriebene Datei. Aufruf: ``python packaging/speichertest.py``.
"""

import ctypes
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from PySide6 import QtCore, QtWidgets

from schnalzer.pipeline import analyze_signal
from schnalzer.storage.db import Database
from schnalzer.ui.main_window import MainWindow, move_to_trash

WM_COMMAND, IDOK, SR = 0x0111, 1, 44100
seen = []


def confirm_dialog() -> None:
    """Wartet auf den Windows-Dialog und drückt „Speichern“."""
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    for _ in range(60):
        time.sleep(0.5)
        hwnd = user32.FindWindowW("#32770", "Durchgang speichern")  # Klasse der Windows-Dialoge
        if hwnd:
            seen.append(hwnd)
            time.sleep(1)
            user32.PostMessageW(hwnd, WM_COMMAND, IDOK, 0)
            return


def close_message() -> None:
    box = app.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        print("Meldung:", box.text())
        box.accept()


app = QtWidgets.QApplication([])
folder = Path(tempfile.mkdtemp()) / "Müller Aufnahmen"
folder.mkdir()
x = np.zeros(SR * 12, dtype=np.float32)
rng = np.random.default_rng(0)
for k in range(99):
    i = int((1.0 + k * 0.088) * SR)
    x[i : i + 300] += (rng.standard_normal(300) * np.exp(-np.arange(300) / 60)).astype(np.float32) * 0.5
win = MainWindow(Database(":memory:"))
win.show_result(str(folder / "Probe.wav"), x, SR, analyze_signal(x, SR))
win.show()

timer = QtCore.QTimer()
timer.timeout.connect(close_message)
timer.start(500)
threading.Thread(target=confirm_dialog, daemon=True).start()
QtCore.QTimer.singleShot(500, win.act_export.trigger)
QtCore.QTimer.singleShot(45_000, app.quit)
target = folder / "Probe_Durchgang1.wav"
done = QtCore.QTimer()
done.timeout.connect(lambda: target.exists() and app.activeModalWidget() is None and app.quit())
done.start(500)
app.exec()

if not seen:
    sys.exit("Der Speichern-Dialog ist nicht erschienen")
if not target.exists():
    sys.exit(f"Keine Datei geschrieben, im Ordner liegt: {list(folder.iterdir())}")
print(f"Gespeichert: {target.name}, {sf.info(str(target)).duration:.1f} s")
if not move_to_trash(str(target)) or target.exists():
    sys.exit("Verschieben in den Papierkorb fehlgeschlagen")
print("Papierkorb funktioniert")
