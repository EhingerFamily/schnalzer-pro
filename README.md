# Schnalzer Pro

Trainingsanalyse für das Aperschnalzen. Die Software erkennt in einer Aufnahme die
einzelnen Peitschenknaller, ordnet sie den neun Schnalzern und den elf Runden zu
und zeigt, wer zu früh, zu spät oder zu leise war, mit einem konkreten Hinweis.

Stand: **Phase 0** – Analysekern mit Kommandozeile und Tests. Die Windows-Oberfläche
folgt in Phase 1.

## Installation (Entwicklung)

Voraussetzung: Python 3.11 oder neuer.

```
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux/macOS: source .venv/bin/activate)
pip install -e .[dev]
```

## Aufnahme auswerten

```
python -m schnalzer analyse pfad\zur\aufnahme.mp3
python -m schnalzer analyse aufnahme.wav --json ergebnis.json
```

Ausgabe je Durchgang:

* Anzahl zugeordneter Knaller (Soll 99), Soll-Abstand, Streuung, Einschätzung
* Raster 11 Runden × 9 Schnalzer: `·` ok, `F` zu früh, `S` zu spät, `X` fehlt, `L` zu leise, `?` unsicher
* Tabelle je Schnalzer: Pegel (Ist/Soll), Abstand zum Vordermann, Abweichung, Fehler
* Empfehlung je Schnalzer

## Tests

```
pytest                                         # synthetische Pässe mit bekannten Fehlern
SCHNALZER_REF_DIR=/pfad/zu/mp3s pytest         # zusätzlich die Rupertigau-Aufnahmen 2026
```

Aufnahmen gehören nicht ins Repository (`.gitignore` schließt Audiodateien aus).

## Aufbau

| Modul | Aufgabe |
|---|---|
| `schnalzer/audio` | Audiodateien laden (später: Aufnahme, Wiedergabe) |
| `schnalzer/analysis` | Knaller erkennen, Nachhall aussortieren, Durchgänge trennen, Zuordnung 9 × 11 |
| `schnalzer/evaluation` | Sollzeiten, Fehlerregeln, Empfehlungen, Einschätzung |
| `schnalzer/pipeline.py` | Gesamtablauf Datei → Ergebnis |
| `schnalzer/cli.py` | Kommandozeile |

Details zum Verfahren und zur Kalibrierung: [docs/analyse.md](docs/analyse.md).
