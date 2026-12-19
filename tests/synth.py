"""Erzeugt künstliche Pass-Aufnahmen mit bekannten Fehlern für Tests."""

from __future__ import annotations

import numpy as np

SR = 44100


def crack(rng: np.random.Generator, amp: float, echo: bool = True) -> np.ndarray:
    """Ein Knall: breitbandiger Impuls mit Nachhall und einer Reflexion nach ~40 ms."""
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    body = rng.standard_normal(n) * np.exp(-t / 0.006)
    tail = rng.standard_normal(n) * 0.08 * np.exp(-t / 0.03)
    y = body + tail
    if echo:
        d = int(0.040 * SR)
        y[d:] += 0.18 * body[: n - d]
    return (amp * y / np.max(np.abs(y))).astype(np.float32)


def make_pass(
    interval: float = 0.088,
    jitter_ms: float = 4.0,
    offsets_ms: dict[int, float] | None = None,
    missing: set[int] | None = None,
    weak: set[int] | None = None,
    doubles: dict[int, float] | None = None,
    lead_s: float = 1.0,
    takes: int = 1,
    pause_s: float = 3.0,
    seed: int = 1,
) -> tuple[np.ndarray, list[list[float]]]:
    """Gibt (Signal, wahre Zeiten je Durchgang) zurück. Schlüssel sind Plätze 0..98."""
    rng = np.random.default_rng(seed)
    offsets_ms = offsets_ms or {}
    missing, weak, doubles = missing or set(), weak or set(), doubles or {}
    total = lead_s + takes * (99 * interval + pause_s) + 1.0
    x = (rng.standard_normal(int(total * SR)) * 1e-4).astype(np.float32)
    truth: list[list[float]] = []
    t0 = lead_s
    for _ in range(takes):
        times = []
        for k in range(99):
            pos = k % 9
            t = t0 + k * interval + (offsets_ms.get(k, 0.0) + rng.normal(0, jitter_ms)) / 1000
            times.append(t)
            if k in missing:
                continue
            amp = 0.25 * 10 ** (pos * 1.0 / 20)  # +1 dB je Position
            if k in weak:
                amp *= 10 ** (-20 / 20)
            c = crack(rng, amp)
            i = int(t * SR)
            x[i : i + len(c)] += c
            if k in doubles:
                c2 = crack(rng, amp * 0.8)
                j = int((t + doubles[k] / 1000) * SR)
                x[j : j + len(c2)] += c2
        truth.append(times)
        t0 += 99 * interval + pause_s
    return x, truth
