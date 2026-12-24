"""Tests mit den Rupertigau-Aufnahmen 2026.

Die Aufnahmen liegen nicht im Repository. Zum Ausführen den Ordner angeben:
    SCHNALZER_REF_DIR=/pfad/zu/den/mp3s pytest
"""

import os
from pathlib import Path

import pytest

from schnalzer.pipeline import analyze_file

REF = os.environ.get("SCHNALZER_REF_DIR")
pytestmark = pytest.mark.skipif(not REF, reason="SCHNALZER_REF_DIR nicht gesetzt")


def _res(name):
    p = Path(REF) / f"{name}.mp3"
    if not p.exists():
        pytest.skip(f"{p} fehlt")
    return analyze_file(p)


@pytest.mark.parametrize("name", ["ainring6", "ainring1", "ainring5", "ainring3", "bergheim1"])
def test_wettbewerb_hat_zwei_durchgaenge_mit_fast_allen_knallern(name):
    res = _res(name)
    assert len(res.takes) == 2
    for t in res.takes:
        assert sum(s.time is not None for s in t.slots) >= 95


def test_sieger_ist_gleichmaessiger_als_platz_20():
    sieger = _res("ainring6")
    platz20 = _res("ainring3")
    best = min(t.gap_sd_ms for t in sieger.takes)
    assert best < min(t.gap_sd_ms for t in platz20.takes)
    assert best <= 16


@pytest.mark.parametrize("name", ["ainring6", "ainring1"])
def test_pegel_steigt_nach_hinten(name):
    for t in _res(name).takes:
        lv = [s.median_level_db for s in t.schnalzer]
        assert sum(lv[6:9]) / 3 > sum(lv[0:3]) / 3 + 2


def test_leiser_startknall_ainring5_wird_markiert():
    from schnalzer.evaluation.rules import Fault

    res = _res("ainring5")
    first = res.takes[0].slots[0]
    assert first.fault != Fault.EARLY and first.uncertain
    assert any("erste Knall ist sehr leise" in n for n in res.takes[0].notes)


PASCH = os.environ.get("SCHNALZER_PASCH_DIR")


@pytest.mark.skipif(not PASCH, reason="SCHNALZER_PASCH_DIR nicht gesetzt")
@pytest.mark.parametrize("name", ["ainring2026-ainring5", "ainring2026-ainring6", "waging2026-fridolfing1",
                                  "wals2026-gois3", "wals2026-loig1"])
def test_pasch_der_gemeinde_aufnahmen(name):
    p = Path(PASCH) / f"{name}.mp3"
    if not p.exists():
        pytest.skip(f"{p} fehlt")
    res = analyze_file(p)
    assert len(res.takes) == 2 and len(res.pasch_ranges) == 1
    assert res.pasch_ranges[0][0] > res.take_ranges[-1][1]


@pytest.mark.parametrize("name", ["ainring6", "ainring1", "ainring5", "ainring3", "bergheim1", "anthering4"])
def test_kein_pasch_in_gau_aufnahmen(name):
    assert _res(name).pasch_ranges == []
