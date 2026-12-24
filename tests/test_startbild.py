"""Startbild: Zeichnung und Spruch, der mit dem Laden wächst."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from schnalzer.ui.startbild import HEIGHT, TEXT_Y, WIDTH, WORDS, QtStartbild, render  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _dark_pixels(img) -> int:
    """Dunkle Bildpunkte im Textstreifen unter dem Schnalzer."""
    return sum(img.pixelColor(x, y).lightness() < 100
               for y in range(TEXT_Y - 15, TEXT_Y + 15) for x in range(0, WIDTH, 2))


def test_spruch():
    assert "".join(WORDS) == "oane, zwo, drei - dahin gehts!"


def test_bild_ohne_spruch(app):
    img = render()
    assert (img.width(), img.height()) == (WIDTH, HEIGHT)
    assert _dark_pixels(img) == 0


def test_spruch_waechst_und_geht_nicht_zurueck(app):
    s = QtStartbild()
    s.show()
    counts = []
    for n in range(1, 5):
        s.step(n)
        counts.append(_dark_pixels(s.grab().toImage().scaled(WIDTH, HEIGHT)))
    assert 0 < counts[0] < counts[1] < counts[2] < counts[3]
    s.step(2)
    assert s.words == 4
    s.close()
