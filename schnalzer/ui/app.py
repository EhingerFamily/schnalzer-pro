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
_startbild: Startbild | None = None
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
    if _startbild:
        _startbild.close()  # liegt sonst über der Fehlermeldung
    try:
        QtWidgets.QMessageBox.critical(
            None, "Schnalzer Pro – Fehler",
            f"Es ist ein Fehler aufgetreten:\n\n{exc}\n\nDetails stehen in:\n{log_path()}",
        )
    except Exception:  # noqa: BLE001
        pass


class Startbild:
    """Der Schnalzer beim Laden; der Spruch darunter wächst mit jedem Schritt.

    In der .exe ist das Bild schon beim Entpacken zu sehen (PyInstaller) und bleibt einfach
    stehen. Beim Start aus Python zeigt Qt dasselbe Bild.
    """

    DONE = 4  # letzter Schritt: der ganze Spruch steht da

    def __init__(self):
        self._pyi = None
        self._qt = None
        try:
            import pyi_splash  # nur in der gebauten .exe vorhanden

            if pyi_splash.is_alive():
                self._pyi = pyi_splash
        except Exception:  # noqa: BLE001
            pass

    def show(self) -> None:
        if self._pyi is None:
            from .startbild import QtStartbild

            self._qt = QtStartbild()
            self._qt.show()
        log(f"Startbild angezeigt ({'PyInstaller' if self._pyi else 'Qt'})")

    def step(self, n: int) -> None:
        try:
            if self._pyi:
                self._pyi.update_text(f"schritt {n}")
            elif self._qt:
                self._qt.step(n)
                QtWidgets.QApplication.processEvents()
        except Exception as e:  # noqa: BLE001 - am Startbild darf der Start nicht scheitern
            log(f"Startbild: {e}")

    def close(self) -> None:
        try:
            if self._pyi:
                self._pyi.close()
            if self._qt:
                self._qt.close()
        except Exception as e:  # noqa: BLE001
            log(f"Startbild: {e}")
        self._pyi = self._qt = None


def main(argv: list[str] | None = None) -> int:
    global _startbild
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
    _startbild = splash = Startbild()
    if "--smoke-test" not in argv:
        splash.show()
        splash.step(1)
        import scipy.signal  # noqa: F401 - die großen Rechenbibliotheken zuerst

        splash.step(2)
    from .main_window import MainWindow  # erst nach QApplication importieren

    log("Hauptfenster-Modul geladen")
    splash.step(3)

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
        splash.close()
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
    splash.step(Startbild.DONE)
    time.sleep(0.9)  # kurz stehen lassen, damit man den ganzen Spruch lesen kann
    win.show()
    splash.close()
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
