"""Laden von Audiodateien (WAV, FLAC, MP3, OGG) als Mono-Signal."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf


def load_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Liest eine Audiodatei und gibt (mono float32 Signal im Bereich -1..1, Abtastrate) zurück."""
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    mono = data.mean(axis=1).astype(np.float32)
    return mono, int(sr)
