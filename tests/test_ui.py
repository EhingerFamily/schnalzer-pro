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


def _wait_for_worker(app, w, timeout_s=30):
    import time

    t0 = time.monotonic()
    while w._thread is not None and time.monotonic() - t0 < timeout_s:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def test_durchgaenge_anpassen_und_neu_auswerten(app):
    from schnalzer.ui.main_window import MainWindow
    from test_training_session import training_recording

    db = Database(":memory:")
    w = MainWindow(db)
    x, truth = training_recording(takes=3)
    w.show_result("probe.wav", x, SR, analyze_signal(x, SR))
    assert w.take_box.count() == 3
    tid = w.training_id

    w.act_edit.setChecked(True)
    assert w.wave.is_editing() and len(w.wave.edit_ranges()) == 3
    w.wave.remove_selected_region()  # zuletzt hinzugefügter Bereich = Durchgang 3
    assert len(w.wave.edit_ranges()) == 2
    w._end_edit_mode(apply=True)
    _wait_for_worker(app, w)

    assert not w.wave.is_editing()
    assert w.take_box.count() == 2
    assert w.training_id == tid
    assert len(db.take_ranges(tid)) == 2
    assert db.trainings(w.pass_id)[0].takes == 2
    w.close()


def test_aufnahme_und_wiedergabe_ohne_geraete(app):
    from schnalzer.ui.main_window import MainWindow
    from schnalzer.ui.record_dialog import RecordDialog, save_recording

    w = MainWindow(Database(":memory:"))
    x, _ = make_pass()
    w.show_result("t.wav", x, SR, analyze_signal(x, SR))
    if not w.player.available():
        assert w.player.play(x, SR, 0, 1, 0.5, []) is False
    dlg = RecordDialog(w)
    if dlg.device_box.count() == 0:
        assert not dlg.btn_start.isEnabled()
    dlg.close()
    w.close()


def test_aufnahme_speichern(tmp_path):
    import soundfile as sf

    from schnalzer.ui.record_dialog import save_recording

    x, _ = make_pass()
    p = save_recording(x, SR, tmp_path)
    assert p.name.startswith("Training_") and p.suffix == ".wav"
    y, sr = sf.read(p, dtype="float32")
    assert sr == SR and len(y) == len(x)
    np = pytest.importorskip("numpy")
    assert np.max(np.abs(y - x)) < 1e-5


def test_punkteschaetzung_wird_angezeigt(app):
    from schnalzer.ui.main_window import MainWindow

    w = MainWindow(Database(":memory:"))
    x, _ = make_pass(takes=2, jitter_ms=12.0)
    w.show_result("test.wav", x, SR, analyze_signal(x, SR))
    assert "von 200 Punkten" in w.summary.text()
    assert "2 Durchgänge zusammen" in w.summary.text()
    w.close()


def test_player_stops_at_end_without_state_signal(app):
    """Das Ende wird über state() erkannt, ohne stateChanged (in der .exe nicht nutzbar)."""
    from PySide6 import QtCore, QtMultimedia

    from schnalzer.audio.qt_audio import Player

    class FakeSink:
        def __init__(self):
            self.state_value = QtMultimedia.QAudio.State.ActiveState
            self.stopped = False

        def processedUSecs(self):
            return 500_000

        def state(self):
            return self.state_value

        def stop(self):
            self.stopped = True

        def deleteLater(self):
            pass

    p = Player()
    sink = FakeSink()
    buf = QtCore.QBuffer()
    buf.setData(QtCore.QByteArray(b"\0" * 8))
    buf.open(QtCore.QIODevice.ReadOnly)
    p._sink, p._buffer, p._end_s, p._speed, p._duration_s = sink, buf, 10.0, 1.0, 10.0
    import time

    p._t_started = time.monotonic()
    p._tick()
    assert p.is_playing()  # Daten noch nicht gelesen
    buf.readAll()
    p._tick()
    assert p.is_playing()  # Ausgabe läuft noch
    sink.state_value = QtMultimedia.QAudio.State.IdleState
    p._tick()
    assert not p.is_playing() and sink.stopped


def test_player_stops_when_driver_never_goes_idle(app):
    import time

    from PySide6 import QtCore, QtMultimedia

    from schnalzer.audio.qt_audio import Player

    class FakeSink:
        stopped = False

        def processedUSecs(self):
            return 0

        def state(self):
            return QtMultimedia.QAudio.State.ActiveState

        def stop(self):
            self.stopped = True

        def deleteLater(self):
            pass

    p = Player()
    sink = FakeSink()
    buf = QtCore.QBuffer()
    buf.setData(QtCore.QByteArray(b"\0" * 8))
    buf.open(QtCore.QIODevice.ReadOnly)
    buf.readAll()
    p._sink, p._buffer, p._end_s, p._speed, p._duration_s = sink, buf, 10.0, 1.0, 0.5
    p._t_started = time.monotonic()
    p._tick()
    assert p.is_playing()
    p._t_started = time.monotonic() - 2.0
    p._tick()
    assert not p.is_playing() and sink.stopped


def test_pasch_wird_angezeigt(app, tmp_path):
    from test_training_session import pass_mit_pasch

    from schnalzer.pipeline import analyze_signal
    from schnalzer.storage.db import Database
    from schnalzer.ui.main_window import MainWindow
    from synth import SR

    x, _, _ = pass_mit_pasch()
    res = analyze_signal(x, SR)
    w = MainWindow(Database(tmp_path / "t.db"))
    w.show_result(str(tmp_path / "pasch.wav"), x, SR, res, save=False)
    assert w.take_box.count() == 2
    assert "Pasch" in w.statusBar().currentMessage()
    assert len(w.wave._pasch_items) == 2
    w.close()
