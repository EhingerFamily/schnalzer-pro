"""PyInstaller-Startbild, bei dem der Spruch Wort für Wort mit dem Laden erscheint.

Der Startlader meldet jede Datei, die er entpackt, über die Tcl-Variable ``status_text``.
Aus den Dateigrößen ergibt sich der echte Fortschritt: Die ersten drei Wörter kommen
während des Entpackens, den Schluss meldet das Programm selbst (``pyi_splash``, siehe
``schnalzer/ui/app.py``), sobald das Hauptfenster fertig ist.
"""

import os

from PyInstaller.building.splash import Splash

from schnalzer.ui.startbild import TEXT_COLOR, TEXT_FONT, TEXT_PX, TEXT_Y, WIDTH, WORDS

# Anteil der entpackten Daten, ab dem Wort 1, 2 und 3 sichtbar sind
THRESHOLDS = (0.0, 0.45, 0.9)

_SCRIPT = r"""
font create spruchFont -family {%(font)s} -size -%(px)d -weight bold
set spruch_teile {%(words)s}
set spruch_x [expr {(%(width)d - [font measure spruchFont [join $spruch_teile ""]]) / 2}]
.root.canvas create text $spruch_x %(y)d -anchor w -fill {%(color)s} -font spruchFont -tag spruch
array set spruch_groesse {%(sizes)s}
set spruch_summe 0
foreach {spruch_name spruch_bytes} [array get spruch_groesse] { incr spruch_summe $spruch_bytes }
set spruch_fertig 0
set spruch_schritt 0
proc spruch_zeige {n} {
global spruch_teile spruch_schritt
if {$n <= $spruch_schritt} { return }
set spruch_schritt $n
.root.canvas itemconfigure spruch -text [join [lrange $spruch_teile 0 [expr {$n - 1}]] ""]
}
proc spruch_status {args} {
global status_text spruch_groesse spruch_summe spruch_fertig
if {[scan $status_text "schritt %%d" n] == 1} { spruch_zeige $n; return }
set name [string map {\\ /} $status_text]
if {[info exists spruch_groesse($name)]} {
incr spruch_fertig $spruch_groesse($name)
unset spruch_groesse($name)
}
set anteil [expr {$spruch_summe > 0 ? double($spruch_fertig) / $spruch_summe : 0.0}]
set n 0
foreach grenze {%(thresholds)s} { if {$anteil >= $grenze} { incr n } }
spruch_zeige $n
}
trace add variable status_text write spruch_status
"""


class WordSplash(Splash):
    def __init__(self, image_file, binaries, datas, **kwargs):
        # Dateien, die mehrfach gemeldet werden könnten, zählen nur einmal
        self._sizes = {
            dest.replace("\\", "/"): os.path.getsize(src)
            for dest, src, _ in [*binaries, *datas]
            if src and os.path.isfile(src)
        }
        super().__init__(image_file, binaries=binaries, datas=datas, **kwargs)

    def generate_script(self):
        words = _SCRIPT % {
            "font": TEXT_FONT, "px": TEXT_PX, "color": TEXT_COLOR, "width": WIDTH, "y": TEXT_Y,
            "words": " ".join("{%s}" % w for w in WORDS),
            "sizes": " ".join("{%s} %d" % kv for kv in sorted(self._sizes.items())),
            "thresholds": " ".join(map(str, THRESHOLDS)),
        }
        script = super().generate_script() + "\n" + words
        with open(self.script_name, "w", encoding="utf-8") as f:
            f.write(script)
        return script
