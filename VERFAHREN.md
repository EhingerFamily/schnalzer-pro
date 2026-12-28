# Analyseverfahren

## 1. Knaller erkennen (`analysis/onsets.py`)

1. Hochpass 1 kHz (Wind, Stimmen, Brummen weg).
2. Hüllkurve in 0,5-ms-Schritten.
3. Kandidat, wenn die Hüllkurve mindestens 12 dB über den Pegel 1,5–6 ms davor
   springt. Ein Knall steigt in unter 1 ms an, Nachschwinger innerhalb eines Knalls nicht.
4. Sperrzeit 15 ms: innerhalb davon zählt nur die lautere Spitze.
5. **Nachhall/Reflexion:** Ein Kandidat bis 65 ms nach einem Knall, der mindestens
   9 dB leiser ist, wird als Nachhall markiert. Er wird nur im Notfall einem Platz zugeordnet.
6. **Festes Echo:** Eine Wand wirft jeden Knall nach derselben Zeit zurück, Menschen treffen einen
   Abstand nicht so genau. Folgt bei mindestens 10 % der Ereignisse (und mindestens zehnmal) im selben
   Abstand (± 2,5 ms, bis 75 ms) ein mindestens 4 dB leiseres Ereignis, gelten alle diese als Echo.
   Bis zu drei Abstände werden gesucht. Beispiel Probe vom 28.12.2026: 22 und 68 ms.
7. **Doppelknaller:** Zwei echte Knaller näher als 45 ms werden als unsicher markiert.
8. Pegel: RMS der ersten 10 ms in dBFS. Übersteuerung wird markiert.

## 2. Durchgänge (`analysis/takes.py`)

Pause ≥ 1,5 s trennt Durchgänge. Blöcke mit weniger als 30 Knallern werden ignoriert.

## 3. Zuordnung zu Schnalzer und Runde (`analysis/alignment.py`)

Die Pass ist ein Raster aus 99 Plätzen. Eine dynamische Programmierung sucht die
Zuordnung mit den geringsten Kosten für: Abweichung vom Soll-Abstand, leere Plätze
(fehlender Knaller) und übrige Kandidaten (Nachhall, Störung). Ein einzelner fehlender
oder doppelter Knaller verschiebt damit die Nummerierung nicht.

**Zu acht oder zu neunt?** Mit den deutlichen Knallern (höchstens 15 dB unter dem mittleren) wird die
Pass einmal mit neun und einmal mit acht Schnalzern zugeordnet. Zu acht gilt, wenn das klar besser
passt, höchstens drei Knaller übrig bleiben und vor Nr. 1 wirklich eine Lücke ist.

Fehlt der erste oder letzte Knaller, entscheidet der Lautstärkeverlauf (Nr. 1 leise,
Nr. 9 laut), wo die Pass beginnt. Das wird im Ergebnis vermerkt.

## 4. Schuldfrage (`evaluation/rules.py`)

Je Knaller zwei Werte:

* **Abstandsfehler** = Abstand zum Vordermann − Soll-Abstand (das hört man im Rad)
* **Rasterfehler** = Abweichung von der Sollzeit (Gerade durch eine Runde davor und danach)

Ein Knaller bekommt nur dann einen eigenen Fehler, wenn beide in dieselbe Richtung
zeigen. So wird bei einem einzelnen zu frühen Knaller nicht der Hintermann
beschuldigt, und bei einem Temposprung nur der Verursacher, nicht alle, die ihm
sauber folgen.

## 5. Schwellen (vorläufig)

| Abweichung | Bewertung |
|---|---|
| < 15 ms | in Ordnung |
| 15–25 ms | Hinweis |
| ≥ 25 ms | Fehler (zu früh / zu spät) |
| ≥ 8 dB unter dem für die Position erwarteten Pegel | zu leise (Tonfehler) |

## 6. Kalibrierung an den Rupertigau-Aufnahmen 2026

Jede Wettbewerbsaufnahme enthält zwei Durchgänge.

| Pass | Platz | zugeordnet D1/D2 | Streuung Abstände D1/D2 | Taktfehler D1/D2 | Einschätzung |
|---|---|---|---|---|---|
| Ainring VI | 1. | 99 / 99 | 17,1 / 12,1 ms | 6 / 3 | Sieger-Niveau |
| Ainring I | 2. | 98 / 99 | 15,3 / 17,1 ms | 6 / 7 | Sieger-Niveau |
| Ainring V | 3. | 98 / 99 | 20,8 / 19,2 ms | 16 / 11 | Spitzenfeld |
| Ainring III | 20. | 96 / 99 | 22,5 / 21,5 ms | 15 / 17 | Platz-20-Niveau |
| Bergheim I | 30. | 99 / 99 | 21,1 / 18,9 ms | 15 / 10 | Platz 20 / Spitzenfeld |
| Anthering IV | Training | 97 / 98 | 29,5 / 31,8 ms | 27 / 28 | zu unruhig |

