"""Lädt Ergebnisliste und Aufnahmen des Rupertigau-Preisschnalzens (Allgemeine Klasse).

    python tools/referenz_laden.py <zielordner>

Schreibt ``ergebnisse.csv`` und die MP3s in den Zielordner. Die Dateien werden einzeln und
mit Pause geladen, vorhandene übersprungen. Die Aufnahmen gehören nicht ins Repository.
"""

import csv
import html
import re
import sys
import time
import urllib.request
from pathlib import Path

SEITE = "https://www.schnalzen.de/ergebnisse-rupertigau/"
ZEILE = re.compile(
    r"<td>(\d+)</td>\s*<td><a href='(https://www\.schnalzen\.de/inhalt/sounds/2026/gau/allgemein/([a-z0-9_-]+\.mp3))'>"
    r"([^<]*)</a></td>\s*<td>([\d.,]+)</td>", re.I)
PAUSE_S = 4.0  # bei kürzeren Pausen antwortet der Server zeitweise mit 503


def holen(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def main() -> None:
    ziel = Path(sys.argv[1])
    ziel.mkdir(parents=True, exist_ok=True)
    zeilen = ZEILE.findall(holen(SEITE).decode("utf-8", "replace"))
    with open(ziel / "ergebnisse.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["platz", "pass", "punkte", "datei"])
        for platz, _, datei, name, punkte in zeilen:
            w.writerow([platz, html.unescape(name).strip(), punkte.replace(",", "."), datei])
    print(f"{len(zeilen)} Passen in der Ergebnisliste", flush=True)
    for _, url, datei, _, _ in zeilen:
        if (ziel / datei).exists():
            continue
        time.sleep(PAUSE_S)
        try:
            (ziel / datei).write_bytes(holen(url))
        except OSError as e:
            print(f"{datei}: {e}", flush=True)
    print(f"{len(list(ziel.glob('*.mp3')))} Aufnahmen vorhanden", flush=True)


if __name__ == "__main__":
    main()
