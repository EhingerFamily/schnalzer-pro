"""Farben und Bezeichnungen für die Darstellung der Fehlerarten."""

from __future__ import annotations

from ..evaluation.rules import Fault, SlotResult

COLORS = {
    "ok": "#2da44e",  # grün
    "hint": "#d4a72c",  # gelb: Abweichung über 15 ms, noch kein Fehler
    Fault.EARLY: "#0969da",  # blau: zu früh
    Fault.LATE: "#cf222e",  # rot: zu spät
    Fault.WEAK: "#8250df",  # violett: zu leise
    Fault.MISSING: "#6e7781",  # grau: fehlt
    Fault.VACANT: "#afb8c1",  # hellgrau: Platz frei
    "uncertain": "#bf8700",
}

LABELS = {
    "ok": "in Ordnung",
    "hint": "knapp (Hinweis)",
    Fault.EARLY: "zu früh",
    Fault.LATE: "zu spät",
    Fault.WEAK: "zu leise",
    Fault.MISSING: "fehlt",
    Fault.VACANT: "nicht besetzt",
}

SYMBOLS = {Fault.OK: "·", Fault.EARLY: "F", Fault.LATE: "S", Fault.MISSING: "X", Fault.WEAK: "L",
           Fault.VACANT: "–"}


def slot_key(s: SlotResult):
    """Farbschlüssel eines Platzes."""
    if s.fault != Fault.OK:
        return s.fault
    return "hint" if s.hint else "ok"


def slot_color(s: SlotResult) -> str:
    return COLORS[slot_key(s)]


def schnalzer_label(position: int, names: list[str]) -> str:
    name = names[position - 1] if position - 1 < len(names) else ""
    return f"Nr. {position} · {name}" if name else f"Nr. {position}"


def fmt(v, nd: int = 0, unit: str = "", sign: bool = False) -> str:
    """Zahl mit Einheit, ``–`` wenn kein Wert vorhanden ist."""
    if v is None or v != v:
        return "–"
    return f"{v:{'+' if sign else ''}.{nd}f}{unit}"
