"""Kennzahlen eines Durchgangs für die Punkteschätzung.

Grundlage sind nur Zeit und Pegel der zugeordneten Knaller. Die Kennzahlen hängen damit
weder von den Fehlerregeln in ``rules.py`` noch vom absoluten Aufnahmepegel ab. Merkmale
der Tonspur selbst (Rauschen, Hüllkurve) fehlen absichtlich: Sie verbessern die Schätzung
nur bei gleicher Aufnahmetechnik und führen bei anderen Mikrofonen in die Irre.
"""

from __future__ import annotations

import numpy as np

from .rules import TakeResult

FEATURE_NAMES = (
    "log_streuung",  # Streuung der Abstände (ms, logarithmisch)
    "log_eigenfehler",  # mittlere eigene Abweichung (ms, logarithmisch)
    "anteil_hinweis",  # Anteil Knaller mit Abweichung >= 15 ms
    "anteil_fehler",  # ... >= 25 ms
    "anteil_grob",  # ... > 40 ms
    "anteil_eng",  # Anteil Abstände unter halbem Soll-Abstand (Doppelknaller)
    "anteil_luecke",  # Anteil Abstände über dem 1,5-fachen Soll-Abstand
    "anteil_fehlt",  # Anteil nicht gefundener Knaller
    "log_abstand_q50",  # Abstandsfehler: Median (ms, logarithmisch)
    "log_abstand_q75",  # ... 75 % liegen darunter
    "log_abstand_q90",  # ... 90 % liegen darunter
    "pegel_streuung",  # Schwankung des Pegels je Schnalzer (dB)
    "pegel_reststreuung",  # Schwankung um den erwarteten Pegelanstieg (dB)
    "anteil_leise",  # Anteil Knaller mehr als 6 dB unter dem erwarteten Pegel
    "pegel_q10",  # leiseste 10 % gegenüber dem mittleren Pegel (dB)
    "pegel_anstieg",  # Anstieg des Pegels je Position (dB)
    "tempo_drift",  # Streuung der Rundenabstände (ms je Knaller)
)

POSITIONS = 9
WINDOW = 9  # Nachbarn je Seite für die Sollzeit
BLAME_RATIO = 0.4  # so viel des Abstandsfehlers muss auch im Raster sichtbar sein


def _expected(times: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Sollzeit und örtlicher Soll-Abstand je Platz: Gerade durch die Nachbarn."""
    n = len(times)
    idx = np.arange(n)
    known = np.isfinite(times)
    expected, step = np.full(n, np.nan), np.full(n, np.nan)
    for k in range(n):
        sel = known & (abs(idx - k) <= WINDOW) & (idx != k)
        if sel.sum() >= 4:
            step[k], offset = np.polyfit(idx[sel], times[sel], 1)
            expected[k] = step[k] * k + offset
    return expected, step


def _own_deviation(grid: np.ndarray, gap: np.ndarray) -> np.ndarray:
    """Eigener Fehler je Knaller: Abstandsfehler, soweit er nicht vom Vordermann kommt."""
    own = np.sign(grid) * np.minimum(abs(grid), abs(gap))
    guilty = (gap * grid > 0) & (abs(grid) >= BLAME_RATIO * abs(gap))
    own = np.where(guilty, gap, own)
    own = np.where(np.isnan(gap), grid, own)  # Vordermann fehlt: nur das Raster zählt
    own = np.where(np.isnan(grid), gap, own)
    own[0] = np.nan  # der erste Knall gibt den Takt vor und kann nicht falsch liegen
    return own[np.isfinite(own)]


def take_features(take: TakeResult) -> np.ndarray:
    """Kennzahlen eines Durchgangs in der Reihenfolge von ``FEATURE_NAMES``."""
    n = len(take.slots)
    t = np.array([np.nan if s.time is None else s.time for s in take.slots]) * 1000
    level = np.array([np.nan if s.time is None else s.level_db for s in take.slots])
    pos = np.arange(n) % POSITIONS
    heard = np.isfinite(t)

    expected, step = _expected(t)
    gap = np.diff(t, prepend=np.nan)
    gap_error = gap - step
    dev = abs(_own_deviation(t - expected, gap_error))
    gaps = gap[np.isfinite(gap)]
    gap_error = abs(gap_error[np.isfinite(gap_error)])
    if len(gaps) < 20 or len(dev) < 20:
        raise ValueError("Zu wenige Knaller für eine Punkteschätzung.")

    by_position = [level[(pos == p) & heard] for p in range(POSITIONS)]
    filled = np.array([p for p in range(POSITIONS) if len(by_position[p])])
    slope, base = np.polyfit(filled, [np.median(by_position[p]) for p in filled], 1)
    rest = (level - (slope * pos + base))[heard]
    scatter = [lv.std() for lv in by_position if len(lv) >= 3]

    laps = np.diff(t.reshape(-1, POSITIONS), axis=0)
    laps = np.array([np.nanmedian(r) for r in laps if np.isfinite(r).any()])

    q50, q75, q90 = np.log(np.quantile(gap_error, (0.5, 0.75, 0.9)) + 1)
    return np.array([
        np.log(gaps.std() + 1),
        np.log(dev.mean() + 1),
        (dev >= 15).mean(),
        (dev >= 25).mean(),
        (dev > 40).mean(),
        (gaps < 0.5 * take.interval_ms).mean(),
        (gaps > 1.5 * take.interval_ms).mean(),
        1 - heard.mean(),
        q50, q75, q90,
        float(np.mean(scatter)) if scatter else 0.0,
        rest.std(),
        (rest < -6).mean(),
        np.quantile(level[heard], 0.1) - np.median(level[heard]),
        slope,
        float(laps.std() / POSITIONS) if len(laps) > 1 else 0.0,
    ])
