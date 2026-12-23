"""Kennzahlen eines Durchgangs für die Punkteschätzung.

Alle Kennzahlen kommen aus der fertigen Auswertung (``TakeResult``). Es werden nur
Größen verwendet, die nicht vom absoluten Aufnahmepegel abhängen, damit die Schätzung
auch bei anderem Mikrofon und Abstand sinnvoll bleibt.
"""

from __future__ import annotations

import numpy as np

from .rules import TakeResult

FEATURE_NAMES = (
    "log_streuung",  # Streuung der Abstände (ms, logarithmisch)
    "log_eigenfehler",  # mittlere eigene Abweichung (ms, logarithmisch)
    "anteil_hinweis",  # Anteil Knaller mit Abweichung >= 15 ms
    "anteil_fehler",  # Anteil Knaller mit Abweichung >= 25 ms
    "anteil_eng",  # Anteil Abstände unter halbem Soll-Abstand (Doppelknaller)
    "anteil_luecke",  # Anteil Abstände über dem 1,5-fachen Soll-Abstand
    "anteil_fehlt",  # Anteil nicht gefundener Knaller
    "pegel_streuung",  # Schwankung des Pegels je Schnalzer (dB)
    "pegel_anstieg",  # Anstieg des Pegels je Position (dB)
    "tempo_drift",  # Tempoänderung über den Durchgang (ms, Streuung der Rundenabstände)
)


def take_features(take: TakeResult) -> np.ndarray:
    """Kennzahlen eines Durchgangs in der Reihenfolge von ``FEATURE_NAMES``."""
    slots = take.slots
    n = len(slots)
    gaps = np.array([s.gap_prev_ms for s in slots if s.gap_prev_ms is not None], dtype=float)
    dev = np.array([abs(s.deviation_ms) for s in slots if s.deviation_ms is not None], dtype=float)
    if len(gaps) < 20 or len(dev) < 20:
        raise ValueError("Zu wenige Knaller für eine Punkteschätzung.")

    scatter = []
    for p in range(1, 10):
        lv = np.array([s.level_db for s in slots if s.position == p and s.level_db is not None])
        if len(lv) >= 3:
            scatter.append(lv.std())
    expected = [s.expected_level_db for s in take.schnalzer]

    # Rundenabstände: gleicher Schnalzer, eine Runde später
    t = np.array([np.nan if s.time is None else s.time for s in slots])
    laps = [np.nanmedian(t[r * 9 + 9:r * 9 + 18] - t[r * 9:r * 9 + 9]) for r in range(n // 9 - 1)
            if np.isfinite(t[r * 9 + 9:r * 9 + 18] - t[r * 9:r * 9 + 9]).any()]

    return np.array([
        np.log(gaps.std() + 1.0),
        np.log(dev.mean() + 1.0),
        (dev >= 15).mean(),
        (dev >= 25).mean(),
        (gaps < 0.5 * take.interval_ms).mean(),
        (gaps > 1.5 * take.interval_ms).mean(),
        sum(s.time is None for s in slots) / n,
        float(np.mean(scatter)) if scatter else 0.0,
        float(expected[8] - expected[0]) / 8,
        float(np.std(laps) * 1000 / 9) if len(laps) > 1 else 0.0,
    ])
