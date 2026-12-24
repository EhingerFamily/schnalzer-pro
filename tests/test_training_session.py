"""Lange Trainingsaufnahme: Vorlauf, mehrere Durchgänge, Pausen mit Gesprächen und Probeknallern."""

import numpy as np
from scipy import signal

from schnalzer.audio.pcm import from_pcm, stretch_events, to_pcm
from schnalzer.pipeline import analyze_signal
from schnalzer.storage.db import Database
from synth import SR, crack, make_pass


def training_recording(takes=4, lead_s=15.0, pause_s=20.0, seed=3):
    x, truth = make_pass(takes=takes, lead_s=lead_s, pause_s=pause_s, seed=seed)
    rng = np.random.default_rng(seed)
    sos = signal.butter(4, [200, 800], btype="bandpass", fs=SR, output="sos")
    ends = [t[-1] for t in truth]
    for e in ends[:-1] + [lead_s - 14]:
        # Gespräch: 3 s gefilterter Lärm, etwa so laut wie ein leiser Knaller
        start = int((e + 3) * SR)
        voice = signal.sosfilt(sos, rng.standard_normal(3 * SR)).astype(np.float32)
        x[start : start + len(voice)] += 0.1 * voice / np.max(np.abs(voice))
        # zwei einzelne Probeknaller in der Pause
        for dt in (8.0, 11.5):
            c = crack(rng, 0.3)
            i = int((e + dt) * SR)
            x[i : i + len(c)] += c
    return x, truth


def test_durchgaenge_werden_selbst_gefunden():
    x, truth = training_recording()
    res = analyze_signal(x, SR)
    assert len(res.takes) == 4
    for t, tr in zip(res.takes, truth):
        assert sum(s.time is not None for s in t.slots) == 99
        assert abs(t.start - tr[0]) < 0.01
    for (a, b), tr in zip(res.take_ranges, truth):
        assert a < tr[0] < tr[-1] < b


def test_durchgaenge_von_hand_festlegen():
    x, truth = training_recording(takes=3)
    # nur Durchgang 2 auswerten
    a, b = truth[1][0] - 1.0, truth[1][-1] + 1.0
    res = analyze_signal(x, SR, take_ranges=[(a, b)])
    assert len(res.takes) == 1
    assert res.take_ranges == [(a, b)]
    assert abs(res.takes[0].start - truth[1][0]) < 0.01
    # ein Bereich ohne Schnalzen wird ignoriert
    res2 = analyze_signal(x, SR, take_ranges=[(0.0, 0.5)])
    assert res2.takes == []


def test_bereiche_werden_gespeichert():
    db = Database(":memory:")
    pid = db.ensure_pass("Anthering IV")
    x, truth = training_recording(takes=2)
    res = analyze_signal(x, SR)
    tid = db.save_training(pid, "probe.wav", res)
    assert db.take_ranges(tid) is None
    ranges = [(truth[0][0] - 1, truth[0][-1] + 1)]
    res2 = analyze_signal(x, SR, take_ranges=ranges)
    db.update_training(tid, res2, res2.take_ranges)
    assert db.take_ranges(tid) == [tuple(r) for r in ranges]
    assert db.trainings(pid)[0].takes == 1


def test_langsam_abspielen_dehnt_nur_die_abstaende():
    x, truth = make_pass()
    onsets = truth[0]
    y = stretch_events(x, SR, onsets, 0.5, start_s=0.5, end_s=5.0)
    assert abs(len(y) - 2 * 4.5 * SR) <= 2
    # Knaller k liegt im verlangsamten Signal bei (t_k - start) / 0.5 und ist unverändert
    for t in onsets[:20]:
        rel = int((t - 0.5) * SR)
        i_out = int(round(rel / 0.5))
        i_in = int(0.5 * SR) + rel
        np.testing.assert_allclose(y[i_out : i_out + 200], x[i_in : i_in + 200], atol=1e-6)
    # Original-Tempo ist eine reine Kopie
    np.testing.assert_array_equal(stretch_events(x, SR, onsets, 1.0, 1.0, 2.0), x[SR : 2 * SR])


def test_pcm_hin_und_zurueck():
    y = (np.sin(np.linspace(0, 100, 4800)) * 0.5).astype(np.float32)
    for fmt in ("int16", "int32", "float"):
        back = from_pcm(to_pcm(y, 48000, 48000, 2, fmt), 2, fmt)
        np.testing.assert_allclose(back, y, atol=1e-3)
    # Umrechnung der Abtastrate (z. B. Gerät mit 48 kHz)
    assert abs(len(to_pcm(y, 44100, 48000, 1, "int16")) // 2 - 4800 * 48000 / 44100) <= 2


def pass_mit_pasch(seed=5):
    """Zwei Wertungsdurchgänge und danach der Pasch: alle knallen gemeinsam, in Gruppen mit Pausen."""
    x, truth = make_pass(takes=2, pause_s=3.0, seed=seed)
    rng = np.random.default_rng(seed)
    start = truth[-1][-1] + 2.5
    pasch = np.zeros(int((start + 12) * SR), dtype=np.float32)
    pasch[: len(x)] = x
    t = start
    for _ in range(12):  # 12 Gruppen zu je 3 Ereignissen, dazwischen 0,6 s Pause
        for dt in (0.0, 0.09, 0.18):
            c = crack(rng, 0.8)
            i = int((t + dt) * SR)
            pasch[i : i + len(c)] += c
        t += 0.78
    return pasch, truth, start


def test_pasch_wird_erkannt_und_nicht_bewertet():
    from schnalzer.evaluation.scoring import estimate_score

    x, truth, start = pass_mit_pasch()
    res = analyze_signal(x, SR)
    assert len(res.takes) == 2 and len(res.take_ranges) == 2
    assert len(res.pasch_ranges) == 1
    a, b = res.pasch_ranges[0]
    assert a < start < b
    est = estimate_score(res.takes)
    assert est is None or est.takes == 2


def test_pasch_auch_bei_manuellen_bereichen():
    x, truth, start = pass_mit_pasch()
    ranges = [(tr[0] - 0.3, tr[-1] + 0.3) for tr in truth] + [(start - 0.3, start + 10)]
    res = analyze_signal(x, SR, take_ranges=ranges)
    assert len(res.takes) == 2 and len(res.pasch_ranges) == 1
