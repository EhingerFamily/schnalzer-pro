"""Lernt die Punkteschätzung aus Kennzahlen und Ergebnislisten und prüft sie.

    pip install scikit-learn        # nur hier nötig, nicht im Programm
    python tools/punktemodell_lernen.py <ordner 2026> <ordner 2025>

Jeder Ordner enthält ``ergebnisse.csv`` und ``kennzahlen.csv`` (siehe VERFAHREN.md).
Schreibt ``schnalzer/evaluation/referenz_2026.py``. Geprüft wird vereinsweise: Alle Passen
eines Vereins (beide Jahre) werden zurückgehalten und mit einem Modell geschätzt, das nur
andere Vereine kennt. Aus diesen Fehlern kommen auch die angezeigten Bereiche.
"""

import csv
import re
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import lsq_linear
from sklearn.svm import SVR

from schnalzer.evaluation.features import FEATURE_NAMES
from schnalzer.evaluation.scoring import MAX_POINTS, from_logit, kernel_model, to_logit

ZIEL = Path(__file__).parents[1] / "schnalzer" / "evaluation" / "referenz_2026.py"
GRUPPEN = 10
GAMMA, C, EPSILON = 0.01, 1.0, 0.1
ALPHA = 5.0  # Dämpfung des linearen Teils
# Vorzeichen des linearen Teils: diese Kennzahlen dürfen nur Punkte bringen, "tempo_drift" ist frei,
# alle anderen dürfen nur Punkte kosten
NUR_PLUS, FREI = {"pegel_q10", "pegel_anstieg"}, {"tempo_drift"}
JAHR_GEWICHT = 3.0  # Spalte für das Jahr: die Richter urteilen nicht jedes Jahr gleich streng
ANTEIL = 2 / 3  # so viele Aufnahmen sollen im angezeigten Bereich liegen
RASTER = np.round(np.linspace(-2.0, 3.0, 21), 2)  # Stützstellen (Logit) für die Bereiche
NACHBARN = 0.35  # Breite des Fensters, aus dem die Prüffehler für eine Stützstelle kommen


