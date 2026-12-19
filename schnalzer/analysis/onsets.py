"""Erkennung einzelner Peitschenknaller.

Ein Knall ist ein sehr kurzer, breitbandiger Impuls mit steilem Anstieg, gefolgt
von Nachhall und Reflexionen. Ein Knall erzeugt deshalb mehrere Ausschläge in der
Wellenform. Die Erkennung arbeitet so:

1. Hochpassfilter (entfernt Wind, Stimmen und Brummen).
2. Hüllkurve in 0,5-ms-Schritten (Maximum des Betrags).
3. Ein Kandidat entsteht nur, wenn die Hüllkurve deutlich über den abklingenden
   Nachhall davor ansteigt (``rise_db``) und innerhalb der Sperrzeit das lokale
   Maximum ist. Damit zählen Nachschwinger nicht als eigener Knall.
4. Der Zeitpunkt wird auf den Beginn des Anstiegs zurückgesetzt.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

FRAME_S = 0.0005  # Auflösung der Hüllkurve: 0,5 ms


@dataclass
class DetectorSettings:
    highpass_hz: float = 1000.0
    refractory_s: float = 0.015  # kürzester Abstand zweier eigenständiger Knaller
    rise_db: float = 12.0  # Mindestanstieg über den Nachhall davor
    pre_window_s: tuple[float, float] = (0.006, 0.0015)  # Fenster direkt vor dem Kandidaten (ein Knall steigt in <1 ms an)
    floor_db: float = -40.0  # Mindestpegel relativ zu den lautesten Knallern
    level_window_s: float = 0.010  # Fenster für die Pegelmessung nach dem Knall
    close_pair_s: float = 0.045  # Knaller näher beieinander gelten als unsicher
    echo_window_s: float = 0.065  # Reflexionen kommen innerhalb dieser Zeit nach dem Knall
    echo_drop_db: float = 9.0  # und sind mindestens so viel leiser


@dataclass
class Crack:
    time: float  # Sekunden ab Dateibeginn
    level_db: float  # RMS-Pegel der ersten 10 ms in dBFS
    strength_db: float  # Anstieg über den Nachhall in dB
    clipped: bool  # Übersteuerung im Messfenster
    close_neighbor: bool = False  # sehr knapp neben einem anderen Kandidaten
    echo_suspect: bool = False  # vermutlich Reflexion des vorherigen Knalls


def _envelope(x: np.ndarray, sr: int, highpass_hz: float) -> tuple[np.ndarray, int]:
    sos = signal.butter(4, highpass_hz, btype="highpass", fs=sr, output="sos")
    hp = signal.sosfilt(sos, x)
    hop = max(1, int(round(FRAME_S * sr)))
    n = len(hp) // hop
    env = np.abs(hp[: n * hop]).reshape(n, hop).max(axis=1) + 1e-9
    return 20 * np.log10(env), hop


def detect_cracks(
    x: np.ndarray, sr: int, settings: DetectorSettings | None = None,
    start: float = 0.0, end: float | None = None,
) -> list[Crack]:
    """Findet Knaller-Kandidaten im Bereich [start, end) Sekunden."""
    s = settings or DetectorSettings()
    i0 = int(start * sr)
    i1 = len(x) if end is None else min(len(x), int(end * sr))
    seg = x[i0:i1]
    if len(seg) < sr * 0.05:
        return []
    env_db, hop = _envelope(seg, sr, s.highpass_hz)
    n = len(env_db)
    fr = lambda sec: max(1, int(round(sec / FRAME_S)))  # noqa: E731
    half = fr(s.refractory_s) // 2
    pre_a, pre_b = fr(s.pre_window_s[0]), fr(s.pre_window_s[1])

    # Referenz: die lautesten Ereignisse (robust gegen einzelne Ausreißer)
    ref = np.percentile(env_db, 99.9)
    floor = ref + s.floor_db

    # lokale Maxima innerhalb der halben Sperrzeit
    local_max = signal.argrelextrema(env_db, np.greater_equal, order=half)[0]
    peaks: list[tuple[int, float]] = []
    for i in local_max:
        if env_db[i] < floor:
            continue
        a, b = max(0, i - pre_a), max(0, i - pre_b)
        background = np.median(env_db[a:b]) if b > a else env_db[: max(1, i)].min()
        rise = env_db[i] - background
        if rise < s.rise_db:
            continue
        if peaks and i - peaks[-1][0] < 2 * half:
            # gleiches Ereignis (Plateau) oder Doppelspitze: die lautere Spitze behalten
            if env_db[i] > env_db[peaks[-1][0]]:
                peaks[-1] = (i, rise)
            continue
        peaks.append((i, rise))

    cracks: list[Crack] = []
    lw = int(s.level_window_s * sr)
    for i, rise in peaks:
        # Beginn des Anstiegs: erster Frame (max. 3 ms zurück), der bis auf 10 dB an die Spitze heranreicht
        back = fr(0.003)
        j0 = max(0, i - back)
        win = env_db[j0 : i + 1]
        onset_frame = j0 + int(np.argmax(win >= env_db[i] - 10.0))
        onset_sample = onset_frame * hop
        w = seg[onset_sample : onset_sample + lw]
        rms = float(np.sqrt(np.mean(w.astype(np.float64) ** 2))) if len(w) else 0.0
        cracks.append(
            Crack(
                time=start + onset_sample / sr,
                level_db=20 * np.log10(rms + 1e-9),
                strength_db=float(rise),
                clipped=bool(len(w) and np.max(np.abs(w)) >= 0.99),
            )
        )
    # Reflexion: kurz nach einem Knall und deutlich leiser als der letzte echte Knall
    last_real: Crack | None = None
    for c in cracks:
        if last_real and c.time - last_real.time < s.echo_window_s and c.level_db < last_real.level_db - s.echo_drop_db:
            c.echo_suspect = True
        else:
            last_real = c
    real = [c for c in cracks if not c.echo_suspect]
    for a, b in zip(real, real[1:]):
        if b.time - a.time < s.close_pair_s:
            a.close_neighbor = b.close_neighbor = True
    return cracks
