"""Schätzt Punkte und Platz, wie sie beim Rupertigau-Preisschnalzen 2026 zu erwarten wären.

Gelernt an den Aufnahmen und amtlichen Punkten der Allgemeinen Klasse 2025 und 2026
(``tools/punktemodell_lernen.py``). Das Modell hat zwei Teile: einen linearen mit festen
Vorzeichen (mehr Fehler = weniger Punkte, gilt auch für ungewohnte Aufnahmen) und eine
Support-Vektor-Regression für die Feinheiten. Gerechnet wird auf der Logit-Skala, damit
die Schätzung immer zwischen 0 und 200 Punkten bleibt.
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


def kernel_model(x: np.ndarray, support: np.ndarray, coef: np.ndarray, gamma: float, intercept: float) -> np.ndarray:
    """Support-Vektor-Regression mit RBF-Kern für die Zeilen von ``x``."""
    d2 = ((x[:, None, :] - support[None, :, :]) ** 2).sum(-1)
    return np.exp(-gamma * d2) @ coef + intercept


@dataclass
class ScoreEstimate:
    points: float
    points_low: float  # Bereich, in dem 2 von 3 geprüften Aufnahmen lagen
    points_high: float
    rank: int
    rank_best: int
    rank_worst: int
    field_size: int
    takes: int  # Durchgänge, die in die Schätzung eingehen
    unusual: bool  # Kennzahlen außerhalb dessen, was in den Referenzaufnahmen vorkommt

    @property
    def headline(self) -> str:
        return f"etwa Platz {self.rank} von {self.field_size} · ca. {self.points:.0f} von 200 Punkten"

    @property
    def range_text(self) -> str:
        ranks = f"Platz {self.rank}" if self.rank_best == self.rank_worst else f"Platz {self.rank_best} bis {self.rank_worst}"
        return f"in 2 von 3 Fällen {ranks}, {self.points_low:.0f} bis {self.points_high:.0f} Punkte"


def rank_for(points: float) -> int:
    """Platz, den diese Punktzahl 2026 bedeutet hätte (gleiche Punkte = gleicher Platz)."""
    from .referenz_2026 import POINTS

    ascending = [-p for p in POINTS]
    return min(1 + bisect_left(ascending, -points), len(POINTS))


def estimate_score(takes: list[TakeResult]) -> ScoreEstimate | None:
    """Schätzung für einen oder mehrere Durchgänge derselben Pass.

    Mehrere Durchgänge werden gemittelt. Unvollständige Durchgänge zählen nicht;
    bleibt keiner übrig, gibt es keine Schätzung (``None``). Auch zu acht gibt es keine, denn
    der Maßstab beruht auf Passen mit neun Schnalzern.
    """
    from . import referenz_2026 as ref

    rows = [take_features(t) for t in takes if sum(s.time is not None for s in t.slots) >= MIN_CRACKS and t.persons == 9]
    if not rows:
        return None
    F = np.array(rows)
    lo, hi = np.array(ref.FEATURE_MIN), np.array(ref.FEATURE_MAX)
    unusual = bool(((F < lo) | (F > hi)).any())
    x = (np.clip(F, lo, hi).mean(0) - ref.MEAN) / np.array(ref.SD)
    z = float(kernel_model(x[None], np.array(ref.SUPPORT), np.array(ref.COEF), ref.GAMMA, ref.INTERCEPT)[0]) + float(x @ np.array(ref.LINEAR))
    table = ref.RANGE_ONE_TAKE if len(rows) == 1 else ref.RANGE_TWO_TAKES
    down, up = (float(np.interp(z, ref.RANGE_AT, [row[i] for row in table])) for i in (0, 1))
    points, low, high = (float(from_logit(v)) for v in (z, z + down, z + up))
    return ScoreEstimate(points, low, high, rank_for(points), rank_for(high), rank_for(low),
                         len(ref.POINTS), len(rows), unusual)