def laden(ordner: str):
    with open(Path(ordner) / "ergebnisse.csv", encoding="utf-8") as f:
        punkte = {r["datei"]: float(r["punkte"]) for r in csv.DictReader(f)}
    je_datei: dict[str, list] = {}
    with open(Path(ordner) / "kennzahlen.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["durchgaenge"] == "2":
                je_datei.setdefault(r["datei"], []).append([float(r[n]) for n in FEATURE_NAMES])
    dateien = sorted(je_datei.keys() & punkte.keys())
    return punkte, dateien, np.array([je_datei[d] for d in dateien])


def linear(Z, jahr, z):
    """Ridge-Regression mit festen Vorzeichen; Gewichte für Kennzahlen, Jahr und Konstante."""
    n = Z.shape[1]
    A = np.c_[Z, jahr, np.ones(len(z))]
    daempfung = np.sqrt(ALPHA) * np.eye(n + 1, n + 2)
    unten = [0 if k in NUR_PLUS else -np.inf for k in FEATURE_NAMES] + [-np.inf, -np.inf]
    oben = [np.inf if k in NUR_PLUS | FREI else 0 for k in FEATURE_NAMES] + [np.inf, np.inf]
    return lsq_linear(np.r_[A, daempfung], np.r_[z, np.zeros(n + 1)], bounds=(unten, oben)).x


def lernen(X, jahr, z):
    """Modell als (mean, sd, linear, support, coef, intercept)."""
    mean, sd = X.mean(0), X.std(0)
    Z = (X - mean) / sd
    w = linear(Z, jahr, z)
    rest = z - np.c_[Z, jahr, np.ones(len(z))] @ w
    m = SVR(gamma=GAMMA, C=C, epsilon=EPSILON).fit(np.c_[Z, jahr * JAHR_GEWICHT], rest)
    return mean, sd, w, m.support_vectors_, m.dual_coef_[0], float(m.intercept_[0])


def anwenden(m, X, jahr):
    mean, sd, w, support, coef, b = m
    Z = (X - mean) / sd
    return (np.c_[Z, jahr, np.ones(len(X))] @ w
            + kernel_model(np.c_[Z, jahr * JAHR_GEWICHT], support, coef, GAMMA, b))


def bereiche(schaetzung, rest):
    """Je Stützstelle unterer und oberer Prüffehler, gewichtet nach ähnlicher Schätzung."""
    out = []
    for g in RASTER:
        w = np.exp(-0.5 * ((schaetzung - g) / NACHBARN) ** 2) + 1e-3
        o = np.argsort(rest)
        cum = np.cumsum(w[o]) / w.sum()
        out.append([min(0.0, float(np.interp(q, cum, rest[o]))) if q < 0.5 else max(0.0, float(np.interp(q, cum, rest[o])))
                    for q in ((1 - ANTEIL) / 2, (1 + ANTEIL) / 2)])
    return np.array(out)


def main() -> None:
    p26, d26, D26 = laden(sys.argv[1])
    p25, d25, D25 = laden(sys.argv[2])
    dateien = d26 + d25
    D = np.concatenate([D26, D25])
    X = D.mean(1)
    y = np.array([p26[d] for d in d26] + [p25[d] for d in d25])
    jahr = np.r_[np.zeros(len(d26)), np.ones(len(d25))]
    z = to_logit(y)

    vereine = [re.sub(r"\d*\.mp3$", "", d) for d in dateien]
    namen = sorted(set(vereine))
    np.random.default_rng(0).shuffle(namen)
    fold = np.array([namen.index(v) % GRUPPEN for v in vereine])

    ganz, einzeln = np.zeros(len(y)), np.zeros((len(y), 2))
    for k in range(GRUPPEN):
        t = fold == k
        m = lernen(X[~t], jahr[~t], z[~t])
        ganz[t] = anwenden(m, X[t], jahr[t])
        for i in (0, 1):
            einzeln[t, i] = anwenden(m, D[t, i], jahr[t])

    liste = np.array(sorted(p26.values()))
    rang = lambda p: 1 + len(liste) - np.searchsorted(liste, p, side="right")  # noqa: E731
    P, e26 = from_logit(ganz), jahr == 0
    fehler = np.abs(P - y)
    print(f"{len(d26)} Aufnahmen 2026, {len(d25)} Aufnahmen 2025, {len(namen)} Vereine")
    for text, s in (("2026", e26), ("2025", ~e26), ("beide", e26 | True), ("beide ab 150 Punkten", y >= 150)):
        print(f"{text:21s} mittlerer Fehler {fehler[s].mean():4.1f} Punkte, Median {np.median(fehler[s]):4.1f}, 80 % unter {np.quantile(fehler[s], .8):4.1f}")
    pf = np.abs(rang(P) - rang(y))
    print(f"Platz 2026: mittlerer Fehler {pf[e26].mean():.1f}, Median {np.median(pf[e26]):.0f}")
    print(f"Einzelner Durchgang: mittlerer Fehler {np.abs(from_logit(einzeln) - y[:, None]).mean():.1f} Punkte")

    # Bereiche prüfen: Grenzen aus den anderen Vereinen
    drin, breite = np.zeros(len(y), bool), np.zeros(len(y))
    for k in range(GRUPPEN):
        t = fold == k
        b = bereiche(ganz[~t], (z - ganz)[~t])
        lo, hi = (from_logit(ganz[t] + np.interp(ganz[t], RASTER, b[:, i])) for i in (0, 1))
        drin[t], breite[t] = (lo <= y[t]) & (y[t] <= hi), rang(lo) - rang(hi)
    print(f"Im Bereich (Ziel {ANTEIL:.0%}): {drin.mean():.0%}")
    for a, b in ((0, 100), (100, 140), (140, 160), (160, 175), (175, 201)):
        s = (P >= a) & (P < b)
        print(f"  geschätzt {a:3d}-{b - 1:3d}: {s.sum():3d} Aufnahmen, im Bereich {drin[s].mean():.0%}, mittlere Breite {breite[s].mean():.0f} Plätze")
    for d in ("ainring6.mp3", "ainring1.mp3", "ainring5.mp3", "ainring3.mp3", "bergheim1.mp3", "anthering4.mp3"):
        i = d26.index(d)
        print(f"  {d:16s} amtlich {y[i]:5.1f} (Platz {rang(y[i])}), geschätzt {P[i]:5.1f} (Platz {rang(P[i])})")

    mean, sd, w, support, coef, b = lernen(X, jahr, z)
    b += w[-1]
    # Jahr 2026 (Jahr = 0) fest einrechnen: die Jahr-Spalte wird zu einem Faktor je Stützvektor
    coef = coef * np.exp(-GAMMA * support[:, -1] ** 2)
    support = support[:, :-1]
    eins = bereiche(einzeln.ravel(), (z[:, None] - einzeln).ravel())
    zwei = bereiche(ganz, z - ganz)
    zahlen = lambda v, n=5: "(" + ", ".join(f"{round(float(x), n):g}" for x in v) + ")"  # noqa: E731
    tabelle = lambda M, n: "(\n" + "".join(f"    {zahlen(r, n)},\n" for r in M) + ")"  # noqa: E731
    punkte = sorted(p26.values(), reverse=True)
    ZIEL.write_text(f'''"""Gelernte Werte aus dem Rupertigau-Preisschnalzen 2025 und 2026, Allgemeine Klasse.

Erzeugt von tools/punktemodell_lernen.py, nicht von Hand ändern.
Grundlage: {len(d26)} Aufnahmen 2026 und {len(d25)} Aufnahmen 2025, höchstens {MAX_POINTS:.0f} Punkte.
"""

FEATURES = {FEATURE_NAMES!r}
MEAN = {zahlen(mean)}
SD = {zahlen(sd)}
# Kennzahlen außerhalb dieser Grenzen kamen beim Lernen nicht vor (einzelne Durchgänge)
FEATURE_MIN = {zahlen(D.min((0, 1)) - 1e-5)}
FEATURE_MAX = {zahlen(D.max((0, 1)) + 1e-5)}
# Prüffehler (Logit) nach unten und oben je geschätztem Wert: 2 von 3 Aufnahmen liegen dazwischen
RANGE_AT = {zahlen(RASTER)}
RANGE_ONE_TAKE = {tabelle(eins, 3)}
RANGE_TWO_TAKES = {tabelle(zwei, 3)}
# Punkte aller {len(punkte)} Passen 2026, absteigend
POINTS = (
''' + "".join("    " + " ".join(f"{p:g}," for p in punkte[i:i + 15]) + "\n" for i in range(0, len(punkte), 15)) + f''')
GAMMA = {GAMMA}
INTERCEPT = {b:.6f}
LINEAR = {zahlen(w[:-2])}
COEF = {zahlen(coef)}
SUPPORT = {tabelle(support, 3)}
''', encoding="utf-8")


if __name__ == "__main__":
    main()
