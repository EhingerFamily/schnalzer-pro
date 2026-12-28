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

Probe zu acht: Der Platz von Nr. 9 bleibt frei, zwischen Nr. 8 und Nr. 1 liegt also etwa der
doppelte Abstand. Mit ``persons=8`` kostet dieser Platz nichts und wird nie belegt.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .onsets import Crack
from .takes import estimate_interval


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
    gap_sigma_s: float = 0.060  # zu acht: Streuung der Abstände zu und nach Nr. 1, der frei in die Lücke schnalzt
    persons: int = 9  # anwesende Schnalzer; Plätze dahinter bleiben in jeder Runde frei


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
    vacant = np.arange(K) % s.positions >= s.persons
    miss = np.where(vacant, 0.0, s.missing_cost)
    cum_miss = np.concatenate([[0.0], np.cumsum(miss)])  # Kosten der leeren Plätze [a, b) = cum[b]-cum[a]
    if N == 0:
        return Alignment([None] * K, [], interval, float(cum_miss[K]))
    t = np.array([c.time for c in cracks])
    assign_pen = np.array([s.echo_assign_cost if c.echo_suspect else 0.0 for c in cracks])
    xc = _extra_costs(cracks, s.extra_cost)
    cum_xc = np.concatenate([[0.0], np.cumsum(xc)])  # Summe der Verwerfkosten für [a, b) = cum[b]-cum[a]
    INF = np.inf
    kk = np.arange(K)

    # Ohne den größeren Spielraum würde die Lücke hinter Nr. 1 vermutet, wenn Nr. 1 oft zu früh kommt
    sigma = np.where((s.persons < s.positions) & (kk % s.positions <= 1), s.gap_sigma_s, s.sigma_s)

    best = np.full((N, K), INF)
    prev_i = np.full((N, K), -1, dtype=int)
    prev_k = np.full((N, K), -1, dtype=int)

    for j in range(N):
        # Start: Kandidat j ist der erste zugeordnete, alles davor verworfen
        if j <= s.max_extra_in_row:
            start = cum_xc[j] + cum_miss[:K]
            start[kk > s.max_missing_in_row] = INF
            start[vacant] = INF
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
                z2 = ((gap - dk * interval) / sigma) ** 2
                if gap < dk * interval:
                    z2 = np.minimum(z2, s.short_gap_cap)
                between = np.zeros(K)
                between[dk:] = cum_miss[dk:K] - cum_miss[1 : K - dk + 1]
                cost = cand + skip + between + z2 + assign_pen[j]
                cost[vacant] = INF
                better = cost < best[j]
                if better.any():
                    best[j, better] = cost[better]
                    prev_i[j, better] = i
                    prev_k[j, better] = kk[better] - dk

    # Ende: verbleibende Plätze fehlen, verbleibende Kandidaten verworfen
    end_cost = best + (cum_miss[K] - cum_miss[1:])[None, :] + (cum_xc[N] - cum_xc[1:])[:, None]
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


DETECT_MARGIN = 50.0  # so viel günstiger muss die Zuordnung zu acht sein (echte Probe zu acht: 77)
DETECT_MAX_LEFTOVER = 3  # so viele deutliche Knaller dürfen zu acht höchstens übrig bleiben
DETECT_MIN_GAP = 1.25  # Lücke zwischen Nr. 8 und Nr. 1, gemessen am üblichen Abstand
CLEAR_DB = 15.0  # deutlich: höchstens so viel leiser als der mittlere Knall


def looks_like_eight(cracks: list[Crack], settings: AlignmentSettings | None = None) -> bool:
    """Passt ein Durchgang besser zu acht Schnalzern mit Lücke hinter Nr. 8?

    Es zählen nur deutliche Knaller. Sonst füllt ein leises Echo von Nr. 8 den Platz von Nr. 9,
    der doch der lauteste sein müsste.

    Schnalzt ein Neunter mit, bleiben zu acht viele deutliche Knaller übrig. Der Durchgang muss
    außerdem mit Nr. 1 beginnen und die Lücke wirklich vor Nr. 1 haben. Sonst sähe ein durchgehend
    unhörbarer Schnalzer in der Mitte wie eine verschobene Pass zu acht aus. Ein durchgehend
    unhörbarer Neunter ist nicht zu unterscheiden, deshalb fragt das Programm nach. Von 125
    Wettbewerbsaufnahmen 2026 (alle zu neunt) trifft das sechs, bei denen Nr. 9 oft kaum zu hören ist.
    """
    s = settings or AlignmentSettings()
    real = [c for c in cracks if not c.echo_suspect]
    if not real:
        return False
    median = np.median([c.level_db for c in real])
    clear = [c for c in real if c.level_db > median - CLEAR_DB]
    interval = estimate_interval(clear)
    nine = align(clear, interval, replace(s, persons=s.positions))
    # Kostenvergleich ohne den größeren Spielraum für Nr. 1, sonst passt auch manche Pass zu neunt zu acht
    strict = align(clear, interval, replace(s, persons=8, gap_sigma_s=s.sigma_s))
    if strict.cost + DETECT_MARGIN >= nine.cost:
        return False
    eight = align(clear, interval, replace(s, persons=8))
    first = eight.slots[0]
    if first is None or len(eight.extras) > DETECT_MAX_LEFTOVER or any(i < first for i in eight.extras):
        return False
    gaps = [clear[b].time - clear[a].time
            for a, b in zip(eight.slots[7 :: s.positions], eight.slots[s.positions :: s.positions])
            if a is not None and b is not None]
    return bool(gaps) and float(np.median(gaps)) >= DETECT_MIN_GAP * interval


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
