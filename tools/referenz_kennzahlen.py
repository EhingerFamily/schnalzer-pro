"""Wertet alle Referenzaufnahmen aus und schreibt die Kennzahlen je Durchgang als CSV.

    python tools/referenz_kennzahlen.py <ordner mit mp3s> <kennzahlen.csv>
"""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from schnalzer.evaluation.features import FEATURE_NAMES, take_features
from schnalzer.pipeline import analyze_file


def auswerten(path: Path):
    rows = []
    try:
        res = analyze_file(path)
        for i, take in enumerate(res.takes, 1):
            found = sum(s.time is not None for s in take.slots)
            rows.append([path.name, len(res.takes), i, found, round(take.interval_ms, 2),
                         round(take.gap_sd_ms, 2), *(round(float(v), 5) for v in take_features(take))])
        return path.name, rows, None if rows else "kein Durchgang erkannt"
    except Exception as e:  # eine defekte Datei soll den Lauf nicht abbrechen
        return path.name, rows, f"{type(e).__name__}: {e}"


def main() -> None:
    files = sorted(Path(sys.argv[1]).glob("*.mp3"))
    with open(sys.argv[2], "w", newline="", encoding="utf-8") as f, ProcessPoolExecutor() as pool:
        w = csv.writer(f)
        w.writerow(["datei", "durchgaenge", "durchgang", "knaller", "abstand_ms", "streuung_ms", *FEATURE_NAMES])
        for name, rows, error in pool.map(auswerten, files):
            w.writerows(rows)
            if error:
                print(f"{name}: {error}")
    print(f"{len(files)} Dateien ausgewertet")


if __name__ == "__main__":
    main()
