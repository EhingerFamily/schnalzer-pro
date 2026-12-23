"""Schätzt Punkte und Platz, wie sie beim Rupertigau-Preisschnalzen 2026 zu erwarten wären.

Ein lineares Modell auf den Kennzahlen aus ``features.py``, gelernt an den Aufnahmen und
amtlichen Punkten der Allgemeinen Klasse. Es rechnet auf der Logit-Skala, damit die
Schätzung immer zwischen 0 und 200 Punkten bleibt.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

import numpy as np

from .features import take_features
from .rules import TakeResult

MAX_POINTS = 200.0
MIN_CRACKS = 60  # darunter ist es kein vollständiger Durchgang (Minimum der Referenzaufnahmen: 61)


def to_logit(points):
    return np.log(points / (MAX_POINTS - points))


def from_logit(z):
    return MAX_POINTS / (1 + np.exp(-z))


@dataclass
class ScoreEstimate:
    points: float
    points_low: float  # 80-%-Bereich
    points_high: float
    rank: int
    rank_best: int
    rank_worst: int
    field_size: int
    unusual: bool  # Kennzahlen außerhalb dessen, was in den Referenzaufnahmen vorkommt

    def text(self) -> str:
        ranks = f"Platz {self.rank_best}" if self.rank_best == self.rank_worst else f"Platz {self.rank_best} bis {self.rank_worst}"
        return (f"ca. {self.points:.0f} von 200 Punkten ({self.points_low:.0f} bis {self.points_high:.0f}), "
                f"etwa {ranks} von {self.field_size}")


def rank_for(points: float) -> int:
    """Platz, den diese Punktzahl 2026 bedeutet hätte (gleiche Punkte = gleicher Platz)."""
    from .referenz_2026 import POINTS

    ascending = [-p for p in POINTS]
    return min(1 + bisect_left(ascending, -points), len(POINTS))


def estimate_score(takes: list[TakeResult]) -> ScoreEstimate | None:
    """Schätzung für einen oder mehrere Durchgänge derselben Pass.

    Mehrere Durchgänge werden gemittelt. Unvollständige Durchgänge zählen nicht;
    bleibt keiner übrig, gibt es keine Schätzung (``None``).
    """
    from . import referenz_2026 as ref

    rows = [take_features(t) for t in takes if sum(s.time is not None for s in t.slots) >= MIN_CRACKS]
    if not rows:
        return None
    F = np.array(rows)
    lo, hi = np.array(ref.FEATURE_MIN), np.array(ref.FEATURE_MAX)
    unusual = bool(((F < lo) | (F > hi)).any())
    x = np.clip(F, lo, hi).mean(0)
    z = float((x - ref.MEAN) / np.array(ref.SD) @ np.array(ref.COEF)) + ref.INTERCEPT
    span = ref.RANGE_ONE_TAKE if len(rows) == 1 else ref.RANGE_TWO_TAKES
    points, low, high = (float(from_logit(v)) for v in (z, z + span[0], z + span[1]))
    return ScoreEstimate(points, low, high, rank_for(points), rank_for(high), rank_for(low), len(ref.POINTS), unusual)
