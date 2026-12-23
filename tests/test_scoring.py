"""Punkte- und Platzschätzung."""

import pytest

from schnalzer.evaluation import referenz_2026 as ref
from schnalzer.evaluation.features import FEATURE_NAMES
from schnalzer.evaluation.scoring import estimate_score, rank_for
from schnalzer.pipeline import analyze_signal
from synth import SR, make_pass


def schaetzen(gain=1.0, **kw):
    x, _ = make_pass(**kw)
    return estimate_score(analyze_signal(x * gain, SR).takes)


def test_modell_passt_zu_den_kennzahlen():
    assert ref.FEATURES == FEATURE_NAMES
    assert len(ref.POINTS) == 153 and list(ref.POINTS) == sorted(ref.POINTS, reverse=True)


@pytest.mark.parametrize("punkte, platz", [(200, 1), (191, 1), (190, 2), (183, 5), (18.5, 153), (0, 153)])
def test_platz_zur_punktzahl(punkte, platz):
    assert rank_for(punkte) == platz


def test_unruhige_pass_bekommt_weniger_punkte():
    gut, mittel, schlecht = (schaetzen(jitter_ms=j) for j in (5.0, 15.0, 30.0))
    assert gut.points > mittel.points > schlecht.points
    assert gut.rank < mittel.rank < schlecht.rank
    for e in (gut, mittel, schlecht):
        assert 0 < e.points_low < e.points < e.points_high < 200
        assert e.rank_best <= e.rank <= e.rank_worst


def test_fehlende_knaller_kosten_punkte():
    """Dieselbe Pass, nur ohne einzelne Knaller: je mehr fehlen, desto weniger Punkte."""
    for jitter in (4.0, 8.0, 20.0):
        x, _ = make_pass(jitter_ms=jitter)
        takes = analyze_signal(x, SR).takes
        punkte = [estimate_score(takes).points]
        for weg in ((20, 41, 62), (30, 55, 70, 83), (12, 37, 48, 66, 77, 90)):
            for k in weg:
                takes[0].slots[k].time = takes[0].slots[k].level_db = None
            punkte.append(estimate_score(takes).points)
        assert punkte == sorted(punkte, reverse=True) and punkte[0] - punkte[-1] > 3


def test_aufnahmepegel_aendert_die_schaetzung_nicht():
    assert schaetzen(jitter_ms=10.0, gain=0.3).points == pytest.approx(schaetzen(jitter_ms=10.0).points, abs=2)


def test_ohne_vollstaendigen_durchgang_keine_schaetzung():
    assert estimate_score([]) is None
    x, _ = make_pass(missing=set(range(45, 99)))
    assert estimate_score(analyze_signal(x, SR).takes) is None


def test_bereich_ist_nicht_unnoetig_breit():
    """Zwei gute Durchgänge: Die Platzspanne muss deutlich unter den früheren 60 Plätzen liegen."""
    e = schaetzen(jitter_ms=8.0, takes=2)
    assert e.takes == 2
    assert e.rank_worst - e.rank_best <= 35


def test_schaetzung_haengt_nicht_von_den_fehlerregeln_ab():
    x, _ = make_pass(jitter_ms=12.0)
    takes = analyze_signal(x, SR).takes
    vorher = estimate_score(takes).points
    for s in takes[0].slots:
        s.deviation_ms = s.grid_deviation_ms = s.gap_deviation_ms = None
    assert estimate_score(takes).points == vorher
