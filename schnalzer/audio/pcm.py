"""Umrechnung zwischen NumPy-Signal und Rohdaten (PCM) sowie das verlangsamte Abspielen."""

from __future__ import annotations

import numpy as np
from scipy import signal


def stretch_events(x: np.ndarray, sr: int, onsets_s: list[float] | np.ndarray, speed: float,
                   start_s: float = 0.0, end_s: float | None = None, fade_s: float = 0.004) -> np.ndarray:
    """Verlangsamt einen Ausschnitt, ohne die Knaller zu verfälschen.

    Normales Verlangsamen macht Knaller dumpf (tiefer), Zeitdehnungs-Verfahren
    verdoppeln oder verschmieren kurze Impulse. Hier wird stattdessen jeder Knaller
    unverändert abgespielt und nur der Abstand bis zum nächsten Knaller um
    ``1 / speed`` gedehnt (mit Stille aufgefüllt). Takt-Abweichungen werden dadurch
    proportional größer und besser hörbar.
    """
    end_s = len(x) / sr if end_s is None else end_s
    i0, i1 = max(0, int(start_s * sr)), min(len(x), int(end_s * sr))
    seg = x[i0:i1].astype(np.float32)
    if speed >= 0.999 or len(seg) == 0:
        return seg.copy()
    rel = sorted({int((t - start_s) * sr) for t in onsets_s if start_s < t < end_s})
    bounds = [0] + [b for b in rel if 0 < b < len(seg)] + [len(seg)]
    out = np.zeros(int(round(len(seg) / speed)) + 1, dtype=np.float32)
    nf = max(1, int(fade_s * sr))
    for a, b in zip(bounds, bounds[1:]):
        da, db = int(round(a / speed)), int(round(b / speed))
        length = db - da
        piece = seg[a:b]
        n = min(len(piece), length)
        chunk = piece[:n].copy()
        if length > len(piece) and n > nf:
            chunk[-nf:] *= np.linspace(1.0, 0.0, nf, dtype=np.float32)  # weich in die Stille
        out[da : da + n] = chunk
    return out[: int(round(len(seg) / speed))]


def to_pcm(y: np.ndarray, sr: int, out_rate: int, channels: int, sample_format: str) -> bytes:
    """float32 Mono -> Rohdaten im Format des Ausgabegeräts."""
    if out_rate != sr:
        g = np.gcd(int(out_rate), int(sr))
        y = signal.resample_poly(y, out_rate // g, sr // g).astype(np.float32)
    y = np.clip(y, -1.0, 1.0)
    if channels > 1:
        y = np.repeat(y[:, None], channels, axis=1).reshape(-1)
    if sample_format == "int16":
        return (y * 32767).astype("<i2").tobytes()
    if sample_format == "int32":
        return (y * 2147483647).astype("<i4").tobytes()
    if sample_format == "uint8":
        return ((y * 127) + 128).astype(np.uint8).tobytes()
    return y.astype("<f4").tobytes()


def from_pcm(data: bytes, channels: int, sample_format: str) -> np.ndarray:
    """Rohdaten vom Mikrofon -> float32 Mono."""
    if sample_format == "int16":
        y = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
    elif sample_format == "int32":
        y = np.frombuffer(data, dtype="<i4").astype(np.float32) / 2147483648.0
    elif sample_format == "uint8":
        y = (np.frombuffer(data, dtype=np.uint8).astype(np.float32) - 128) / 128.0
    else:
        y = np.frombuffer(data, dtype="<f4").astype(np.float32)
    if channels > 1:
        n = len(y) // channels
        y = y[: n * channels].reshape(n, channels).mean(axis=1)
    return y
