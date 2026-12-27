"""Kommandozeile: ``python -m schnalzer analyse aufnahme.mp3``."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from enum import Enum

from .evaluation.rules import Fault
from .evaluation.scoring import estimate_score
from .pipeline import analyze_file

SYMBOL = {Fault.OK: "·", Fault.EARLY: "F", Fault.LATE: "S", Fault.MISSING: "X", Fault.WEAK: "L",
          Fault.VACANT: "-"}


def _fmt(v, nd=0, unit=""):
    return "–" if v is None or v != v else f"{v:.{nd}f}{unit}"


def print_report(path: str, res) -> None:
    print(f"Datei: {path}  ({res.duration_s:.1f} s, {len(res.takes)} Durchgang/Durchgänge)")
    for a, b in res.pasch_ranges:
        print(f"Pasch bei {a:.1f}–{b:.1f} s erkannt, wird nicht bewertet.")
    if res.persons != 9:
        print(f"Auswertung für {res.persons} Schnalzer{' (automatisch erkannt)' if res.persons_detected else ''}, Platz 9 ist frei.")
    for n, t in enumerate(res.takes, 1):
        present = sum(s.time is not None for s in t.slots)
        print(f"\n=== Durchgang {n}: {t.start:.2f}–{t.end:.2f} s, {present}/{t.expected_cracks} Knaller zugeordnet ===")
        print(f"Soll-Abstand {t.interval_ms:.0f} ms | Streuung der Abstände {t.gap_sd_ms:.1f} ms | "
              f"{t.within_hint_pct:.0f} % der Knaller innerhalb ±15 ms")
        print(f"Einschätzung: {t.rating}")
        est = estimate_score([t])
        if est:
            print(f"Geschätzt (Maßstab Rupertigau 2026): {est.headline}; {est.range_text}")
        print("\nRaster (Zeile = Runde, Spalte = Schnalzer; · ok, F zu früh, S zu spät, X fehlt, L zu leise, ? unsicher)")
        print("Runde  " + " ".join(f"{p}" for p in range(1, 10)))
        for r in range(1, 12):
            row = [s for s in t.slots if s.round == r]
            cells = [("?" if s.uncertain and s.fault == Fault.OK else SYMBOL[s.fault]) for s in row]
            print(f"{r:5d}  " + " ".join(cells))
        print("\nNr  Knaller  Pegel dBFS (Soll)  Abstand Vordermann  Abweichung Ø/±   früh spät fehlt leise")
        for s in t.schnalzer:
            print(f"{s.position:2d}  {s.cracks:4d}/11  {_fmt(s.median_level_db,1):>6} ({_fmt(s.expected_level_db,1):>6})"
                  f"   {_fmt(s.mean_gap_ms,0,' ms'):>8}          {_fmt(s.mean_deviation_ms,0):>4} / {_fmt(s.sd_deviation_ms,0):<3} ms"
                  f"   {s.early:3d} {s.late:4d} {s.missing:4d} {s.weak:5d}")
        print("\nEmpfehlungen:")
        for s in t.schnalzer:
            print(f"  Nr. {s.position}: {s.recommendation}")
        for note in t.notes:
            print(f"Hinweis: {note}")
    total = estimate_score(res.takes) if len(res.takes) > 1 else None
    if total:
        print(f"\n{total.takes} Durchgänge zusammen, geschätzt: {total.headline}; {total.range_text}")


def _json_default(o):
    if isinstance(o, Enum):
        return o.value
    raise TypeError(type(o))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="schnalzer", description="Schnalzer Pro – Analyse einer Pass-Aufnahme")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyse", help="Aufnahme auswerten")
    a.add_argument("datei")
    a.add_argument("--json", help="Ergebnis zusätzlich als JSON speichern")
    a.add_argument("--schnalzer", type=int, choices=(8, 9), help="Besetzung vorgeben (sonst automatisch erkannt)")
    args = ap.parse_args(argv)
    res = analyze_file(args.datei, persons=args.schnalzer)
    print_report(args.datei, res)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(asdict(res), f, ensure_ascii=False, indent=1, default=_json_default)
    return 0


if __name__ == "__main__":
    sys.exit(main())
