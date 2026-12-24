"""Startbild: der Schnalzer aus dem Logo, darunter der Spruch, der mit dem Laden wächst.

Der Schnalzer ist die Figur aus dem Logo der Termin-App. ``packaging/make_splash.py`` nutzt
dasselbe Bild für die .exe.
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

WIDTH, HEIGHT = 720, 440
TEXT_Y = 404  # senkrechte Mitte des Spruchs
TEXT_PX = 28
TEXT_FONT = "Georgia"
TEXT_COLOR = "#1f3d2b"

# Der Spruch in vier Teilen, einer je Ladeschritt
WORDS = ("oane,", " zwo,", " drei", " - dahin gehts!")

# Der Schnalzer aus dem Logo der Termin-App (Andis eigene Grafik), dort public/brand/schnalzer.svg
LOGO = Path(__file__).with_name("schnalzer.svg")
_LOGO_X, _LOGO_Y = 412, 18  # linke obere Ecke im Bild, Größe wie im Logo (270 x 351)


def _logo() -> str:
    """Die Figur mit hell gefüllten Innenflächen, sonst schienen die Berge durch Gesicht und Waden."""
    d = re.search(r' d="([^"]+)"', LOGO.read_text(encoding="utf-8"))[1]
    light = "".join(f'<path d="M{part}"/>' for part in d.split("M")[1:])
    return (f'<g transform="translate({_LOGO_X - 20} {_LOGO_Y - 8})"><g fill="#fbfaf5">{light}</g>'
            f'<path fill="#15181a" fill-rule="evenodd" d="{d}"/></g>')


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
<!-- Schatten und Schnalzer -->
<ellipse cx="514" cy="362" rx="98" ry="9" fill="#c3d3de"/>
{_logo()}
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
