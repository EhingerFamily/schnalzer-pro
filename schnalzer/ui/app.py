"""Startpunkt der Windows-Oberfläche: ``schnalzer-pro`` oder ``python -m schnalzer.ui``."""

from __future__ import annotations

import faulthandler
import os
import sys
import time
import traceback
from pathlib import Path

from PySide6 import QtCore, QtWidgets

_log = None
_t0 = time.monotonic()


def log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    d = Path(base) / "SchnalzerPro" if base else Path.home() / ".schnalzer-pro"
    d.mkdir(parents=True, exist_ok=True)
    return d / "start.log"


def log(msg: str) -> None:
    if _log:
        _log.write(f"[{time.monotonic() - _t0:7.2f} s] {msg}\n")
        _log.flush()


def _setup_logging() -> None:
    """Startprotokoll. Bei einem Fenster-Programm ohne Konsole sind stdout/stderr leer."""
    global _log
    try:
        _log = open(log_path(), "w", encoding="utf-8", buffering=1)
    except OSError:
        return
    if sys.stdout is None:
        sys.stdout = _log
    if sys.stderr is None:
        sys.stderr = _log
    faulthandler.enable(file=_log)
    # Hängt der Start länger als 60 s, wird festgehalten, wo das Programm steht
    faulthandler.dump_traceback_later(60, repeat=False, file=_log)
    log(f"Schnalzer Pro startet, Python {sys.version.split()[0]}, {sys.platform}, frozen={getattr(sys, 'frozen', False)}")


def _excepthook(exc_type, exc, tb) -> None:
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    log("Unbehandelter Fehler:\n" + text)
    try:
        QtWidgets.QMessageBox.critical(
            None, "Schnalzer Pro – Fehler",
            f"Es ist ein Fehler aufgetreten:\n\n{exc}\n\nDetails stehen in:\n{log_path()}",
        )
    except Exception:  # noqa: BLE001
        pass


def _close_pyinstaller_splash() -> None:
    """Das Startbild der .exe (während des Entpackens) schließen, sobald Qt übernimmt."""
    try:
        import pyi_splash  # nur in der gebauten .exe vorhanden

        pyi_splash.close()
    except Exception:  # noqa: BLE001
        pass


def _splash() -> QtWidgets.QSplashScreen:
    """Sofort sichtbares Startbild, solange die Rechenbibliotheken geladen werden."""
    from PySide6 import QtGui

    pm = QtGui.QPixmap(460, 160)
    pm.fill(QtGui.QColor("#0969da"))
    p = QtGui.QPainter(pm)
    p.setPen(QtGui.QColor("white"))
    f = QtGui.QFont()
    f.setPointSize(22)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect().adjusted(0, -20, 0, 0), QtCore.Qt.AlignCenter, "Schnalzer Pro")
    f.setPointSize(11)
    f.setBold(False)
    p.setFont(f)
    p.drawText(pm.rect().adjusted(0, 60, 0, 0), QtCore.Qt.AlignCenter, "wird gestartet …")
    p.end()
    sp = QtWidgets.QSplashScreen(pm)
    sp.show()
    QtWidgets.QApplication.processEvents()
    _close_pyinstaller_splash()
    log("Startbild angezeigt")
    return sp


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    _setup_logging()
    sys.excepthook = _excepthook
    QtCore.qInstallMessageHandler(lambda mode, ctx, msg: log(f"Qt: {msg}"))
    log("QApplication wird erzeugt")
    app = QtWidgets.QApplication(argv)
    app.setApplicationName("Schnalzer Pro")
    app.setOrganizationName("SchnalzerPro")
    app.setStyle("Fusion")
    log(f"Qt-Plattform: {app.platformName()}")
    splash = _splash() if "--smoke-test" not in argv else None
    from .main_window import MainWindow  # erst nach QApplication importieren

    log("Hauptfenster-Modul geladen")

    if "--smoke-test" in argv:
        # Startprobe für den automatischen Build: Fenster aufbauen, Analyse rechnen, beenden
        import numpy as np

        from ..pipeline import analyze_signal
        from ..storage.db import Database

        win = MainWindow(Database(":memory:"))
        sr = 44100
        x = np.zeros(sr * 12, dtype=np.float32)
        rng = np.random.default_rng(0)
        for k in range(99):
            i = int((1.0 + k * 0.088) * sr)
            x[i : i + 300] += (rng.standard_normal(300) * np.exp(-np.arange(300) / 60)).astype(np.float32) * 0.5
        res = analyze_signal(x, sr)
        win.show_result("smoke.wav", x, sr, res, save=False)
        win.show()
        ok = len(res.takes) == 1 and sum(s.time is not None for s in res.takes[0].slots) == 99
        _close_pyinstaller_splash()
        QtCore.QTimer.singleShot(500, app.quit)
        app.exec()
        return 0 if ok else 1

    try:
        win = MainWindow()
    except Exception:
        _excepthook(*sys.exc_info())
        return 1
    log(f"Hauptfenster erzeugt, Datenbank: {win.db.path}")
    try:
        from PySide6 import QtMultimedia

        log("Mikrofone: " + ", ".join(d.description() for d in QtMultimedia.QMediaDevices.audioInputs()))
        log("Lautsprecher: " + ", ".join(d.description() for d in QtMultimedia.QMediaDevices.audioOutputs()))
    except Exception as e:  # noqa: BLE001
        log(f"Audiogeräte nicht abfragbar: {e}")
    win.show()
    if splash:
        splash.finish(win)
    win.raise_()
    win.activateWindow()
    log(f"Fenster angezeigt: sichtbar={win.isVisible()}, Position={win.pos().x()},{win.pos().y()}")
    QtCore.QTimer.singleShot(0, lambda: (faulthandler.cancel_dump_traceback_later(), log("Ereignisschleife läuft")))
    files = [a for a in argv[1:] if not a.startswith("-")]
    if files:
        win.open_file(files[0])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
