"""Rauchtest der Oberfläche ohne Bildschirm (Qt offscreen)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from schnalzer.evaluation.rules import Fault  # noqa: E402
from schnalzer.pipeline import analyze_signal  # noqa: E402
from schnalzer.storage.db import Database  # noqa: E402
from synth import SR, make_pass  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_hauptfenster_zeigt_auswertung(app):
    from schnalzer.ui.main_window import MainWindow

    db = Database(":memory:")
    w = MainWindow(db)
    db.set_member_names(w.pass_id, ["Sepp"] + [""] * 8)
    x, _ = make_pass(takes=2, offsets_ms={30: 35.0}, missing={50})
    res = analyze_signal(x, SR)
    w.show_result("test.wav", x, SR, res)

    assert w.take_box.count() == 2
    assert w.history.rowCount() == 1  # automatisch gespeichert
    assert w.table.item(0, 0).text() == "Nr. 1 · Sepp"
    # Raster: Platz 30 = Runde 4, Nr. 4 zu spät; Platz 50 = Runde 6, Nr. 6 fehlt
    assert w.grid.item(3, 3).text() == "S"
    assert w.grid.item(5, 5).text() == "X"
    assert "zu spät" in w.take.slots[30].fault.value

    w.select_slot(30)
    assert "Runde 4" in w.detail.text()
    assert w.grid.currentRow() == 3 and w.grid.currentColumn() == 3

    w.take_box.setCurrentIndex(1)
    assert w.take is res.takes[1]
    assert w.take.slots[30].fault == Fault.LATE
    w.close()


def test_aufnahme_ohne_pass(app):
    import numpy as np

    from schnalzer.ui.main_window import MainWindow

    w = MainWindow(Database(":memory:"))
    x = np.zeros(SR * 2, dtype=np.float32)
    w.show_result("stille.wav", x, SR, analyze_signal(x, SR))
    assert w.take is None
    assert w.history.rowCount() == 0
    assert "keine vollständige Pass" in w.summary.text()
    w.close()
