"""Startbild: ein Schnalzer mit Goaßl, darunter der Spruch, der mit dem Laden wächst.

Die Zeichnung ist selbst erstellt (kein fremdes Foto) und liegt als SVG im Code. Damit
braucht die .exe keine Zusatzdatei, und ``packaging/make_splash.py`` nutzt dasselbe Bild.
"""

from __future__ import annotations

import math

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

WIDTH, HEIGHT = 720, 440
TEXT_Y = 404  # senkrechte Mitte des Spruchs
TEXT_PX = 28
TEXT_FONT = "Georgia"
TEXT_COLOR = "#1f3d2b"

# Der Spruch in vier Teilen, einer je Ladeschritt
WORDS = ("oane,", " zwo,", " drei", " - dahin gehts!")

# Verlauf der Goaßl vom Stecken bis zum Ende (Stützpunkte im Bild)
_WHIP = [(512, 66), (548, 34), (606, 28), (654, 58), (668, 112), (640, 160), (592, 168), (562, 140), (578, 112), (612, 116)]


def _whip_path() -> str:
    """Die Goaßl als Fläche, die zum Ende hin dünn ausläuft (Catmull-Rom durch die Stützpunkte)."""
    p = [_WHIP[0], *_WHIP, _WHIP[-1]]
    line = []
    for i in range(1, len(p) - 2):
        for k in range(12):
            t = k / 12
            line.append(tuple(
                0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
                for a, b, c, d in zip(p[i - 1], p[i], p[i + 1], p[i + 2])
            ))
    line.append(_WHIP[-1])
    left, right = [], []
    for i, (x, y) in enumerate(line):
        (x0, y0), (x1, y1) = line[max(i - 1, 0)], line[min(i + 1, len(line) - 1)]
        n = math.hypot(x1 - x0, y1 - y0) or 1.0
        w = 3.6 * (1 - i / (len(line) - 1)) + 0.7
        dx, dy = -(y1 - y0) / n * w, (x1 - x0) / n * w
        left.append((x + dx, y + dy))
        right.append((x - dx, y - dy))
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in left + right[::-1]) + " Z"


def _burst(cx: float, cy: float) -> str:
    """Kurze Strahlen rund um das Ende der Goaßl: der Knall."""
    rays = []
    for k in range(10):
        a = math.radians(36 * k + 10)
        r0, r1 = 9, 24 if k % 2 else 17
        rays.append(f"M{cx + r0 * math.cos(a):.1f} {cy + r0 * math.sin(a):.1f} "
                    f"L{cx + r1 * math.cos(a):.1f} {cy + r1 * math.sin(a):.1f}")
    return " ".join(rays)


def svg() -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">
<defs>
 <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#5b9bd0"/><stop offset="0.75" stop-color="#d3e7f3"/></linearGradient>
</defs>
<rect width="{WIDTH}" height="{HEIGHT}" fill="url(#sky)"/>
<!-- Berge -->
<path d="M0 250 L70 196 L118 226 L196 146 L250 200 L292 172 L372 246 L446 190 L500 226 L584 158 L650 214 L720 176 V340 H0 Z" fill="#8fb0c9"/>
<path d="M196 146 L250 200 L232 196 L216 208 L200 188 L184 204 L164 180 Z M584 158 L629 197 L612 194 L596 206 L580 188 L564 198 L548 185 Z
 M70 196 L97 213 L84 214 L70 222 L56 212 L44 216 Z M446 190 L478 211 L462 210 L446 222 L434 210 L420 210 Z" fill="#f6fafc"/>
<path d="M0 286 Q90 240 190 274 T390 268 T570 270 T720 256 V350 H0 Z" fill="#5d8579"/>
<!-- Schnee -->
<path d="M0 312 Q150 282 340 304 T720 296 V{HEIGHT} H0 Z" fill="#f7fafc"/>
<path d="M0 352 Q200 326 420 346 T720 338 V{HEIGHT} H0 Z" fill="#e9f1f6"/>
<!-- Baeume -->
<g fill="#2f5a47">
 <path d="M60 262 l15 26 h-8 l13 22 h-40 l13 -22 h-8 Z M104 272 l12 21 h-6 l10 18 h-32 l10 -18 h-6 Z M28 276 l11 19 h-6 l9 16 h-28 l9 -16 h-6 Z"/>
 <path d="M664 252 l15 26 h-8 l13 22 h-40 l13 -22 h-8 Z M700 262 l12 21 h-6 l10 18 h-32 l10 -18 h-6 Z"/>
