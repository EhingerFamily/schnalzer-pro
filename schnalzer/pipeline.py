"""Gesamtablauf: Audiodatei -> Durchgänge -> Knaller -> Zuordnung -> Bewertung."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .analysis.alignment import AlignmentSettings, align, refine_phase
from .analysis.onsets import DetectorSettings, detect_cracks
from .analysis.takes import estimate_interval, split_takes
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


def analyze_signal(x: np.ndarray, sr: int, settings: AnalysisSettings | None = None) -> AnalysisResult:
    s = settings or AnalysisSettings()
    cracks = detect_cracks(x, sr, s.detector)
    takes: list[TakeResult] = []
    for group in split_takes(cracks):
        interval = estimate_interval(group)
        al = align(group, interval, s.alignment)
        al, shift = refine_phase(group, al, s.alignment.positions)
        take = evaluate_take(group, al, s.thresholds, s.alignment.positions)
        if shift:
            take.notes.append(
                f"Anfang/Ende der Pass anhand des Lautstärkeverlaufs um {abs(shift)} Platz/Plätze verschoben "
                "(erster oder letzter Knaller fehlt). Bitte die Nummerierung prüfen."
            )
        takes.append(take)
    return AnalysisResult(sr, len(x) / sr, takes)


def analyze_file(path: str | Path, settings: AnalysisSettings | None = None) -> AnalysisResult:
    x, sr = load_audio(path)
    return analyze_signal(x, sr, settings)
