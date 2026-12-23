"""Erzeugt das Startbild, das PyInstaller beim Entpacken der .exe anzeigt."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui  # noqa: E402

app = QtGui.QGuiApplication([])
img = QtGui.QImage(460, 160, QtGui.QImage.Format_RGB32)
img.fill(QtGui.QColor("#0969da"))
p = QtGui.QPainter(img)
p.setPen(QtGui.QColor("white"))
f = QtGui.QFont()
f.setPixelSize(30)
f.setBold(True)
p.setFont(f)
p.drawText(img.rect().adjusted(0, -20, 0, 0), QtCore.Qt.AlignCenter, "Schnalzer Pro")
f.setPixelSize(15)
f.setBold(False)
p.setFont(f)
p.drawText(img.rect().adjusted(0, 60, 0, 0), QtCore.Qt.AlignCenter, "wird gestartet …")
p.end()
img.save(sys.argv[1])
