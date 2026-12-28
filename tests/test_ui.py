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


@pytest.fixture
def aufnahmeordner(monkeypatch, tmp_path):
    from schnalzer.ui import main_window

    d = tmp_path / "Aufnahmen"
    d.mkdir()
    monkeypatch.setattr(main_window, "recordings_dir", lambda: d)
    return d


@pytest.fixture
def fenster(app, aufnahmeordner, tmp_path):
    """Hauptfenster mit einer importierten Datei und einer eigenen Aufnahme (zuletzt geöffnet)."""
    from schnalzer.ui.main_window import MainWindow
    from schnalzer.ui.record_dialog import save_recording

    w = MainWindow(Database(":memory:"))
    x, _ = make_pass(takes=2)
    res = analyze_signal(x, SR)
    w.importiert = save_recording(x, SR, tmp_path)
    w.aufgenommen = save_recording(x, SR, aufnahmeordner)
    w.show_result(str(w.importiert), x, SR, res)
    w.show_result(str(w.aufgenommen), x, SR, res)
    yield w
    w.close()


def _antworten(monkeypatch, knopf, haken=False):
    """Beantwortet jedes Meldungsfenster mit ``knopf`` und merkt sich die Texte."""
    texte = []

    def exec_(box):
        texte.append(box.text())
        if box.checkBox() is not None:
            box.checkBox().setChecked(haken)
        next(b for b in box.buttons() if knopf in b.text()).click()
        return 0

    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", exec_)
    return texte


def test_aufnahme_umbenennen(fenster, monkeypatch):
    w = fenster
    assert w._selected_trainings()[0].id == w.training_id  # neue Aufnahme ist gleich markiert
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Probe: Montag", True))
    w.act_hist_rename.trigger()
    assert w._history_rows[0].display_name == "Probe: Montag"
    assert "Probe: Montag" in w.windowTitle()
    assert w.aufgenommen.exists()
    assert w._export_default(1).endswith("Probe_ Montag_Durchgang1.wav")


def test_aufnahme_loeschen(fenster, monkeypatch):
    from schnalzer.ui import main_window

    w = fenster
    papierkorb = []
    monkeypatch.setattr(main_window, "move_to_trash", lambda f: papierkorb.append(f) or True)
    _antworten(monkeypatch, "Abbrechen", haken=True)
    w.act_hist_delete.trigger()
    assert w.history.rowCount() == 2 and papierkorb == []

    _antworten(monkeypatch, "Löschen", haken=True)
    w.act_hist_delete.trigger()
    assert w.history.rowCount() == 1
    assert papierkorb == [str(w.aufgenommen)]
    assert w.x is None and w.training_id is None and w.take is None  # Anzeige ist leer

    w.history.selectRow(0)  # importierte Datei: wird nie angefasst
    w.act_hist_delete.trigger()
    assert w.history.rowCount() == 0
    assert len(papierkorb) == 1 and w.importiert.exists()


def test_loeschen_behaelt_eintrag_wenn_datei_gesperrt(fenster, monkeypatch):
    from schnalzer.ui import main_window

    w = fenster
    monkeypatch.setattr(main_window, "move_to_trash", lambda f: False)
    warnungen = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a: warnungen.append(a[2]))
    _antworten(monkeypatch, "Löschen", haken=True)
    w.act_hist_delete.trigger()
    assert w.history.rowCount() == 2 and warnungen


def test_eigene_aufnahme_ohne_pass_steht_im_verlauf(app, aufnahmeordner):
    import numpy as np

    from schnalzer.ui.main_window import MainWindow

    w = MainWindow(Database(":memory:"))
    x = np.zeros(SR * 2, dtype=np.float32)
    w.show_result(str(aufnahmeordner / "stille.wav"), x, SR, analyze_signal(x, SR))
    assert w.history.rowCount() == 1
    w.close()