Einstufung nach Streuung: ≤ 17,5 ms Sieger-Niveau, ≤ 21 ms Spitzenfeld, ≤ 23 ms
Platz-20-Niveau, darüber zu unruhig. Die Preisrichter bewerten mehr als den Takt;
das ist nur ein Richtwert (Bergheim I liegt im Takt besser als sein 30. Platz).

## 7. Punkte und Platz schätzen (`evaluation/scoring.py`)

Maßstab ist das Rupertigau-Preisschnalzen 2026, Allgemeine Klasse. Gelernt wird an 152 Aufnahmen
von 2026 und 146 von 2025 mit den amtlichen Punkten.

1. Je Durchgang entstehen 17 Kennzahlen (`evaluation/features.py`) nur aus Zeit und Pegel der
   zugeordneten Knaller. Fehlerregeln und absoluter Pegel gehen nicht ein.
2. Das Modell (Logit-Skala 0–200) besteht aus einem linearen Teil mit festen Vorzeichen, damit mehr
   Fehler auch bei ungewohnten Aufnahmen Punkte kosten, und einer Support-Vektor-Regression. Das Jahr ist ein eigenes
   Merkmal, weil die Richter nicht jedes Jahr gleich streng urteilen; gerechnet wird für 2026.
3. Der Platz ist der Rang der geschätzten Punkte in der Ergebnisliste 2026.
4. Der Bereich kommt aus den Prüffehlern ähnlich eingestufter Passen: 2 von 3 lagen darin.

**Prüfung:** Jeder Verein wurde mit einem Modell geschätzt, das nur andere Vereine kennt.

| Mittlerer Fehler | Punkte |
|---|---|
| Gau 2026 (zwei Durchgänge) | 10,3 (erstes Modell 10,8) |
| Gau 2025 (zwei Durchgänge) | 8,9 |
| Passen ab 150 Punkten, beide Jahre | 6,4 |
| einzelner Durchgang | 11,7 |

Platz 2026: im Mittel 10,3 Plätze daneben. Im angezeigten Bereich lagen 65 % der Aufnahmen; er ist im
Mittel 10 Plätze breit ab geschätzten 175 Punkten und rund 30 Plätze im dichten Feld von 140 bis 174.
Dort trennen 25 Punkte etwa 50 Passen, genauer geht es mit diesen Daten nicht.

**Andere Mikrofone:** Zur Kontrolle dienten 111 Aufnahmen von sechs weiteren Preisschnalzen 2026.
Gemessen an den Gau-Punkten derselben Passen lag die Schätzung dort im Mittel je Veranstaltung zwischen
3 Punkten zu niedrig und 7 Punkten zu hoch; die einzelne Pass lag 9 bis 22 Punkte daneben, darin steckt auch
die andere Tagesform. Merkmale der Tonspur (Hüllkurve, Störabstand) hätten den Fehler am Gau weiter
gesenkt, lagen bei anderen Mikrofonen aber 7 bis 35 Punkte zu niedrig und sind deshalb nicht enthalten.

**Grenzen:** Die amtlichen Punkte gelten für beide Durchgänge zusammen, Einzelpunkte sind nicht
veröffentlicht.

**Neu lernen:**

```
pip install scikit-learn pypdf
python tools/referenz_laden.py gau2026
python tools/referenz_laden.py gau2025 2025
python tools/referenz_kennzahlen.py gau2026 gau2026/kennzahlen.csv
python tools/referenz_kennzahlen.py gau2025 gau2025/kennzahlen.csv
python tools/punktemodell_lernen.py gau2026 gau2025
```

## Bekannte Grenzen

* Zwei Knaller näher als ~15 ms verschmelzen zu einem.
* Pegel hängen stark vom Mikrofonstandort ab; Übersteuerung verfälscht sie.
* MP3 und automatische Pegelregelung von Handys verfälschen Pegel.

## Nr. 1 als Taktgeber und Übergang Nr. 9 → Nr. 1

Nr. 1 hat keinen Vordermann. Sein erster Knall ist der Startpunkt und wird nie als zu früh oder zu spät gewertet. Ab Runde 2 wird Nr. 1 nur an seinem eigenen Takt gemessen: am Abstand zu seinem Knall der Runde davor und an einer Geraden durch seine eigenen Knaller der Nachbarrunden (±3 Runden). Es gilt dieselbe Schuldregel wie für die anderen.

