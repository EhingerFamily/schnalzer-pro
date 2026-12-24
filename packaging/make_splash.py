"""Erzeugt das Startbild, das PyInstaller beim Entpacken der .exe anzeigt."""

import os
import sys

if sys.platform != "win32":  # unter Windows kennt „offscreen“ keine Schriften, der Titel bestünde aus Kästchen
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtGui  # noqa: E402

from schnalzer.ui.startbild import render  # noqa: E402

app = QtGui.QGuiApplication([])
if not render().save(sys.argv[1]):
    sys.exit(f"Startbild konnte nicht gespeichert werden: {sys.argv[1]}")