def test_durchgang_als_wav_speichern(fenster, monkeypatch, tmp_path):
    import soundfile as sf

    w = fenster
    texte = _antworten(monkeypatch, "OK")
    ziel = tmp_path / "ausschnitt"  # ohne Endung eingetippt
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(ziel), ""))
    w.take_box.setCurrentIndex(1)
    w.act_export.trigger()
    a, b = w.result.take_ranges[1]
    assert sf.info(str(ziel) + ".wav").duration == pytest.approx(b - a, abs=0.01)
    assert "Durchgang 2 wurde gespeichert" in texte[0]

    vorher = w.aufgenommen.stat().st_size
    warnungen = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a: warnungen.append(a[2]))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(w.aufgenommen), ""))
    w.act_export.trigger()
    assert warnungen and w.aufgenommen.stat().st_size == vorher

    fehler = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "critical", lambda *a: fehler.append(a[2]))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "gibtsnicht" / "a.wav"), ""))
    w.act_export.trigger()
    assert fehler


def test_wav_speichern_ohne_aufnahme_sagt_warum(app, monkeypatch):
    from schnalzer.ui.main_window import MainWindow

    w = MainWindow(Database(":memory:"))
    texte = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a: texte.append(a[2]))
    w.act_export.trigger()
    assert "zuerst eine Aufnahme" in texte[0]
    w.close()


def test_knaller_bereich_laesst_sich_scrollen(fenster, app):
    w = fenster
    w.show()
    w.resize(1280, 680)
    w.select_slot(27)
    for _ in range(5):
        app.processEvents()
    assert w.width() == 1280 and w.height() == 680  # passt auf kleine Bildschirme
    w.detail_scroll.setFixedHeight(48)
    for _ in range(5):
        app.processEvents()
    assert w.detail_scroll.verticalScrollBar().maximum() > 0


def test_lautstaerke_reiter(fenster):
    from schnalzer.evaluation.levels import level_overview
    from test_levels import RISING, slots

    w = fenster
    assert w.tabs.tabText(1) == "Lautstärke"
    assert "steigt nach hinten an" in w.levels.verdict.text()
    lv = list(RISING)
    lv[1], lv[7] = lv[7], lv[1]
    w.db.set_member_names(w.pass_id, ["", "Sepp"] + [""] * 7)
    for s, neu in zip(w.take.slots, slots(lv)):
        s.level_db = neu.level_db
    w._render_take()
    assert w.levels.table.item(1, 4).text() == "Platz 8"
    assert "Sepp" in w.levels.verdict.text()
    assert "Aufstellung prüfen" in w.advice.toPlainText()
    w.levels.show_levels(level_overview(slots(lv, missing=set(range(1, 10)))), w.names())  # nichts gehört: kein Fehler
    w._clear_view()
    assert w.levels.verdict.text() == ""


def test_probe_zu_acht_nachfragen_und_umstellen(app, monkeypatch, tmp_path):
    from schnalzer.ui.main_window import MainWindow
    from schnalzer.ui.record_dialog import save_recording

    x, _ = make_pass(missing={k for k in range(99) if k % 9 == 8})
    pfad = save_recording(x, SR, tmp_path)
    w = MainWindow(Database(":memory:"))
    texte = _antworten(monkeypatch, "Ja, 8")
    w.open_file(str(pfad))
    _wait_for_worker(app, w)
    assert len(texte) == 1 and "8 Schnalzer" in texte[0]
    assert w.db.persons(w.training_id) == 8
    assert w.persons_box.currentData() == 8 and w.persons_box.isEnabled()
    assert "/88" in w.summary.text() and "keine Punkteschätzung" in w.summary.text()
    assert "frei" in w.table.item(8, 0).text()
    assert w.grid.item(0, 8).text() == "–" and w.grid.horizontalHeaderItem(8).text() == "frei"
    w.select_slot(8)
    assert "nicht besetzt" in w.detail.text()
    w.select_slot(9)
    assert "Lücke zu Nr. 8" in w.detail.text()

    w._open_history_row(0, 0)  # schon bestätigt: keine zweite Frage
    _wait_for_worker(app, w)
    assert len(texte) == 1 and w.result.persons == 8

    w.persons_box.setCurrentIndex(w.persons_box.findData(9))
    w.persons_box.activated.emit(0)
    _wait_for_worker(app, w)
    assert w.result.persons == 9 and w.db.persons(w.training_id) == 9
    assert "/99" in w.summary.text() and w.table.item(8, 0).text() == "Nr. 9"
    assert w.db.take_ranges(w.training_id) is None  # Durchgänge bleiben automatisch
    assert w.history.rowCount() == 1

    _antworten(monkeypatch, "Nein, 9")
    w.open_file(str(pfad))
    for _ in range(2):  # erste Auswertung, dann neu mit neun
        _wait_for_worker(app, w)
    assert w.result.persons == 9
    w.close()


