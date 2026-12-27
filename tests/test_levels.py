import numpy as np
import pytest

from schnalzer.evaluation.levels import level_overview
from schnalzer.evaluation.rules import Fault, SlotResult


def slots(levels, sd=1.5, clipped=(), missing=()):
    """99 Plätze mit vorgegebenem mittleren Pegel je Position."""
    rng = np.random.default_rng(3)
    noise = rng.normal(0, sd, (9, 11))
    noise -= noise.mean(axis=1, keepdims=True)
    out = []
    for k in range(99):
        p, r = k % 9 + 1, k // 9 + 1
        lv = None if p in missing else levels[p - 1] + noise[p - 1, r - 1]
        out.append(SlotResult(k, p, r, k * 0.09, None, None, None, None, None, lv, None,
                              Fault.OK, False, False, p in clipped))
    return out


RISING = [-28 + p for p in range(9)]


def test_ansteigend_ohne_hinweis():
    o = level_overview(slots(RISING))
    assert o.misplaced == [] and not o.flat
    assert o.slope_db == pytest.approx(1.0)
    assert [p.rank for p in o.positions] == list(range(1, 10))
    assert o.positions[4].mean_db == pytest.approx(-24)
    assert o.positions[4].target_db == pytest.approx(-24)


def test_vertauschte_schnalzer_werden_gefunden():
    lv = list(RISING)
    lv[1], lv[7] = lv[7], lv[1]  # Nr. 2 und Nr. 8 vertauscht
    assert {p.position: p.suggested for p in level_overview(slots(lv)).misplaced} == {2: 8, 8: 2}


def test_leiser_neunter_gehoert_nach_vorn():
    lv = [*RISING[:8], -29]
    assert {p.position: p.suggested for p in level_overview(slots(lv)).misplaced} == {9: 1}


def test_kleine_verdreher_und_starke_schwankung_kein_hinweis():
    assert level_overview(slots([*RISING[:8], -23])).misplaced == []  # wie beim Sieger 2026
    lv = [*RISING[:8], -26]
    assert level_overview(slots(lv, sd=9)).misplaced == []


def test_uebersteuert_kein_hinweis():
    lv = [*RISING[:8], -29]
    assert level_overview(slots(lv, clipped={9})).misplaced == []


def test_fehlender_schnalzer_und_flacher_verlauf():
    o = level_overview(slots([-20] * 9, missing={4}))
    assert o.flat and o.misplaced == []
    assert o.positions[3].mean_db is None and o.positions[3].target_db is not None
    targets = [p.target_db for p in o.positions]
    assert targets == sorted(targets)  # Soll steigt trotzdem
    assert level_overview(slots(RISING, missing=set(range(1, 10)))).slope_db is None
