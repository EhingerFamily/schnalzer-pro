"""Aufteilung einer Aufnahme in Durchgänge (Blöcke mit Schnalzen, getrennt durch Pausen)."""

from __future__ import annotations

import numpy as np

from .onsets import Crack


def split_takes(cracks: list[Crack], min_pause_s: float = 1.5, min_cracks: int = 30) -> list[list[Crack]]:
    """Trennt die Knaller an Pausen von mindestens ``min_pause_s`` Sekunden.

    Ein Durchgang dauert etwa 9 Sekunden bei rund 90 ms Abstand. Blöcke mit weniger
    als ``min_cracks`` Knallern (z. B. einzelne Probeknaller, Störgeräusche) werden verworfen.
    """
    if not cracks:
        return []
    groups: list[list[Crack]] = [[cracks[0]]]
    for prev, cur in zip(cracks, cracks[1:]):
        if cur.time - prev.time >= min_pause_s:
            groups.append([])
        groups[-1].append(cur)
    return [g for g in groups if len(g) >= min_cracks]


def estimate_interval(cracks: list[Crack]) -> float:
    """Schätzt den typischen Abstand zwischen zwei Knallern (Sekunden)."""
    t = np.array([c.time for c in cracks if not c.echo_suspect])
    gaps = np.diff(t)
    if len(gaps) == 0:
        return 0.09
    med = np.median(gaps)
    # Doppelknaller und Lücken verzerren den Median nur wenig, trotzdem nachschärfen
    core = gaps[(gaps > 0.6 * med) & (gaps < 1.5 * med)]
    return float(np.median(core)) if len(core) else float(med)
