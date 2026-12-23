"""Lädt Ergebnisliste und Aufnahmen des Rupertigau-Preisschnalzens (Allgemeine Klasse).

    python tools/referenz_laden.py <zielordner>          # 2026
    python tools/referenz_laden.py <zielordner> 2025     # 2025, benötigt zusätzlich pypdf

Schreibt ``ergebnisse.csv`` und die MP3s in den Zielordner. Die Dateien werden einzeln und
mit Pause geladen, vorhandene übersprungen. Die Aufnahmen gehören nicht ins Repository.
"""

import csv
import html
import io
import re
import sys
import time
import urllib.request
from pathlib import Path

BASIS = "https://www.schnalzen.de"
ZEILE = re.compile(
    r"<td>(\d+)</td>\s*<td><a href='https://www\.schnalzen\.de/inhalt/sounds/2026/gau/allgemein/([a-z0-9_-]+\.mp3)'>"
    r"([^<]*)</a></td>\s*<td>([\d.,]+)</td>", re.I)
PDF_ZEILE = re.compile(r"^\s*(\d+) (.+?)\s+(\d{1,3},[05])\s*$", re.M)
ROEMISCH = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9}
PAUSE_S = 4.0  # bei kürzeren Pausen antwortet der Server zeitweise mit 503


def holen(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def dateiname(name: str) -> str:
    """SIEZENHEIM II -> siezenheim2.mp3 (so heißen die Dateien auf der Vereinsseite)."""
    ort, _, zahl = name.upper().rpartition(" ")
    if zahl not in ROEMISCH:
        ort, zahl = name.upper(), ""
    for a, b in (("Ä", "ae"), ("Ö", "oe"), ("Ü", "ue"), ("ß", "ss")):
        ort = ort.replace(a, b)
    return re.sub("[^a-z0-9]", "", ort.lower()) + str(ROEMISCH.get(zahl, "")) + ".mp3"


def ergebnisse(jahr: str) -> list[tuple[str, str, str, str]]:
    """(Platz, Pass, Punkte, Datei) je Zeile der Ergebnisliste."""
    if jahr == "2026":
        seite = holen(f"{BASIS}/ergebnisse-rupertigau/").decode("utf-8", "replace")
        return [(p, html.unescape(n).strip(), pt.replace(",", "."), d) for p, d, n, pt in ZEILE.findall(seite)]
    from pypdf import PdfReader

    pdf = PdfReader(io.BytesIO(holen(f"{BASIS}/inhalt/downloads/preislisten/{jahr}_gau_allgemein.pdf")))
    text = "\n".join(s.extract_text() for s in pdf.pages)
    return [(p, n, pt.replace(",", "."), dateiname(n)) for p, n, pt in PDF_ZEILE.findall(text)]


def main() -> None:
    ziel = Path(sys.argv[1])
    jahr = sys.argv[2] if len(sys.argv) > 2 else "2026"
    ziel.mkdir(parents=True, exist_ok=True)
    zeilen = ergebnisse(jahr)
    with open(ziel / "ergebnisse.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["platz", "pass", "punkte", "datei"])
        w.writerows(zeilen)
    print(f"{len(zeilen)} Passen in der Ergebnisliste", flush=True)
    for *_, datei in zeilen:
        if (ziel / datei).exists():
            continue
        time.sleep(PAUSE_S)
        try:
            (ziel / datei).write_bytes(holen(f"{BASIS}/inhalt/sounds/{jahr}/gau/allgemein/{datei}"))
        except OSError as e:
            print(f"{datei}: {e}", flush=True)
    print(f"{len(list(ziel.glob('*.mp3')))} Aufnahmen vorhanden", flush=True)


if __name__ == "__main__":
    main()
