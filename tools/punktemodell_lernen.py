"""Lernt die Punkteschätzung aus Kennzahlen und Ergebnisliste und prüft sie.

    python tools/punktemodell_lernen.py <kennzahlen.csv> <ergebnisse.csv>

Schreibt ``schnalzer/evaluation/referenz_2026.py``. Geprüft wird vereinsweise: Alle Passen
eines Vereins werden zurückgehalten und mit einem Modell geschätzt, das nur andere Vereine
kennt. Aus diesen Fehlern kommen auch die angezeigten Bereiche.
"""

import csv
import re
import sys
from pathlib import Path

import numpy as np

from schnalzer.evaluation.features import FEATURE_NAMES
from schnalzer.evaluation.scoring import MAX_POINTS, from_logit, to_logit

ZIEL = Path(__file__).parents[1] / "schnalzer" / "evaluation" / "referenz_2026.py"
GRUPPEN = 10


def lernen(X, z, alpha):
    mean, sd = X.mean(0), X.std(0)
    Z = (X - mean) / sd
    coef = np.linalg.solve(Z.T @ Z + alpha * np.eye(X.shape[1]), Z.T @ (z - z.mean()))
    return mean, sd, coef, z.mean()


def anwenden(m, X):
    mean, sd, coef, b = m
    return (X - mean) / sd @ coef + b


def main() -> None:
    with open(sys.argv[2], encoding="utf-8") as f:
        liste = list(csv.DictReader(f))
    with open(sys.argv[1], encoding="utf-8") as f:
        zeilen = list(csv.DictReader(f))
    punkte = {r["datei"]: float(r["punkte"]) for r in liste}
    dateien = sorted({r["datei"] for r in zeilen if r["durchgaenge"] == "2"} & punkte.keys())
    D = np.array([[[float(r[n]) for n in FEATURE_NAMES] for r in zeilen if r["datei"] == d] for d in dateien])
    X, y = D.mean(1), np.array([punkte[d] for d in dateien])
    z = to_logit(y)

    vereine = [re.sub(r"\d*\.mp3$", "", d) for d in dateien]
    namen = sorted(set(vereine))
    np.random.default_rng(0).shuffle(namen)
    fold = np.array([namen.index(v) % GRUPPEN for v in vereine])

    def pruefen(alpha):
        ganz, einzeln = np.zeros(len(y)), np.zeros((len(y), 2))
        for k in range(GRUPPEN):
            m = lernen(X[fold != k], z[fold != k], alpha)
            ganz[fold == k] = anwenden(m, X[fold == k])
            einzeln[fold == k] = anwenden(m, D[fold == k])
        return ganz, einzeln

    alphas = np.logspace(-1, 2.5, 15)
    alpha = min(alphas, key=lambda a: np.abs(from_logit(pruefen(a)[0]) - y).mean())
    ganz, einzeln = pruefen(alpha)
    q = (0.1, 0.9)
    spanne = {1: np.quantile((z[:, None] - einzeln).ravel(), q), 2: np.quantile(z - ganz, q)}

    rang = lambda p: 1 + (np.array(list(punkte.values()))[None] > np.asarray(p)[:, None]).sum(1)  # noqa: E731
    P = from_logit(ganz)
    fehler = np.abs(P - y)
    platzfehler = np.abs(rang(P) - rang(y))
    print(f"{len(y)} Aufnahmen, {len(namen)} Vereine, alpha {alpha:.2f}")
    print(f"Punkte: mittlerer Fehler {fehler.mean():.1f}, Median {np.median(fehler):.1f}, 80 % unter {np.quantile(fehler, .8):.1f}")
    print(f"Platz: mittlerer Fehler {platzfehler.mean():.1f}, Median {np.median(platzfehler):.0f}, 80 % unter {np.quantile(platzfehler, .8):.0f}")
    print(f"Einzelner Durchgang: mittlerer Fehler {np.abs(from_logit(einzeln) - y[:, None]).mean():.1f}")
    lo, hi = from_logit(ganz + spanne[2][0]), from_logit(ganz + spanne[2][1])
    for a, b in ((0, 60), (60, 100), (100, 140), (140, 170), (170, 201)):
        s = (P >= a) & (P < b)
        print(f"  {a:3d}-{b - 1:3d} geschätzt: {s.sum():2d} Passen, Fehler {fehler[s].mean():4.1f}, "
              f"Versatz {(P - y)[s].mean():+5.1f}, im Bereich {((lo <= y) & (y <= hi))[s].mean():.0%}, "
              f"Bereichsbreite {(hi - lo)[s].mean():.0f}")
    print("  datei              platz punkte geschätzt platz (alle nur mit fremden Vereinen gelernt)")
    zeigen = ["ainring6.mp3", "ainring1.mp3", "ainring5.mp3", "ainring3.mp3", "bergheim1.mp3", "anthering4.mp3"]
    for d in zeigen + [dateien[i] for i in np.argsort(-fehler)[:6]]:
        if d in dateien:
            i = dateien.index(d)
            print(f"  {d:22s} {rang(y)[i]:3d} {y[i]:6.1f} {P[i]:6.1f} {rang(P)[i]:4d}  Bereich {lo[i]:.0f}-{hi[i]:.0f}")

    mean, sd, coef, b = lernen(X, z, alpha)
    zahlen = lambda v, n=6: "(" + ", ".join(repr(round(float(x), n)) for x in v) + ")"  # noqa: E731
    ZIEL.write_text(f'''"""Gelernte Werte aus dem Rupertigau-Preisschnalzen 2026, Allgemeine Klasse.

Erzeugt von tools/punktemodell_lernen.py, nicht von Hand ändern.
Grundlage: {len(y)} Aufnahmen mit je zwei Durchgängen, höchstens {MAX_POINTS:.0f} Punkte.
"""

FEATURES = {FEATURE_NAMES!r}
MEAN = {zahlen(mean)}
SD = {zahlen(sd)}
COEF = {zahlen(coef)}
INTERCEPT = {b:.6f}
# Kennzahlen außerhalb dieser Grenzen kamen beim Lernen nicht vor (einzelne Durchgänge)
FEATURE_MIN = {zahlen(D.min((0, 1)))}
FEATURE_MAX = {zahlen(D.max((0, 1)))}
# 80-%-Bereich der Prüffehler (Logit) für einen Durchgang und für zwei oder mehr
RANGE_ONE_TAKE = {zahlen(spanne[1], 4)}
RANGE_TWO_TAKES = {zahlen(spanne[2], 4)}
# Punkte aller {len(punkte)} Passen, absteigend
POINTS = (
''' + "".join("    " + " ".join(f"{p:g}," for p in chunk) + "\n" for chunk in
              (sorted(punkte.values(), reverse=True)[i:i + 15] for i in range(0, len(punkte), 15))) + ")\n", encoding="utf-8")


if __name__ == "__main__":
    main()