</g>
<text x="36" y="70" font-family="Georgia" font-weight="bold" font-size="42" fill="#ffffff">Schnalzer Pro</text>
<!-- Schnalzer: Nullpunkt zwischen den Fuessen -->
<ellipse cx="440" cy="366" rx="74" ry="8" fill="#c3d3de"/>
<g transform="translate(440 366) scale(1.12)">
 <!-- Struempfe und Haferlschuhe -->
 <g fill="none" stroke-linecap="round" stroke="#e4e0d2" stroke-width="14"><path d="M-27 -58 L-33 -14 M27 -58 L34 -14"/></g>
 <g fill="none" stroke="#3b6e4d" stroke-width="3"><path d="M-35 -52 L-20 -50 M20 -50 L35 -52"/></g>
 <path d="M-26 -14 V0 H-52 Q-54 -7 -44 -10 L-39 -15 Z M27 -14 V0 H54 Q56 -7 46 -10 L41 -15 Z" fill="#33241b"/>
 <!-- Lederhose -->
 <path d="M-21 -134 H21 L39 -62 Q28 -56 16 -60 L1 -104 L-16 -60 Q-28 -56 -39 -62 Z" fill="#6f4a2c"/>
 <path d="M-10 -132 V-114 H10 V-132 M-35 -72 L-32 -84 M35 -72 L32 -84" fill="none" stroke="#c9a55c" stroke-width="1.6"/>
 <!-- Arm in der Huefte -->
 <path d="M-20 -178 L-49 -156 L-25 -134" fill="none" stroke="#e3e6e4" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
 <circle cx="-23" cy="-133" r="6" fill="#e8b48f"/>
 <!-- Hemd -->
 <path d="M-9 -190 L-25 -183 L-22 -130 H22 L25 -183 L9 -190 Z" fill="#fbfbf8"/>
 <!-- Hosentraeger -->
 <path d="M-15 -187 L-13 -131 M15 -187 L13 -131" fill="none" stroke="#3b6e4d" stroke-width="5"/>
 <path d="M-14 -162 H14" fill="none" stroke="#3b6e4d" stroke-width="9"/>
 <path d="M-7 -162 H7" stroke="#e2c26f" stroke-width="2.5"/>
 <!-- Kopf -->
 <path d="M-6 -200 H6 V-187 L0 -181 L-6 -187 Z" fill="#dba27c"/>
 <path d="M-7 -188 L0 -182 L7 -188 L8 -180 L0 -183 L-8 -180 Z" fill="#b3342d"/>
 <ellipse cx="0" cy="-206" rx="13" ry="15" fill="#edbd98"/>
 <circle cx="-13" cy="-205" r="3" fill="#dba27c"/><circle cx="13" cy="-205" r="3" fill="#dba27c"/>
 <circle cx="-5" cy="-207" r="1.5" fill="#2b2018"/><circle cx="5" cy="-207" r="1.5" fill="#2b2018"/>
 <path d="M-7 -199 Q0 -203 7 -199 Q4 -196.500 0 -198 Q-4 -196.500 -7 -199 Z" fill="#5a3a22"/>
 <path d="M-4 -194.500 Q0 -192 4 -194.500" fill="none" stroke="#a4553f" stroke-width="1.4" stroke-linecap="round"/>
 <!-- Hut mit Feder -->
 <path d="M-15 -231 Q-22 -250 -14 -256 Q-9 -250 -12 -231 Z" fill="#f4f1e6"/>
 <path d="M-14 -217 L-12 -234 Q0 -242 12 -234 L14 -217 Z" fill="#2f5a3c"/>
 <path d="M-14 -217 L-13.400 -222 Q0 -225 13.400 -222 L14 -217 Z" fill="#d2b15a"/>
 <path d="M-24 -214 Q0 -223 24 -214 Q0 -209 -24 -214 Z" fill="#26492f"/>
 <!-- Stecken der Goassl -->
 <path d="M46 -222 L65 -267" stroke="#7a4f2a" stroke-width="5" stroke-linecap="round"/>
 <!-- Arm oben -->
 <path d="M19 -178 L52 -188 L49 -222" fill="none" stroke="#fbfbf8" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
 <path d="M19 -171.500 L55 -182 M58 -190 L55.500 -220" fill="none" stroke="#d3dadb" stroke-width="1.5"/>
 <circle cx="49" cy="-230" r="6.500" fill="#e8b48f"/>
</g>
<!-- Goassl und Knall -->
<path d="{_whip_path()}" fill="#4a3320"/>
<path d="{_burst(*_WHIP[-1])}" fill="none" stroke="#d9480f" stroke-width="3.2" stroke-linecap="round"/>
</svg>"""


def render() -> QtGui.QImage:
    """Das Startbild ohne Spruch."""
    img = QtGui.QImage(WIDTH, HEIGHT, QtGui.QImage.Format_RGB32)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    QtSvg.QSvgRenderer(QtCore.QByteArray(svg().encode())).render(p)
    p.end()
    return img


class QtStartbild(QtWidgets.QSplashScreen):
    """Startbild beim Start aus Python. In der .exe zeigt es PyInstaller schon beim Entpacken."""

    def __init__(self):
        super().__init__(QtGui.QPixmap.fromImage(render()))
        self.words = 0

    def step(self, n: int) -> None:
        self.words = max(self.words, min(n, len(WORDS)))
        self.repaint()

    def drawContents(self, p: QtGui.QPainter) -> None:
        f = QtGui.QFont(TEXT_FONT)
        f.setPixelSize(TEXT_PX)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QtGui.QColor(TEXT_COLOR))
        # Der ganze Spruch ist zentriert, damit die Wörter beim Einblenden nicht wandern
        left = (WIDTH - QtGui.QFontMetrics(f).horizontalAdvance("".join(WORDS))) // 2
        p.drawText(QtCore.QRect(left, TEXT_Y - 25, WIDTH - left, 50),
                   QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, "".join(WORDS[: self.words]))