@pytest.fixture
def geladen(app):
    from schnalzer.ui.main_window import MainWindow

    w = MainWindow(Database(":memory:"))
    x, _ = make_pass()
    w.show_result("t.wav", x, SR, analyze_signal(x, SR))
    w.resize(1300, 850)
    w.show()
    app.processEvents()
    yield w
    w.close()


def _ziehen(app, w, a: float, b: float, taste=None) -> None:
    """Zieht mit der linken Maustaste in der Wellenform von a bis b (Sekunden)."""
    from PySide6 import QtCore
    from PySide6.QtTest import QTest

    taste = taste or QtCore.Qt.NoModifier
    vb, vp = w.wave.getViewBox(), w.wave.viewport()

    def punkt(t):
        return w.wave.mapFromScene(vb.mapViewToScene(QtCore.QPointF(t, -0.5)))

    punkte = [punkt(a + (b - a) * i / 5) for i in range(6)]  # vorher, denn beim Verschieben wandert die Ansicht
    QTest.mousePress(vp, QtCore.Qt.LeftButton, taste, punkte[0])
    for p in punkte[1:]:
        QTest.mouseMove(vp, p, 20)
        app.processEvents()
    QTest.mouseRelease(vp, QtCore.Qt.LeftButton, taste, punkte[-1])
    app.processEvents()


def test_ausschnitt_markieren_und_nur_diesen_abspielen(app, geladen, monkeypatch):
    w = geladen
    gespielt = []
    monkeypatch.setattr(w.player, "play", lambda x, sr, a, b, speed, onsets: gespielt.append((a, b, speed)) or True)
    vorher = w.wave.visible_range()
    w.act_select.setChecked(True)
    _ziehen(app, w, 2.0, 3.0)
    a, b = w.wave.selection()
    assert a == pytest.approx(2.0, abs=0.03) and b == pytest.approx(3.0, abs=0.03)
    assert w.wave.visible_range() == pytest.approx(vorher)  # markiert, nicht verschoben
    assert "Knaller" in w.statusBar().currentMessage()
    assert "Ausschnitt" in w.act_play.text() and w.act_unselect.isVisible()

    w.speed_box.setCurrentIndex(w.speed_box.findData(0.1))
    w.toggle_play()
    assert gespielt == [(a, b, 0.1)]
    w.player.finished.emit()
    assert len(gespielt) == 1
    w.act_loop.setChecked(True)
    w.player.finished.emit()
    assert gespielt[1:] == [(a, b, 0.1)]

    w.act_unselect.trigger()
    assert w.wave.selection() is None and w.act_play.text() == "▶ Abspielen"
    w.toggle_play()
    assert gespielt[-1][:2] == pytest.approx(vorher)


def test_ziehen_ohne_markieren_verschiebt_die_ansicht(app, geladen):
    w = geladen
    w.wave.zoom_to(3.0, 6.0)
    _ziehen(app, w, 4.0, 5.0)
    assert w.wave.selection() is None
    assert w.wave.visible_range()[0] == pytest.approx(2.0, abs=0.1)


def test_markierung_faellt_bei_neuer_aufnahme_und_beim_anpassen_weg(app, geladen):
    w = geladen
    w.wave.set_selection(2.0, 3.0)
    w.act_edit.setChecked(True)
    assert w.wave.selection() is None
    w.act_select.setChecked(True)
    assert not w.wave.is_editing() and not w.act_edit.isChecked()
    w.wave.set_selection(2.0, 3.0)
    x, _ = make_pass(seed=2)
    w.show_result("neu.wav", x, SR, analyze_signal(x, SR))
    assert w.wave.selection() is None
