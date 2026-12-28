"""Bewertung einer zugeordneten Pass: Sollzeiten, Fehler je Knaller, Auswertung je Schnalzer.

Schuldfrage: Für jeden Knaller gibt es zwei Messwerte.

* Abstandsfehler: Abstand zum Vordermann minus Soll-Abstand. Das ist, was man
  im Rad hört.
* Rasterfehler: Abweichung von der Sollzeit. Die Sollzeit ergibt sich aus einer
  Geraden durch die Nachbarknaller (eine Runde davor bis eine Runde danach) ohne
  den Knaller selbst.

Ein Knaller bekommt nur dann einen eigenen Fehler, wenn beide in dieselbe
Richtung zeigen. Beispiele:

* Nr. 5 kommt allein zu früh: kurzer Abstand und vor dem Raster -> Nr. 5 zu früh.
  Nr. 6 hat danach einen langen Abstand, liegt aber im Raster -> kein Fehler.
* Nr. 4 kommt zu spät und alle danach schnalzen sauber hinter ihm weiter: nur
  Nr. 4 hat einen zu langen Abstand -> nur Nr. 4 zu spät. Die anderen folgen
  ihrem Vordermann richtig.

Nr. 1 ist der Taktgeber und hat keinen Vordermann. Sein erster Knall ist der
Startpunkt und kann weder zu früh noch zu spät sein. Ab Runde 2 wird Nr. 1 nur
an seinem eigenen Takt gemessen: Abstand zu seinem Knall der Runde davor
(Rundenabstand) und Abweichung von einer Geraden durch seine eigenen Knaller der
Nachbarrunden. Dieselbe Schuldregel wie oben gilt, nur mit diesen beiden Werten.
Der Übergang Nr. 9 -> Nr. 1 zählt nicht als Fehler von Nr. 1.

Probe zu acht (``persons=8``): Platz 9 ist in jeder Runde „nicht besetzt“ und kein Tonfehler.
Zwischen Nr. 8 und Nr. 1 gilt der doppelte Abstand als Soll. Ob Nr. 1 zu früh in die Lücke
schnalzt oder zu spät kommt, steht wie beim Übergang 9 -> 1 in der eigenen Zeile.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from ..analysis.alignment import Alignment
from ..analysis.onsets import Crack


class Fault(str, Enum):
    OK = "ok"
    EARLY = "zu früh"
    LATE = "zu spät"
    MISSING = "fehlt"
    WEAK = "zu leise"
    VACANT = "nicht besetzt"  # Probe zu acht: Platz des Neunten


@dataclass
class Thresholds:
    """Vorläufige Schwellen, abgeleitet aus den Rupertigau-Aufnahmen 2026.

    Sieger (Ainring VI): 90 % der Knaller innerhalb ±21 ms.
    Platz 20 (Ainring III): 90 % innerhalb ±35 ms, deutlich mehr Ausreißer über 25 ms.
    """

    hint_ms: float = 15.0  # ab hier ein Hinweis
    fault_ms: float = 25.0  # ab hier ein Fehler (zu früh / zu spät)
    weak_db: float = 8.0  # so viel leiser als für die Position erwartet = Tonfehler
    window_slots: int = 9  # Nachbarn je Seite für die Sollzeit
    blame_ratio: float = 0.4  # Rasterfehler muss mind. so groß sein (relativ), damit der Abstandsfehler zählt


@dataclass
class SlotResult:
    slot: int  # 0..98
    position: int  # 1..9
    round: int  # 1..11
    time: float | None
    expected_time: float | None
    deviation_ms: float | None  # eigener Fehler: + = zu spät, - = zu früh
    grid_deviation_ms: float | None  # Abweichung von der Sollzeit im Raster
    gap_deviation_ms: float | None  # Abstand zum Vordermann minus Soll-Abstand
    gap_prev_ms: float | None  # Abstand zum Vordermann
    level_db: float | None
    expected_level_db: float | None
    fault: Fault
    hint: bool  # Abweichung über der Hinweisschwelle, aber unter der Fehlerschwelle
    uncertain: bool
    clipped: bool = False
    round_gap_ms: float | None = None  # nur Nr. 1: Abstand zum eigenen Knall der Runde davor


@dataclass
class SchnalzerSummary:
    position: int
    cracks: int
    missing: int
    weak: int
    early: int
    late: int
    mean_deviation_ms: float
    sd_deviation_ms: float
    mean_gap_ms: float
    median_level_db: float
    expected_level_db: float
    recommendation: str


@dataclass
class TakeResult:
    start: float
    end: float
    interval_ms: float
    slots: list[SlotResult]
    schnalzer: list[SchnalzerSummary]
    extras: list[Crack]  # nicht zugeordnete Ereignisse (ohne erkannten Nachhall)
    echoes: int  # als Nachhall/Reflexion erkannte Ereignisse
    gap_sd_ms: float
    within_hint_pct: float
    rating: str
    notes: list[str] = field(default_factory=list)
    transition: str | None = None  # Bewertung des Übergangs Nr. 9 -> Nr. 1, nur wenn auffällig
    transition_dev_ms: list[tuple[int, float]] = field(default_factory=list)  # (Runde, Abweichung) je Übergang
    persons: int = 9  # anwesende Schnalzer
    echo_times: list[float] = field(default_factory=list)  # Zeitpunkte der erkannten Echos

    @property
    def expected_cracks(self) -> int:
        return sum(s.fault != Fault.VACANT for s in self.slots)


TRANSITION_MS = 60.0  # einzelner Übergang deutlich daneben
TRANSITION_MEAN_MS = 45.0  # Übergang im Schnitt deutlich daneben
TRANSITION_TREND_MS = 25.0  # ab hier gilt die Ursache als Tempo bzw. Abstände


def _transition(slots: list["SlotResult"], step: np.ndarray, th: "Thresholds", positions: int,
                persons: int = 9) -> tuple[str | None, list[tuple[int, float]]]:
    """Übergang Nr. 9 -> Nr. 1: Lücke oder zu knapp, keinem einzelnen Schnalzer angelastet.

    Nr. 1 gibt den Takt vor, Nr. 2 bis 9 reihen sich mit ihren Abständen ein. Passt die
    Rundenzeit von Nr. 1 nicht zu neun Abständen, entsteht am Übergang eine Lücke (Runde
    zu lang oder Abstände zu eng) oder es wird zu knapp (Runde zu kurz oder Abstände zu weit).
    """
    devs: list[tuple[int, float]] = []
    for s in slots:
        if s.position == 1 and s.slot > 0 and s.gap_prev_ms is not None and not np.isnan(step[s.slot]):
            devs.append((s.round, s.gap_prev_ms - (positions - persons + 1) * step[s.slot] * 1000))
    if len(devs) < 3:
        return None, devs
    d = np.array([v for _, v in devs])
    # Kalibriert an den Referenzen: Beim Sieger (Ainring VI, 1. Durchgang) ist der
    # Übergang im Schnitt 38 ms zu knapp, hörbar ist das nicht. Die Zeile erscheint
    # deshalb erst ab mindestens zwei Übergängen mit 60 ms oder einem Schnitt ab 45 ms.
    gaps = [r for r, v in devs if v >= TRANSITION_MS]
    tight = [r for r, v in devs if v <= -TRANSITION_MS]
    mean = float(d.mean())
    if len(gaps) + len(tight) < 2 and abs(mean) < TRANSITION_MEAN_MS:
        return None, devs
    parts = []
    if gaps:
        parts.append(f"{len(gaps)}× {'Lücke' if persons == positions else 'Lücke zu groß'} (Runde {', '.join(map(str, gaps))})")
    if tight:
        parts.append(f"{len(tight)}× zu knapp (Runde {', '.join(map(str, tight))})")
    text = (", ".join(parts) + ". ") if parts else ""
    if persons < positions and abs(mean) >= TRANSITION_TREND_MS:
        text += (f"Nr. 1 kommt im Schnitt {abs(mean):.0f} ms zu {'spät' if mean > 0 else 'früh'}. Die Lücke soll so lang sein, "
                 "als würde Nr. 9 mitschnalzen, also zwei Abstände.")
    elif mean >= TRANSITION_TREND_MS:
        text += (f"Im Schnitt {mean:.0f} ms zu lang. Die Runde von Nr. 1 ist länger als neun Abstände: "
                 "entweder das Tempo insgesamt etwas anziehen oder die Abstände zwischen den Schnalzern etwas weiter machen.")
    elif mean <= -TRANSITION_TREND_MS:
        text += (f"Im Schnitt {abs(mean):.0f} ms zu knapp. Die Runde von Nr. 1 ist kürzer als neun Abstände: "
                 "entweder das Tempo insgesamt etwas ruhiger nehmen oder die Abstände zwischen den Schnalzern enger machen.")
    else:
        nine = {s.round: s for s in slots if s.position == persons}
        late9 = [r for r in gaps + tight if (n := nine.get(r - 1)) is not None and n.fault in (Fault.EARLY, Fault.LATE)]
        text += "Im Schnitt passt der Übergang, es sind einzelne Runden"
        text += (f", meist weil Nr. {persons} davor schon daneben lag." if late9 else f". Auf einen gleichmäßigen Anschluss von Nr. {persons} an Nr. 1 achten.")
    return text, devs


def _expected_times(times: np.ndarray, window: int) -> tuple[np.ndarray, np.ndarray]:
    """Sollzeit und örtlicher Soll-Abstand je Platz (Gerade durch die Nachbarn)."""
    K = len(times)
    exp = np.full(K, np.nan)
    step = np.full(K, np.nan)
    idx = np.arange(K)
    for k in range(K):
        lo, hi = max(0, k - window), min(K, k + window + 1)
        sel = (idx >= lo) & (idx < hi) & (idx != k) & ~np.isnan(times)
        if sel.sum() >= 4:
            a, b = np.polyfit(idx[sel], times[sel], 1)
            exp[k] = a * k + b
            step[k] = a
    return exp, step


def _leader_expected(times: np.ndarray, positions: int, window_rounds: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """Taktgeber Nr. 1: Sollzeit und Soll-Rundenabstand je Runde aus seinen eigenen Knallern."""
    t1 = times[::positions]
    R = len(t1)
    exp = np.full(R, np.nan)
    step = np.full(R, np.nan)
    idx = np.arange(R)
    for r in range(1, R):
        sel = (np.abs(idx - r) <= window_rounds) & (idx != r) & ~np.isnan(t1)
        if sel.sum() >= 3:
            a, b = np.polyfit(idx[sel], t1[sel], 1)
            exp[r], step[r] = a * r + b, a
    return exp, step


def _own_error(grid_dev: float | None, gap_dev: float | None, th: "Thresholds") -> float | None:
    """Eigener Fehler eines Knallers aus Raster- und Abstandsfehler (siehe Moduldoku)."""
    if grid_dev is None:
        return gap_dev
    if gap_dev is None:  # Vordermann fehlt: nur das Raster zählt
        return grid_dev
    if gap_dev * grid_dev > 0 and abs(grid_dev) >= th.blame_ratio * abs(gap_dev):
        return gap_dev
    # Knaller folgt seinem Vordermann richtig oder liegt im Raster: kein eigener Fehler,
    # verbleibende kleine Abweichung als Restwert (Vorzeichen des Rasters)
    return float(np.sign(grid_dev) * min(abs(grid_dev), abs(gap_dev)))


def _level_model(levels: np.ndarray, positions: np.ndarray) -> np.ndarray:
    """Erwarteter Pegel je Position (1..9) als Gerade: Nr. 1 leise, Nr. 9 laut."""
    ok = ~np.isnan(levels)
    if ok.sum() < 9:
        return np.full(9, np.nanmedian(levels) if ok.any() else np.nan)
    med = np.array([np.nanmedian(levels[(positions == p) & ok]) if ((positions == p) & ok).any() else np.nan for p in range(1, 10)])
    good = ~np.isnan(med)
    a, b = np.polyfit(np.arange(1, 10)[good], med[good], 1)
    return a * np.arange(1, 10) + b


def _count_text(items: list[tuple[int, str]]) -> str:
    return ", ".join(f"{n}× {label}" for n, label in items if n)


def _recommend_leader(s: dict, th: Thresholds) -> str:
    parts: list[str] = []
    if s["early"] + s["late"] >= 1 or s["sd_dev"] > th.hint_ms:
        detail = _count_text([(s["early"], "zu früh"), (s["late"], "zu spät")])
        parts.append(
            f"Takt schwankt (±{s['sd_dev']:.0f} ms{', ' + detail if detail else ''}). "
            "Als Taktgeber jede Runde im exakt gleichen Abstand schnalzen; die anderen richten sich nach dir."
        )
    if s["missing"] + s["weak"] > 0:
        detail = _count_text([(s["missing"], "nicht gehört"), (s["weak"], "zu leise")])
        parts.append(f"Ton: {detail}. Auf einen sauberen, kräftigen Knall achten.")
    elif not np.isnan(s["level_gap"]) and s["level_gap"] < -3:
        parts.append(f"Insgesamt {abs(s['level_gap']):.0f} dB leiser als für Position 1 zu erwarten.")
    return " ".join(parts) if parts else "Takt sauber. Weiter so."


def _recommend(p: int, s: dict, th: Thresholds) -> str:
    if p == 1:
        return _recommend_leader(s, th)
    parts: list[str] = []
    vor = f"Nr. {p - 1}" if p > 1 else "Nr. 9 der Runde davor"
    systematic = abs(s["mean_dev"]) >= th.hint_ms * 0.8
    if s["mean_dev"] <= -th.hint_ms / 2 and (s["early"] >= 2 or systematic):
        parts.append(
            f"Kommt im Schnitt {abs(s['mean_dev']):.0f} ms zu früh ({s['early']}× deutlich). "
            f"Den Knall von {vor} bewusst abwarten und etwas später einsetzen."
        )
    elif s["mean_dev"] >= th.hint_ms / 2 and (s["late"] >= 2 or systematic):
        parts.append(
            f"Kommt im Schnitt {s['mean_dev']:.0f} ms zu spät ({s['late']}× deutlich). "
            f"Etwas früher ausholen, direkt nach dem Knall von {vor} einsetzen."
        )
    elif s["early"] + s["late"] >= 2 or s["sd_dev"] > th.fault_ms * 0.8:
        detail = _count_text([(s["early"], "zu früh"), (s["late"], "zu spät")])
        parts.append(
            f"Einsatz schwankt (±{s['sd_dev']:.0f} ms{', ' + detail if detail else ''}). "
            "An einem gleichmäßigen Rhythmus arbeiten."
        )
    if s["missing"] + s["weak"] > 0:
        detail = _count_text([(s["missing"], "nicht gehört"), (s["weak"], "zu leise")])
        parts.append(f"Ton: {detail}. Auf einen sauberen, kräftigen Knall achten.")
    elif not np.isnan(s["level_gap"]) and s["level_gap"] < -3:
        parts.append(f"Insgesamt {abs(s['level_gap']):.0f} dB leiser als für Position {p} zu erwarten.")
    return " ".join(parts) if parts else "Passt. Weiter so."


def _rating(gap_sd: float, within: float) -> str:
    """Grobe Einordnung über die Streuung der Abstände zwischen den Knallern.

    Kalibriert an den Rupertigau-Aufnahmen 2026 (Streuung je Durchgang):
    Ainring VI (1.) 12-17 ms, Ainring I (2.) 15-17 ms, Ainring V (3.) 19-21 ms,
    Ainring III (20.) 21,5-22,5 ms, Bergheim I (30.) 19-21 ms.
    Die offizielle Wertung umfasst mehr als den Takt; das ist nur ein Richtwert.
    """
    if gap_sd <= 17.5:
        return "Sieger-Niveau (sehr gleichmäßig)"
    if gap_sd <= 21.0:
        return "Spitzenfeld (gleichmäßig)"
    if gap_sd <= 23.0:
        return "Platz-20-Niveau"
    return "zu unruhig (schwankt stärker als Platz 20)"


def evaluate_take(
    cracks: list[Crack], alignment: Alignment, th: Thresholds | None = None, positions: int = 9, persons: int = 9
) -> TakeResult:
    th = th or Thresholds()
    K = len(alignment.slots)
    times = np.array([cracks[i].time if i is not None else np.nan for i in alignment.slots])
    levels = np.array([cracks[i].level_db if i is not None else np.nan for i in alignment.slots])
    pos = np.arange(K) % positions + 1
    exp_t, step = _expected_times(times, th.window_slots)
    lead_exp, lead_step = _leader_expected(times, positions)
    level_exp = _level_model(levels, pos)

    slots: list[SlotResult] = []
    for k in range(K):
        ci = alignment.slots[k]
        p, r = int(pos[k]), k // positions + 1
        e_lvl = float(level_exp[p - 1])
        if p > persons:
            slots.append(SlotResult(k, p, r, None, None if np.isnan(exp_t[k]) else float(exp_t[k]),
                                    None, None, None, None, None, None, Fault.VACANT, False, False))
            continue
        if ci is None:
            slots.append(SlotResult(k, p, r, None, None if np.isnan(exp_t[k]) else float(exp_t[k]),
                                    None, None, None, None, None, e_lvl, Fault.MISSING, False, False))
            continue
        c = cracks[ci]
        ahead = k - 1 if p > 1 else k - 1 - (positions - persons)  # Vordermann, über einen freien Platz hinweg
        gap = None if ahead < 0 or np.isnan(times[ahead]) else (c.time - times[ahead]) * 1000
        round_gap = None
        if p == 1:
            # Taktgeber: nur am eigenen Takt messen, erster Knall ist der Startpunkt
            ri = r - 1
            prev = times[k - positions] if k >= positions else np.nan
            round_gap = None if np.isnan(prev) else (c.time - prev) * 1000
            grid_dev = None if np.isnan(lead_exp[ri]) else (c.time - lead_exp[ri]) * 1000
            gap_dev = None if round_gap is None or np.isnan(lead_step[ri]) else round_gap - lead_step[ri] * 1000
            dev = None if k == 0 else _own_error(grid_dev, gap_dev, th)
        else:
            grid_dev = None if np.isnan(exp_t[k]) else (c.time - exp_t[k]) * 1000
            gap_dev = None if gap is None or np.isnan(step[k]) else gap - step[k] * 1000
            dev = _own_error(grid_dev, gap_dev, th)
        fault, hint = Fault.OK, False
        if dev is not None and abs(dev) >= th.fault_ms:
            fault = Fault.EARLY if dev < 0 else Fault.LATE
        elif dev is not None and abs(dev) >= th.hint_ms:
            hint = True
        if fault == Fault.OK and not c.clipped and c.level_db < e_lvl - th.weak_db:
            fault = Fault.WEAK
        uncertain = c.close_neighbor or (dev is None and k != 0) or (dev is not None and abs(dev) > 2.5 * th.fault_ms)
        if k == 0 and not c.clipped and c.level_db < e_lvl - 2 * th.weak_db:
            uncertain = True  # sehr leiser Startknall: evtl. Störgeräusch vor dem ersten Knall
        exp_k = lead_exp[r - 1] if p == 1 else exp_t[k]
        slots.append(SlotResult(k, p, r, c.time, None if np.isnan(exp_k) else float(exp_k),
                                dev, grid_dev, gap_dev, gap, c.level_db, e_lvl, fault, hint, uncertain, c.clipped,
                                round_gap))

    summaries: list[SchnalzerSummary] = []
    for p in range(1, persons + 1):
        mine = [s for s in slots if s.position == p]
        devs = np.array([s.deviation_ms for s in mine if s.deviation_ms is not None])
        gaps = np.array([s.gap_prev_ms for s in mine if s.gap_prev_ms is not None])
        lv = np.array([s.level_db for s in mine if s.level_db is not None])
        st = {
            "early": sum(s.fault == Fault.EARLY for s in mine),
            "late": sum(s.fault == Fault.LATE for s in mine),
            "missing": sum(s.fault == Fault.MISSING for s in mine),
            "weak": sum(s.fault == Fault.WEAK for s in mine),
            "mean_dev": float(devs.mean()) if len(devs) else 0.0,
            "sd_dev": float(devs.std()) if len(devs) else 0.0,
            "level_gap": float(np.median(lv) - level_exp[p - 1]) if len(lv) else np.nan,
        }
        summaries.append(SchnalzerSummary(
            position=p, cracks=len(mine) - st["missing"], missing=st["missing"], weak=st["weak"],
            early=st["early"], late=st["late"], mean_deviation_ms=st["mean_dev"], sd_deviation_ms=st["sd_dev"],
            mean_gap_ms=float(gaps.mean()) if len(gaps) else float("nan"),
            median_level_db=float(np.median(lv)) if len(lv) else float("nan"),
            expected_level_db=float(level_exp[p - 1]), recommendation=_recommend(p, st, th),
        ))

    # Zu acht ist der Abstand über die Lücke doppelt so lang: für die Streuung auf einen Abstand umrechnen
    spare = (positions - persons) * np.nan_to_num(step, nan=alignment.interval) * 1000
    all_gaps = np.array([s.gap_prev_ms - (spare[s.slot] if s.position == 1 else 0.0)
                         for s in slots if s.gap_prev_ms is not None])
    all_dev = np.array([s.deviation_ms for s in slots if s.deviation_ms is not None])
    gap_sd = float(all_gaps.std()) if len(all_gaps) else float("nan")
    within = float((np.abs(all_dev) < th.hint_ms).mean() * 100) if len(all_dev) else 0.0
    notes: list[str] = []
    n_unc = sum(s.uncertain for s in slots)
    if n_unc:
        notes.append(f"{n_unc} Zuordnungen unsicher (z. B. Doppelknaller oder große Abweichung). Bitte in der Wellenform prüfen.")
    first = slots[0]
    if first.time is not None and first.uncertain and first.level_db is not None and first.expected_level_db is not None \
            and first.level_db < first.expected_level_db - 2 * th.weak_db:
        notes.append(f"Der erste Knall ist sehr leise ({first.level_db:.0f} dBFS statt etwa {first.expected_level_db:.0f}). Entweder ein schwacher Startknall oder ein Geräusch vor dem Start. Bitte anhören.")
    extras = [cracks[i] for i in alignment.extras if not cracks[i].echo_suspect]
    echo_times = [cracks[i].time for i in alignment.extras if cracks[i].echo_suspect]
    if extras:
        notes.append(f"{len(extras)} zusätzliche Ereignisse keinem Schnalzer zugeordnet (Nachhall, Doppelknaller oder Störgeräusch).")
    n_clip = sum(s.clipped for s in slots)
    if n_clip:
        notes.append(f"{n_clip} Knaller übersteuert. Aufnahmepegel senken oder Mikrofon weiter weg stellen; Pegelwerte dieser Knaller sind zu niedrig gemessen.")
    present = [cracks[i] for i in alignment.slots if i is not None]
    trans, trans_devs = _transition(slots, step, th, positions, persons)
    return TakeResult(
        start=present[0].time if present else 0.0,
        end=present[-1].time if present else 0.0,
        interval_ms=alignment.interval * 1000,
        slots=slots, schnalzer=summaries,
        extras=extras, echoes=len(echo_times), echo_times=echo_times,
        gap_sd_ms=gap_sd, within_hint_pct=within, rating=_rating(gap_sd, within), notes=notes,
        transition=trans, transition_dev_ms=trans_devs, persons=persons,
    )
