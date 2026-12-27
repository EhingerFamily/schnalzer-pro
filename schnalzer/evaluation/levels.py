"""Lautstärke je Schnalzer: Mittelwert über die 11 Runden und Hinweis auf eine falsche Position.

Üblich ist, dass es nach hinten lauter wird: Nr. 1 ist der leiseste, Nr. 9 der lauteste.
Einzelne Knaller streuen stark (2 bis 6 dB), deshalb zählt der Mittelwert. Ein Hinweis auf
eine andere Position erscheint nur, wenn ein Schnalzer deutlich aus der Reihe fällt: Mit
mindestens zwei anderen stimmt die Reihenfolge nicht, jeweils um mindestens 4 dB und um mehr
als die doppelte Unsicherheit der Mittelwerte. Kleinere Verdreher haben auch die besten Passen
(beim Sieger Ainring VI ist Nr. 9 rund 2 dB leiser als Nr. 6 bis 8).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .rules import Fault, SlotResult

MISPLACED_DB = 4.0
MIN_CRACKS = 6  # weniger gehörte Knaller ergeben keinen brauchbaren Mittelwert
MAX_CLIPPED = 2  # ab drei übersteuerten Knallern ist der Mittelwert zu niedrig gemessen
MIN_SLOPE_DB = 0.5  # die Sollgerade steigt immer; Median der besten 50 Passen 2026: 0,65 dB je Position
FLAT_SLOPE_DB = 0.25  # darunter steigt die Lautstärke praktisch nicht an


@dataclass
class PositionLevel:
    position: int  # 1..9, zu acht 1..8
    levels_db: list[float]  # gehörte Knaller, höchstens 11
    clipped: int
    mean_db: float | None
    sd_db: float | None
    target_db: float | None = None  # Sollgerade durch die Mittelwerte, steigt immer an
    rank: int | None = None  # 1 = leisester
    suggested: int | None = None  # nur wenn die Lautstärke deutlich zu einem anderen Platz passt

    @property
    def usable(self) -> bool:
        return len(self.levels_db) >= MIN_CRACKS and self.clipped <= MAX_CLIPPED


@dataclass
class LevelOverview:
    positions: list[PositionLevel] = field(default_factory=list)
    slope_db: float | None = None  # gemessener Anstieg je Position

    @property
    def misplaced(self) -> list[PositionLevel]:
        return [p for p in self.positions if p.suggested is not None]

    @property
    def flat(self) -> bool:
        return self.slope_db is not None and self.slope_db < FLAT_SLOPE_DB


def _conflict_db(a: PositionLevel, b: PositionLevel) -> float:
    """Um wie viel dB die Reihenfolge von a und b verdreht ist (<= 0: stimmt)."""
    front, back = (a, b) if a.position < b.position else (b, a)
    return front.mean_db - back.mean_db


def _clear_conflict(a: PositionLevel, b: PositionLevel) -> bool:
    error = np.sqrt(a.sd_db**2 / len(a.levels_db) + b.sd_db**2 / len(b.levels_db))
    return _conflict_db(a, b) >= max(MISPLACED_DB, 2 * error)


def _best_position(p: PositionLevel, others: list[PositionLevel], persons: int) -> int:
    """Platz, an dem p am wenigsten aus der Reihe fällt; bei Gleichstand der nächste zum jetzigen."""
    def cost(place: int) -> float:
        # Rückt p auf einen anderen Platz, rutschen die Schnalzer dazwischen um eins auf
        total = 0.0
        for o in others:
            at = o.position - (o.position > p.position)
            total += max(0.0, o.mean_db - p.mean_db if at < place else p.mean_db - o.mean_db)
        return total

    return min(range(1, persons + 1), key=lambda q: (round(cost(q), 6), abs(q - p.position)))


def level_overview(slots: list[SlotResult]) -> LevelOverview:
    out = []
    persons = 8 if any(s.fault == Fault.VACANT for s in slots) else 9
    for p in range(1, persons + 1):
        heard = [s for s in slots if s.position == p and s.level_db is not None]
        lv = [float(s.level_db) for s in heard]
        out.append(PositionLevel(
            p, lv, sum(s.clipped for s in heard),
            float(np.mean(lv)) if lv else None, float(np.std(lv, ddof=1)) if len(lv) > 1 else None,
        ))
    present = [p for p in out if p.mean_db is not None]
    if len(present) < 2:
        return LevelOverview(out)
    x = np.array([p.position for p in present], dtype=float)
    y = np.array([p.mean_db for p in present])
    slope = float(np.polyfit(x, y, 1)[0])
    for p in out:
        p.target_db = float(y.mean() + max(slope, MIN_SLOPE_DB) * (p.position - x.mean()))
    for n, p in enumerate(sorted(present, key=lambda p: p.mean_db), 1):
        p.rank = n
    usable = [p for p in present if p.usable]
    for p in usable:
        others = [o for o in usable if o is not p]
        if sum(_clear_conflict(p, o) for o in others) >= 2:
            q = _best_position(p, others, persons)
            p.suggested = q if q != p.position else None
    return LevelOverview(out, slope)
