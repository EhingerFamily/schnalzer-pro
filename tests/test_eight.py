"""Probe zu acht: Platz 9 bleibt frei, zwischen Nr. 8 und Nr. 1 liegt der doppelte Abstand."""

import pytest

from schnalzer.evaluation.levels import level_overview
from schnalzer.evaluation.rules import Fault
from schnalzer.evaluation.scoring import estimate_score
from schnalzer.pipeline import analyze_signal
from synth import SR, make_pass

NINTH = {k for k in range(99) if k % 9 == 8}


def test_acht_werden_erkannt():
    x, truth = make_pass(takes=2, missing=NINTH, jitter_ms=8)
    res = analyze_signal(x, SR)
    assert res.persons == 8 and res.persons_detected and len(res.takes) == 2
    for t, times in zip(res.takes, truth):
        assert t.expected_cracks == 88 and t.persons == 8
        assert sum(s.fault == Fault.VACANT for s in t.slots) == 11
        assert not any(s.fault == Fault.MISSING for s in t.slots)
        assert len(t.schnalzer) == 8
        for s in t.slots:
            if s.time is not None:
                assert s.time == pytest.approx(times[s.slot], abs=0.003)
        assert t.gap_sd_ms < 20  # die Lücke zählt nicht als Unruhe
        assert t.transition is None
    assert estimate_score(res.takes) is None


def test_neun_bleiben_neun():
    x, _ = make_pass(takes=2, jitter_ms=10, missing={8, 26, 40, 62})
    assert analyze_signal(x, SR).persons == 9
    # Nr. 5 durchgehend unhörbar ist keine Probe zu acht
    x, _ = make_pass(missing={k for k in range(99) if k % 9 == 4})
    assert analyze_signal(x, SR).persons == 9


def test_vorgabe_schlaegt_erkennung():
    x, _ = make_pass(missing=NINTH)
    res = analyze_signal(x, SR, persons=9)
    assert res.persons == 9 and not res.persons_detected
    assert res.takes[0].expected_cracks == 99


def test_fehler_zu_acht():
    # Nr. 8 fehlt in Runde 3, Nr. 4 in Runde 5 zu spät
    x, _ = make_pass(missing=NINTH | {25}, offsets_ms={39: 40.0})
    t = analyze_signal(x, SR).takes[0]
    assert t.slots[25].fault == Fault.MISSING
    assert t.slots[39].fault == Fault.LATE
    assert t.schnalzer[7].missing == 1


@pytest.mark.parametrize("shift,word", [(-60.0, "zu früh"), (60.0, "zu spät")])
def test_nr1_in_der_luecke(shift, word):
    x, _ = make_pass(missing=NINTH, jitter_ms=2, offsets_ms={k: shift for k in range(9, 99, 9)})
    t = analyze_signal(x, SR, persons=8).takes[0]
    assert t.transition and word in t.transition
    # der Übergang wird Nr. 1 nicht als Taktfehler angelastet
    assert sum(s.fault in (Fault.EARLY, Fault.LATE) for s in t.slots if s.position == 1 and s.round > 2) == 0


def test_lautstaerke_zu_acht():
    x, _ = make_pass(missing=NINTH)
    o = level_overview(analyze_signal(x, SR).takes[0].slots)
    assert len(o.positions) == 8 and o.misplaced == [] and o.positions[7].rank == 8


def test_nr1_zu_frueh_wird_trotzdem_erkannt():
    x, _ = make_pass(missing=NINTH, jitter_ms=5, offsets_ms={k: -60.0 for k in range(9, 99, 9)})
    res = analyze_signal(x, SR)
    assert res.persons == 8 and "zu früh" in res.takes[0].transition
