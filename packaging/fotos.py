"""Fasst die Bildschirmfotos des Fenstertests zusammen: jede Stufe des Startbilds und das Fenster."""

import glob
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui  # noqa: E402

COLS, W = 2, 720

app = QtGui.QGuiApplication([])
shots = []
for path in [*sorted(glob.glob("startbild-*.png")), "fenstertest.png"]:
    img = QtGui.QImage(path)
    if not img.isNull() and (not shots or img != shots[-1]):
        shots.append(img)
if not shots:
    sys.exit("Keine Bildschirmfotos gefunden")
small = [i.scaledToWidth(W, QtCore.Qt.SmoothTransformation) for i in shots]
h = max(i.height() for i in small)
out = QtGui.QImage(COLS * W, -(-len(small) // COLS) * h, QtGui.QImage.Format_RGB32)
out.fill(QtGui.QColor("white"))
p = QtGui.QPainter(out)
for k, i in enumerate(small):
    p.drawImage(k % COLS * W, k // COLS * h, i)
p.end()
if not out.save(sys.argv[1]):
    sys.exit("Bild konnte nicht gespeichert werden")
