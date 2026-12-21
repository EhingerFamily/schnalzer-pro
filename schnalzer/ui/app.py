"""Startpunkt der Windows-Oberfläche: ``schnalzer-pro`` oder ``python -m schnalzer.ui``."""

from __future__ import annotations

import sys

from PySide6 import QtCore, QtWidgets


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = QtWidgets.QApplication(argv)
    app.setApplicationName("Schnalzer Pro")
    app.setOrganizationName("SchnalzerPro")
    app.setStyle("Fusion")
    from .main_window import MainWindow  # erst nach QApplication importieren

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
        QtCore.QTimer.singleShot(500, app.quit)
        app.exec()
        return 0 if ok else 1

    win = MainWindow()
    win.show()
    files = [a for a in argv[1:] if not a.startswith("-")]
    if files:
        win.open_file(files[0])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
