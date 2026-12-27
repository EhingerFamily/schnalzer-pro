"""Gesamtablauf: Audiodatei -> Durchgänge -> Knaller -> Zuordnung -> Bewertung."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from .analysis.alignment import AlignmentSettings, align, looks_like_eight, refine_phase
from .analysis.onsets import DetectorSettings, detect_cracks
from .analysis.takes import estimate_interval, is_pasch, split_takes
from .audio.io import load_audio
from .evaluation.rules import TakeResult, Thresholds, evaluate_take


@dataclass
class AnalysisSettings:
    detector: DetectorSettings = field(default_factory=DetectorSettings)
    alignment: AlignmentSettings = field(default_factory=AlignmentSettings)
    thresholds: Thresholds = field(default_factory=Thresholds)


@dataclass
class AnalysisResult:
    sample_rate: int
    duration_s: float
    takes: list[TakeResult]
    take_ranges: list[tuple[float, float]] = field(default_factory=list)  # Bereiche der Durchgänge (s)
    crack_times: list[float] = field(default_factory=list)  # alle erkannten Ereignisse (für das Abspielen)
    pasch_ranges: list[tuple[float, float]] = field(default_factory=list)  # erkannter Pasch, wird nicht bewertet
    persons: int = 9  # Besetzung, mit der ausgewertet wurde
    persons_detected: bool = False  # True: vom Programm erkannt, nicht vorgegeben


TAKE_PADDING_S = 0.5


def auto_take_ranges(cracks) -> list[tuple[float, float]]:
    """Findet die Durchgänge einer langen Aufnahme selbst (Vorlauf, Pausen, Gespräche dazwischen)."""
    return [(g[0].time - TAKE_PADDING_S, g[-1].time + TAKE_PADDING_S) for g in split_takes(cracks)]


def analyze_signal(
    x: np.ndarray, sr: int, settings: AnalysisSettings | None = None,
    take_ranges: list[tuple[float, float]] | None = None, persons: int | None = None,
) -> AnalysisResult:
    """Wertet eine Aufnahme aus.

    ``take_ranges`` legt die Durchgänge von Hand fest (Start, Ende in Sekunden).
    Ohne Angabe sucht das Programm die Durchgänge selbst.
    ``persons`` legt die Besetzung fest (8 oder 9). Ohne Angabe wird sie erkannt, und zwar
    einmal für die ganze Aufnahme: bei einer Probe wechselt die Besetzung nicht.
    """
    s = settings or AnalysisSettings()
    cracks = detect_cracks(x, sr, s.detector)
    if take_ranges is None:
        take_ranges = auto_take_ranges(cracks)
    take_ranges = sorted((max(0.0, a), min(len(x) / sr, b)) for a, b in take_ranges if b > a)
    groups = []
    used_ranges: list[tuple[float, float]] = []
    pasch: list[tuple[float, float]] = []
    for a, b in take_ranges:
        group = [c for c in cracks if a <= c.time <= b]
        if len(group) < 10:
            continue
        if is_pasch(group):
            pasch.append((a, b))  # gemeinsames Schnalzen, keine Reihenfolge 1-9: nicht bewerten
            continue
        used_ranges.append((a, b))
        groups.append((group, estimate_interval(group)))

    def align_all(n: int, **changes) -> list:
        return [align(g, iv, replace(s.alignment, persons=n, **changes)) for g, iv in groups]

    detected = persons is None
    if detected:
        # Zum Erkennen ohne den größeren Spielraum für Nr. 1, sonst passt auch manche Pass zu neunt zu acht
        eights = align_all(8, gap_sigma_s=s.alignment.sigma_s)
        votes = sum(looks_like_eight(g, nine, eight) for (g, _), nine, eight in zip(groups, align_all(9), eights))
        persons = 8 if votes * 2 > len(groups) else 9

    takes: list[TakeResult] = []
    for (group, _), al in zip(groups, align_all(persons)):
        shift = 0
        if persons == s.alignment.positions:  # zu acht zeigt schon die Lücke, wo die Runde beginnt
            al, shift = refine_phase(group, al, s.alignment.positions)
        take = evaluate_take(group, al, s.thresholds, s.alignment.positions, persons)
        if shift:
            take.notes.append(
                f"Anfang/Ende der Pass anhand des Lautstärkeverlaufs um {abs(shift)} Platz/Plätze verschoben "
                "(erster oder letzter Knaller fehlt). Bitte die Nummerierung prüfen."
            )
        takes.append(take)
    return AnalysisResult(sr, len(x) / sr, takes, used_ranges, [c.time for c in cracks], pasch,
                          persons, detected)


def analyze_file(path: str | Path, settings: AnalysisSettings | None = None,
                 persons: int | None = None) -> AnalysisResult:
    x, sr = load_audio(path)
    return analyze_signal(x, sr, settings, persons=persons)
