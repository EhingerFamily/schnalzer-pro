# Schnalzer Pro

Trainingsanalyse für das Aperschnalzen. Die Software erkennt in einer Aufnahme die
einzelnen Peitschenknaller, ordnet sie den neun Schnalzern und den elf Runden zu
und zeigt, wer zu früh, zu spät oder zu leise war, mit einem konkreten Hinweis.

Stand: **Phase 2** – Aufnehmen im Programm, Abspielen (auch verlangsamt), lange
Trainingsaufnahmen mit mehreren Durchgängen werden automatisch zerlegt und lassen sich
von Hand korrigieren.

## Fertiges Programm für Windows (ohne Python)

Die neueste Version gibt es immer unter diesem festen Link:
[SchnalzerPro.exe herunterladen](https://github.com/EhingerFamily/schnalzer-pro/releases/latest/download/SchnalzerPro.exe),
danach doppelklicken.
Es ist eine einzige Datei, sie kann überall liegen (z. B. auf dem Desktop). Beim Start
erscheint sofort das Startbild mit dem Schnalzer, der Spruch darunter
(„oane, zwo, drei - dahin gehts!“) wächst mit dem Ladefortschritt; der erste Start kann bis zu einer Minute dauern.
Ein Startprotokoll liegt in `%LOCALAPPDATA%\SchnalzerPro\start.log`.

Windows zeigt beim ersten Start eventuell „Der Computer wurde durch Windows geschützt“,
weil die Datei nicht signiert ist: auf **Weitere Informationen** und dann **Trotzdem
ausführen** klicken.

**Neue Version veröffentlichen:** Versionsnummer in `pyproject.toml` und
`schnalzer/__init__.py` erhöhen und nach `main` übernehmen. GitHub baut die Datei und legt
das Release an, der feste Link zeigt danach auf die neue Version. Ohne neue Nummer entsteht
nur eine Vorschau („vorschau-…“) unter
[Releases](https://github.com/EhingerFamily/schnalzer-pro/releases).

## Einrichtung mit Python (für Entwicklung)

1. Python 3.12 von [python.org](https://www.python.org/downloads/windows/) installieren.
   Im Installer **„Add python.exe to PATH“** anhaken.
2. PowerShell öffnen und eingeben:

```powershell
cd C:\Projekte
git clone https://github.com/EhingerFamily/schnalzer-pro.git
cd schnalzer-pro
python -m venv .venv
.venv\Scripts\activate
pip install -e .
schnalzer-pro
```

Später reicht: `cd C:\Projekte\schnalzer-pro`, `.venv\Scripts\activate`, `schnalzer-pro`.

## Installation (Entwicklung)

Voraussetzung: Python 3.11 oder neuer.

```
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux/macOS: source .venv/bin/activate)
pip install -e .[dev]
```

## Programm starten (Oberfläche)

```
schnalzer-pro                      # oder: python -m schnalzer.ui
schnalzer-pro aufnahme.mp3         # öffnet die Datei gleich beim Start
```

* **● Aufnehmen** (Strg+R): Mikrofon wählen, Pegel beobachten (unter −3 dB bleiben),
  starten, die ganze Probe durchlaufen lassen, beenden. Die Aufnahme wird als WAV in
  `Dokumente\SchnalzerPro\Aufnahmen` gespeichert und sofort ausgewertet.
* **▶ Abspielen** (Leertaste): spielt den markierten Ausschnitt, ohne Markierung den sichtbaren
  Bereich. **Tempo** Original, 75 %, 50 %, 25 % oder 10 %: Jeder Knaller klingt original, nur
  die Abstände werden gedehnt. **Wiederholen** spielt den Bereich in Schleife.
* **Ausschnitt markieren** (Strg+M, oder Umschalttaste halten): in der Wellenform mit der Maus
  über den Bereich ziehen. Die blauen Ränder lassen sich verschieben, Esc hebt die Markierung
  auf. Unten steht, wie viele Knaller und Echos im Ausschnitt liegen.
* **Durchgänge anpassen**: Das Programm findet Vorlauf, Durchgänge und Pausen selbst.
  Stimmt etwas nicht, die orangen Bereiche verschieben oder in der Breite ziehen,
  „+ Durchgang“ / „– Markierten entfernen“, dann „Übernehmen und neu auswerten“.
* **Durchgang als WAV speichern**: schneidet den gewählten Durchgang als eigene Datei aus
  und zeigt danach, wo sie liegt.
* **Aufnahme öffnen** (Strg+O): WAV, MP3, FLAC oder OGG. Die Auswertung läuft im
  Hintergrund und wird automatisch im Trainingsverlauf der gewählten Pass gespeichert.
* **Pass / Schnalzer benennen / Neue Pass**: Namen der neun Positionen pflegen. Sie
  erscheinen in Raster, Tabelle und Empfehlungen.
* **Durchgang**: bei Wettbewerbsaufnahmen zwischen Durchgang 1 und 2 wechseln.
* **Wellenform**: jeder Knaller ist markiert und mit 1–9 nummeriert, Runden sind
  abwechselnd hinterlegt (R1–R11). Farbe = Bewertung (grün ok, gelb knapp, blau zu früh,
  rot zu spät, violett zu leise, grau gestrichelt fehlt, `?` unsicher, `E` Echo). Mausrad zoomt,
  Ziehen verschiebt, Klick auf einen Marker zeigt die Details.
* **Geschätzte Punkte und Platz**: über der Wellenform steht, was die Aufnahme beim
  Rupertigau-Preisschnalzen 2026 etwa gebracht hätte, alle Durchgänge zusammen, mit Bereich.
  Darunter die Schätzung nur für den gewählten Durchgang. Verfahren und Genauigkeit: VERFAHREN.md.
* **Raster** 11 Runden × 9 Schnalzer: Klick auf ein Feld springt in der Wellenform dorthin.
* **Einzelanalyse**: je Schnalzer Knaller, Pegel (Ist/Soll), Abstand zum Vordermann,
  Abweichung, Streuung, Fehlerzahlen, darunter „Was muss besser werden?“.
* **Lautstärke** (Reiter neben der Einzelanalyse): Mittelwert der 11 Runden je Schnalzer als
  Tabelle und Diagramm, dazu die ansteigende Soll-Linie. Fällt jemand deutlich aus der Reihe,
  steht dort, auf welchen Platz die Lautstärke eher passt.
* **Probe zu acht**: Fehlt in fast jeder Runde der Knall hinter Nr. 8, fragt das Programm, ob nur
  8 Schnalzer da waren. Unter **Besetzung** lässt sich das jederzeit umstellen. Zu acht zählt
  Platz 9 nicht als Tonfehler, zwischen Nr. 8 und Nr. 1 gilt der doppelte Abstand als Soll, und
  es gibt keine Punkteschätzung.
* **Trainingsverlauf** (links): Doppelklick öffnet ein früheres Training erneut.
  **Umbenennen** (F2) ändert den Namen in der Liste, nicht die Datei. **Löschen** (Entf)
  entfernt den Eintrag mit Auswertung; bei eigenen Aufnahmen kann die Audiodatei mit in den
  Papierkorb, importierte Dateien bleiben immer liegen.

Die Daten liegen lokal in `%APPDATA%\SchnalzerPro\schnalzer.db`. Audiodateien werden
nicht kopiert, nur ihr Pfad wird gespeichert.

## Aufnahme auswerten (Kommandozeile)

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
| `schnalzer/storage` | SQLite: Passen, Schnalzer-Namen, Trainings, Ergebnisse |
| `schnalzer/ui` | Windows-Oberfläche (PySide6, PyQtGraph) |
| `schnalzer/pipeline.py` | Gesamtablauf Datei → Ergebnis |
| `schnalzer/cli.py` | Kommandozeile |

Details zum Verfahren und zur Kalibrierung: [VERFAHREN.md](VERFAHREN.md).
