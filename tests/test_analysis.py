import numpy as np
import pytest

from schnalzer.analysis.onsets import detect_cracks
from schnalzer.evaluation.rules import Fault
from schnalzer.pipeline import analyze_signal
from synth import SR, make_pass


def run(**kw):
    x, truth = make_pass(**kw)
    res = analyze_signal(x, SR)
    return res, truth


def slot(take, k):
    return take.slots[k]


def test_saubere_pass_wird_vollstaendig_erkannt():
    res, truth = run()
    assert len(res.takes) == 1
    t = res.takes[0]
    assert all(s.time is not None for s in t.slots)
    for s, true_t in zip(t.slots, truth[0]):
        assert abs(s.time - true_t) < 0.002  # Zeitpunkt auf 2 ms genau
    assert sum(s.fault in (Fault.EARLY, Fault.LATE) for s in t.slots) == 0
    assert t.extras == []
    assert t.rating.startswith("Sieger")


def test_nachhall_zaehlt_nicht_als_eigener_knall():
    x, _ = make_pass()
    cracks = detect_cracks(x, SR)
    echte = [c for c in cracks if not c.echo_suspect]
    assert len(echte) == 99
    res = analyze_signal(x, SR)
    assert res.takes[0].extras == []
    assert res.takes[0].echoes > 0
    assert len(res.takes[0].echo_times) == res.takes[0].echoes


def test_pegel_steigt_von_1_bis_9():
    res, _ = run()
    lv = [s.median_level_db for s in res.takes[0].schnalzer]
    assert lv[8] - lv[0] > 6


def test_fehlender_knaller_verschiebt_zuordnung_nicht():
    res, truth = run(missing={40})
    t = res.takes[0]
    assert slot(t, 40).fault == Fault.MISSING
    assert slot(t, 40).position == 5 and slot(t, 40).round == 5
    for k in (39, 41, 42, 50):
        assert abs(slot(t, k).time - truth[0][k]) < 0.002
    assert t.schnalzer[4].missing == 1
    assert "1× nicht gehört" in t.schnalzer[4].recommendation


def test_fehlender_erster_knaller():
    res, truth = run(missing={0})
    t = res.takes[0]
    assert slot(t, 0).fault == Fault.MISSING
    assert abs(slot(t, 1).time - truth[0][1]) < 0.002


def test_zu_frueh_wird_dem_richtigen_schnalzer_angelastet():
    # Nr. 5 (Plätze 4, 13, 22, ...) kommt in jeder Runde 30 ms zu früh
    offs = {k: -30.0 for k in range(4, 99, 9)}
    res, _ = run(offsets_ms=offs)
    s = res.takes[0].schnalzer
    assert s[4].early >= 9
    assert s[4].mean_deviation_ms < -20
    assert "zu früh" in s[4].recommendation and "Nr. 4" in s[4].recommendation
    # Vordermann und Hintermann sind nicht schuld
    assert s[3].late + s[3].early <= 1
    assert s[5].late + s[5].early <= 1


def test_einzelner_zu_spaeter_knaller():
    res, _ = run(offsets_ms={30: 35.0})  # Platz 30 = Runde 4, Nr. 4
    t = res.takes[0]
    assert slot(t, 30).fault == Fault.LATE
    assert slot(t, 30).position == 4
    assert slot(t, 31).fault == Fault.OK  # der Hintermann hat nur einen kürzeren Abstand, ist aber pünktlich


def test_zu_leiser_knaller():
    res, _ = run(weak={60})
    t = res.takes[0]
    assert slot(t, 60).fault == Fault.WEAK


def test_doppelknaller_wird_aussortiert_und_markiert():
    res, truth = run(doubles={50: 20.0})
    t = res.takes[0]
    assert all(s.time is not None for s in t.slots)
    assert len(t.extras) == 1
    assert slot(t, 50).uncertain
    assert abs(slot(t, 51).time - truth[0][51]) < 0.002


def test_zwei_durchgaenge():
    res, _ = run(takes=2)
    assert len(res.takes) == 2
    assert all(sum(s.time is not None for s in t.slots) == 99 for t in res.takes)


def test_schwankende_pass_wird_schlechter_eingestuft():
    ruhig, _ = run(jitter_ms=4)
    unruhig, _ = run(jitter_ms=20)
    assert unruhig.takes[0].gap_sd_ms > ruhig.takes[0].gap_sd_ms + 10
    assert unruhig.takes[0].rating.startswith("zu unruhig")


def test_temposprung_wird_nur_dem_verursacher_angelastet():
    # Ab Platz 40 (Runde 5, Nr. 5) kommt alles 35 ms später: Nr. 5 war zu spät, alle anderen folgen sauber
    offs = {k: 35.0 for k in range(40, 99)}
    res, _ = run(offsets_ms=offs)
    t = res.takes[0]
    assert slot(t, 40).fault == Fault.LATE
    falsch = [s.slot for s in t.slots if s.fault in (Fault.EARLY, Fault.LATE) and s.slot != 40]
    assert falsch == []


def test_nr1_startknall_ist_nie_zu_frueh_oder_zu_spaet():
    # Der erste Knall kommt 40 ms "zu früh" gegenüber dem Raster der anderen
    res, _ = run(offsets_ms={0: -40.0})
    t = res.takes[0]
    first = slot(t, 0)
    assert first.position == 1 and first.round == 1
    assert first.fault == Fault.OK and first.deviation_ms is None and not first.hint


def test_nr1_wird_am_eigenen_takt_gemessen():
    # Nr. 1 kommt in Runde 6 (Platz 45) 35 ms zu spät
    res, _ = run(offsets_ms={45: 35.0})
    t = res.takes[0]
    assert slot(t, 45).position == 1 and slot(t, 45).fault == Fault.LATE
    assert slot(t, 45).round_gap_ms is not None
    assert slot(t, 54).fault == Fault.OK  # Runde danach wieder im eigenen Takt
    assert "Takt" in t.schnalzer[0].recommendation


def test_nr1_nicht_schuld_wenn_nr9_davor_zu_spaet():
    # Nr. 9 in Runde 3 (Platz 26) kommt 35 ms zu spät, Nr. 1 danach bleibt im eigenen Takt
    res, _ = run(offsets_ms={26: 35.0})
    t = res.takes[0]
    assert slot(t, 26).fault == Fault.LATE
    assert slot(t, 27).fault == Fault.OK


def test_uebergang_9_auf_1_wird_eigen_bewertet():
    assert run()[0].takes[0].transition is None
    # Jede Runde beginnt 70 ms später: Lücke zwischen Nr. 9 und Nr. 1, Abstände sonst sauber
    res, _ = run(offsets_ms={k: (k // 9) * 70.0 for k in range(99)})
    t = res.takes[0]
    assert t.transition and "Lücke" in t.transition and "Tempo" in t.transition
    # Die Lücke wird keinem Schnalzer angelastet
    assert all(s.fault not in (Fault.EARLY, Fault.LATE) for s in t.slots if s.position in (1, 9))
