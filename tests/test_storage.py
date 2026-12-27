from schnalzer.pipeline import analyze_signal
from schnalzer.storage.db import DEFAULT_PASS, Database
from synth import SR, make_pass


def test_standardpass_mit_neun_positionen():
    db = Database(":memory:")
    pid = db.ensure_pass(DEFAULT_PASS)
    assert db.member_names(pid) == [""] * 9
    db.set_member_names(pid, ["Sepp", "Toni"] + [""] * 7)
    assert db.member_names(pid)[:3] == ["Sepp", "Toni", ""]
    assert db.ensure_pass(DEFAULT_PASS) == pid  # kein Duplikat


def test_training_speichern_und_auflisten():
    db = Database(":memory:")
    pid = db.ensure_pass(DEFAULT_PASS)
    x, _ = make_pass(takes=2, missing={10})
    res = analyze_signal(x, SR)
    tid = db.save_training(pid, "C:/Aufnahmen/training1.wav", res)
    rows = db.trainings(pid)
    assert len(rows) == 1
    r = rows[0]
    assert r.id == tid and r.takes == 2
    assert r.tone_faults >= 1  # der fehlende Knaller
    assert r.rating
    db.delete_training(tid)
    assert db.trainings(pid) == []


def test_passen_getrennt():
    db = Database(":memory:")
    a = db.ensure_pass(DEFAULT_PASS)
    b = db.ensure_pass("Ainring VI")
    x, _ = make_pass()
    db.save_training(b, "x.wav", analyze_signal(x, SR))
    assert db.trainings(a) == []
    assert len(db.trainings(b)) == 1


def test_training_umbenennen():
    db = Database(":memory:")
    pid = db.ensure_pass(DEFAULT_PASS)
    x, _ = make_pass()
    res = analyze_signal(x, SR)
    tid = db.save_training(pid, "x.wav", res)
    assert db.trainings(pid)[0].display_name == "x.wav"
    db.rename_training(tid, "  Probe am Montag ")
    assert db.trainings(pid)[0].display_name == "Probe am Montag"
    db.rename_training(tid, "")
    assert db.trainings(pid)[0].display_name == "x.wav"
    other = db.save_training(db.ensure_pass("Ainring VI"), "x.wav", res)
    assert db.audio_references("x.wav") == {tid, other}


def test_datenbank_aus_version_1_0_wird_erweitert(tmp_path):
    import sqlite3

    from schnalzer.storage.db import SCHEMA

    con = sqlite3.connect(tmp_path / "alt.db")
    con.executescript(SCHEMA)
    con.execute("ALTER TABLE training ADD COLUMN take_ranges TEXT")
    con.execute("INSERT INTO pass VALUES (1, 'Anthering IV')")
    con.execute("INSERT INTO training (pass_id, created_at, audio_path) VALUES (1, '2026-12-24T10:00:00', 'alt.wav')")
    con.commit()
    con.close()
    db = Database(tmp_path / "alt.db")
    row = db.trainings(1)[0]
    assert row.display_name == "alt.wav"
    db.rename_training(row.id, "Heiligabend")
    db.close()
    assert Database(tmp_path / "alt.db").trainings(1)[0].display_name == "Heiligabend"