Der Übergang von Nr. 9 auf Nr. 1 wird keinem Schnalzer angelastet, sondern in einer eigenen Zeile bewertet, und zwar nur, wenn er deutlich auffällt: mindestens zwei Übergänge mit Lücke oder zu knapp ab 60 ms oder im Schnitt mindestens 45 ms daneben. Beim Sieger Ainring VI ist der Übergang im 1. Durchgang im Schnitt 38 ms zu knapp, und das ist nicht hörbar. Ist der Übergang im Schnitt mindestens 25 ms zu lang, ist die Runde von Nr. 1 länger als neun Abstände: Entweder ist das Tempo insgesamt zu ruhig oder die Abstände zwischen den Schnalzern sind zu eng. Ist er im Schnitt zu knapp, gilt das Umgekehrte. Fallen nur einzelne Runden auf, prüft das Programm, ob Nr. 9 davor schon daneben lag.

Ein sehr leiser erster Knall (mehr als 16 dB unter dem erwarteten Pegel) wird als unsicher markiert, weil es ein schwacher Startknall oder ein Geräusch vor dem Start sein kann.

## Lautstärke je Schnalzer und falsche Position

Je Schnalzer wird der Pegel seiner gehörten Knaller eines Durchgangs gemittelt (`evaluation/levels.py`). Die Soll-Linie ist eine Gerade durch diese neun Mittelwerte, sie steigt immer um mindestens 0,5 dB je Platz (Median der besten 50 Passen 2026: 0,65 dB).

Der Hinweis „passt eher auf Platz …“ erscheint, wenn die Reihenfolge mit mindestens zwei anderen Schnalzern nicht stimmt, jeweils um mindestens 4 dB und um mehr als die doppelte Unsicherheit der Mittelwerte. Vorgeschlagen wird der Platz, an dem der Schnalzer am wenigsten aus der Reihe fällt. Bei weniger als 6 gehörten oder mehr als 2 übersteuerten Knallern gibt es keinen Hinweis. Geprüft an 22 Durchgängen von 11 Aufnahmen: kein Hinweis bei den drei Erstplatzierten, vier Hinweise insgesamt (Anthering IV, Bergheim I zweimal, Gois III). Ob diese vier wirklich falsch standen, ist nicht bekannt; ein ungünstiger Mikrofonstandort sieht genauso aus.

## Probe mit acht Schnalzern

Zu acht bleibt der Platz von Nr. 9 frei, zwischen Nr. 8 und Nr. 1 liegt etwa der doppelte Abstand. Jeder Durchgang wird zweimal zugeordnet: mit neun Schnalzern und mit einem freien Platz 9, der nichts kostet und nie belegt wird. Ist die Zuordnung zu acht deutlich günstiger (Differenz über 45, das entspricht fünf fehlenden Knallern) und beginnt sie mit Nr. 1, spricht der Durchgang für acht. Entscheidend ist die Mehrheit der Durchgänge einer Aufnahme. Das Programm fragt danach nach, weil ein durchgehend unhörbarer Neunter genauso aussieht.

Geprüft an 11 Aufnahmen zu neunt: keine wurde fälschlich als Probe zu acht erkannt. Wurden in denselben Aufnahmen die Knaller von Nr. 9 stummgeschaltet, erkannte das Programm 10 von 11; bei der elften (Loig I) blieb jeweils ein Vorimpuls stehen. Eine echte Aufnahme zu acht lag noch nicht vor.

Zu acht ist Platz 9 „nicht besetzt“ und kein Tonfehler. Die Lücke wird wie der Übergang Nr. 9 → Nr. 1 in einer eigenen Zeile bewertet, mit zwei Abständen als Soll. In die Streuung geht sie als einfacher Abstand ein. Die Punkteschätzung entfällt.

## Pasch

Bei den Gemeinde-Preisschnalzen folgt nach den zwei Wertungsdurchgängen der Pasch. Dabei knallen alle gemeinsam in Gruppen. Das Programm hört deshalb nur wenige Ereignisse, die durch Pausen getrennt sind, und es gibt keine Reihenfolge 1 bis 9. Ein Teil gilt als Pasch, wenn er mindestens 5 Gruppen mit Pausen ab 350 ms hat und höchstens 115 Ereignisse. Bei den Pasch-Beispielen 2026 (Ainring, Wals, Waging) waren es 5 bis 13 Gruppen bei 30 bis 75 Ereignissen. Normale Durchgänge haben 1 bis 4 Gruppen bei über 90 Ereignissen. Der Pasch wird in der Wellenform grau hinterlegt, aber nicht bewertet und nicht in die Punkteschätzung einbezogen.

Bekannte Grenze: Liegt der Pasch ohne Pause von 1,5 s direkt am zweiten Durchgang (z. B. Teisendorf, Saaldorf), trennt die automatische Erkennung die beiden nicht. Dann hilft „Durchgänge anpassen“.
