"""Zuordnung der erkannten Knaller zu Schnalzer (1-9) und Runde (1-11).

Einfaches Durchzählen (1, 2, ... 9, 1, ...) bricht beim ersten fehlenden oder
doppelten Knaller zusammen: ab dann würde jeder Fehler dem falschen Schnalzer
angelastet. Stattdessen wird die gesamte Pass als Raster aus 99 Plätzen
betrachtet. Eine dynamische Programmierung sucht die Zuordnung mit den geringsten
Gesamtkosten. Kosten entstehen durch

* Abweichung des Abstands vom erwarteten Raster (``(Abstand - n*T) / sigma``²).
  Zu kurze Abstände sind gedeckelt: ein einzelner verschobener Knaller erzeugt
  einen zu kurzen und einen zu langen Abstand und soll nicht doppelt bestraft
  und deshalb fälschlich als „fehlt + Störgeräusch“ gedeutet werden.
  Zu lange Abstände sind nicht gedeckelt, damit echte Lücken als „fehlt“ erkannt werden,
* einen leer bleibenden Platz (fehlender Knaller),
* einen übrig bleibenden Kandidaten (Nachhall, Störgeräusch, Doppelknaller).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .onsets import Crack


@dataclass
class AlignmentSettings:
    positions: int = 9
    rounds: int = 11
    sigma_s: float = 0.025  # erwartete Streuung eines Abstands
    short_gap_cap: float = 6.0  # Höchstkosten für einen zu kurzen Abstand (ein zu früher Knaller kostet nicht doppelt)
    echo_assign_cost: float = 10.0  # Aufschlag, wenn ein vermuteter Nachhall einem Platz zugeordnet wird
    missing_cost: float = 9.0  # Kosten für einen leeren Platz
    extra_cost: float = 6.0  # Kosten für einen übrig gebliebenen Kandidaten
    max_missing_in_row: int = 4
    max_extra_in_row: int = 4


@dataclass
class Alignment:
    slots: list[int | None]  # Index in die Kandidatenliste oder None (fehlt)
    extras: list[int]  # Kandidaten, die keinem Platz zugeordnet wurden
    interval: float  # verwendeter Soll-Abstand (Sekunden)
    cost: float


def _extra_costs(cracks: list[Crack], base: float) -> np.ndarray:
    """Übrig lassen kostet mehr, je deutlicher der Kandidat ist."""
    strength = np.array([c.strength_db for c in cracks])
    if len(strength) == 0:
        return strength
    med = np.median(strength)
    # deutlich schwächer als üblich (z. B. Nachhall) -> billiger zu verwerfen
    cost = base + np.clip((strength - med) / 4.0, -base * 0.6, base)
    echo = np.array([c.echo_suspect for c in cracks])
    cost[echo] = base * 0.3
    return cost


def align(cracks: list[Crack], interval: float, settings: AlignmentSettings | None = None) -> Alignment:
    s = settings or AlignmentSettings()
    K = s.positions * s.rounds
    N = len(cracks)
    if N == 0:
        return Alignment([None] * K, [], interval, float(K) * s.missing_cost)
    t = np.array([c.time for c in cracks])
    assign_pen = np.array([s.echo_assign_cost if c.echo_suspect else 0.0 for c in cracks])
    xc = _extra_costs(cracks, s.extra_cost)
    cum_xc = np.concatenate([[0.0], np.cumsum(xc)])  # Summe der Verwerfkosten für [a, b) = cum[b]-cum[a]
    INF = np.inf
    kk = np.arange(K)

    best = np.full((N, K), INF)
    prev_i = np.full((N, K), -1, dtype=int)
    prev_k = np.full((N, K), -1, dtype=int)

    for j in range(N):
        # Start: Kandidat j ist der erste zugeordnete, alles davor verworfen
        if j <= s.max_extra_in_row:
            start = cum_xc[j] + s.missing_cost * kk
            start[kk > s.max_missing_in_row] = INF
            start = start + assign_pen[j]
            best[j] = start
        for i in range(max(0, j - 1 - s.max_extra_in_row), j):
            skip = cum_xc[j] - cum_xc[i + 1]
            gap = t[j] - t[i]
            for dk in range(1, s.max_missing_in_row + 2):
                cand = np.full(K, INF)
                cand[dk:] = best[i, :-dk] if dk < K else INF
                if not np.isfinite(cand).any():
                    continue
                z2 = ((gap - dk * interval) / s.sigma_s) ** 2
                if gap < dk * interval:
                    z2 = min(z2, s.short_gap_cap)
                cost = cand + skip + s.missing_cost * (dk - 1) + z2 + assign_pen[j]
                better = cost < best[j]
                if better.any():
                    best[j, better] = cost[better]
                    prev_i[j, better] = i
                    prev_k[j, better] = kk[better] - dk

    # Ende: verbleibende Plätze fehlen, verbleibende Kandidaten verworfen
    end_cost = best + s.missing_cost * (K - 1 - kk)[None, :] + (cum_xc[N] - cum_xc[1:])[:, None]
    j, k = np.unravel_index(np.argmin(end_cost), end_cost.shape)
    total = float(end_cost[j, k])

    slots: list[int | None] = [None] * K
    used = set()
    while j >= 0 and k >= 0:
        slots[k] = int(j)
        used.add(int(j))
        j, k = prev_i[j, k], prev_k[j, k]
    extras = [i for i in range(N) if i not in used]
    return Alignment(slots, extras, interval, total)


def refine_phase(cracks: list[Crack], al: Alignment, positions: int = 9, margin: float = 0.1) -> tuple[Alignment, int]:
    """Prüft, ob die Zuordnung um einige Plätze verschoben besser passt.

    Fehlt der erste (oder letzte) Knaller, ist zeitlich nicht entscheidbar, ob die
    Pass bei Platz 1 oder 2 beginnt. Dann hilft der Lautstärkeverlauf: Nr. 1 ist
    der leiseste, Nr. 9 der lauteste. Gewählt wird die Verschiebung, bei der Pegel
    und Position am stärksten zusammenhängen. Rückgabe: (Zuordnung, Verschiebung).
    """
    K = len(al.slots)
    lead = next((k for k, v in enumerate(al.slots) if v is not None), K)
    trail = next((k for k, v in enumerate(reversed(al.slots)) if v is not None), K)
    if lead == K or (lead == 0 and trail == 0):
        return al, 0

    def shifted(sh: int) -> list[int | None]:
        if sh > 0:
            return [None] * sh + al.slots[: K - sh]
        if sh < 0:
            return al.slots[-sh:] + [None] * (-sh)
        return list(al.slots)

    def score(slots: list[int | None]) -> float:
        pos = np.array([k % positions + 1 for k, v in enumerate(slots) if v is not None], dtype=float)
        lv = np.array([cracks[v].level_db for v in slots if v is not None])
        if len(pos) < positions or pos.std() == 0 or lv.std() == 0:
            return -1.0
        return float(np.corrcoef(pos, lv)[0, 1])

    base = score(al.slots)
    best_sh, best_sc = 0, base
    for sh in range(-lead, trail + 1):
        if sh == 0:
            continue
        sc = score(shifted(sh))
        if sc > best_sc:
            best_sh, best_sc = sh, sc
    if best_sh == 0 or best_sc < base + margin:
        return al, 0
    return Alignment(shifted(best_sh), al.extras, al.interval, al.cost), best_sh
