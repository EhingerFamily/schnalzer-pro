"""Startpunkt der Windows-Oberfläche: ``schnalzer-pro`` oder ``python -m schnalzer.ui``."""

from __future__ import annotations

import sys

from PySide6 import QtWidgets


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = QtWidgets.QApplication(argv)
    app.setApplicationName("Schnalzer Pro")
    app.setOrganizationName("SchnalzerPro")
    app.setStyle("Fusion")
    from .main_window import MainWindow  # erst nach QApplication importieren

    win = MainWindow()
    win.show()
    files = [a for a in argv[1:] if not a.startswith("-")]
    if files:
        win.open_file(files[0])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
