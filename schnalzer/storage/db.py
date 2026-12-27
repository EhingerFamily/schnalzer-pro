"""Lokale Datenhaltung in SQLite: Passen, Schnalzer je Position, Trainings und Ergebnisse.

Die Datenbank liegt unter Windows in ``%APPDATA%\\SchnalzerPro\\schnalzer.db``,
sonst in ``~/.schnalzer-pro/schnalzer.db``. Audiodateien werden nicht kopiert,
nur ihr Pfad wird gespeichert. Die Auswertung wird zusätzlich als JSON abgelegt,
damit sie auch ohne die Audiodatei lesbar bleibt.
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS pass (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS member (
    pass_id INTEGER NOT NULL REFERENCES pass(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position BETWEEN 1 AND 9),
    name TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (pass_id, position)
);
CREATE TABLE IF NOT EXISTS training (
    id INTEGER PRIMARY KEY,
    pass_id INTEGER NOT NULL REFERENCES pass(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS take_result (
    training_id INTEGER NOT NULL REFERENCES training(id) ON DELETE CASCADE,
    take_no INTEGER NOT NULL,
    cracks INTEGER NOT NULL,
    gap_sd_ms REAL,
    within_hint_pct REAL,
    timing_faults INTEGER NOT NULL,
    tone_faults INTEGER NOT NULL,
    rating TEXT NOT NULL,
    result_json TEXT NOT NULL,
    PRIMARY KEY (training_id, take_no)
);
"""

DEFAULT_PASS = "Anthering IV"


def default_db_path() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / "SchnalzerPro" / "schnalzer.db"
    return Path.home() / ".schnalzer-pro" / "schnalzer.db"


@dataclass
class TrainingRow:
    id: int
    created_at: str
    audio_path: str
    takes: int
    best_gap_sd_ms: float | None
    timing_faults: int
    tone_faults: int
    rating: str
    title: str = ""  # vom Nutzer vergebener Name, leer = Dateiname

    @property
    def display_name(self) -> str:
        return self.title or Path(self.audio_path).name


def _json_default(o):
    if isinstance(o, Enum):
        return o.value
    if hasattr(o, "item"):  # numpy-Zahlen
        return o.item()
    raise TypeError(type(o))


class Database:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_db_path()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(self.path))
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SCHEMA)
        self._migrate()
        self.ensure_pass(DEFAULT_PASS)

    def _migrate(self) -> None:
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(training)")}
        if "take_ranges" not in cols:  # ab Version 0.3: von Hand angepasste Durchgänge
            self.con.execute("ALTER TABLE training ADD COLUMN take_ranges TEXT")
            self.con.commit()
        if "title" not in cols:  # ab Version 1.1: Aufnahmen umbenennen
            self.con.execute("ALTER TABLE training ADD COLUMN title TEXT NOT NULL DEFAULT ''")
            self.con.commit()
        if "persons" not in cols:  # ab Version 1.1: bestätigte Besetzung, leer = automatisch erkennen
            self.con.execute("ALTER TABLE training ADD COLUMN persons INTEGER")
            self.con.commit()

    def close(self) -> None:
        self.con.close()

    # Passen und Schnalzer -------------------------------------------------
    def ensure_pass(self, name: str) -> int:
        cur = self.con.execute("SELECT id FROM pass WHERE name = ?", (name,))
        row = cur.fetchone()
        if row:
            return row[0]
        cur = self.con.execute("INSERT INTO pass (name) VALUES (?)", (name,))
        pid = cur.lastrowid
        self.con.executemany(
            "INSERT INTO member (pass_id, position, name) VALUES (?, ?, '')", [(pid, p) for p in range(1, 10)]
        )
        self.con.commit()
        return pid

    def passes(self) -> list[tuple[int, str]]:
        return list(self.con.execute("SELECT id, name FROM pass ORDER BY name"))

    def member_names(self, pass_id: int) -> list[str]:
        rows = dict(self.con.execute("SELECT position, name FROM member WHERE pass_id = ?", (pass_id,)))
        return [rows.get(p, "") for p in range(1, 10)]

    def set_member_names(self, pass_id: int, names: list[str]) -> None:
        self.con.executemany(
            "INSERT INTO member (pass_id, position, name) VALUES (?, ?, ?) "
            "ON CONFLICT(pass_id, position) DO UPDATE SET name = excluded.name",
            [(pass_id, p, (names[p - 1] if p - 1 < len(names) else "").strip()) for p in range(1, 10)],
        )
        self.con.commit()

    # Trainings ------------------------------------------------------------
    def save_training(self, pass_id: int, audio_path: str, result, note: str = "", when: datetime | None = None) -> int:
        created = (when or datetime.now()).isoformat(timespec="seconds")
        cur = self.con.execute(
            "INSERT INTO training (pass_id, created_at, audio_path, note) VALUES (?, ?, ?, ?)",
            (pass_id, created, str(audio_path), note),
        )
        tid = cur.lastrowid
        self._write_takes(tid, result)
        self.con.commit()
        return tid

    def update_training(self, training_id: int, result, take_ranges: list[tuple[float, float]] | None) -> None:
        """Ersetzt die Auswertung, z. B. nach dem Anpassen der Durchgänge von Hand."""
        self.con.execute("DELETE FROM take_result WHERE training_id = ?", (training_id,))
        self.con.execute(
            "UPDATE training SET take_ranges = ? WHERE id = ?",
            (json.dumps(take_ranges) if take_ranges is not None else None, training_id),
        )
        self._write_takes(training_id, result)
        self.con.commit()

    def take_ranges(self, training_id: int) -> list[tuple[float, float]] | None:
        row = self.con.execute("SELECT take_ranges FROM training WHERE id = ?", (training_id,)).fetchone()
        if not row or not row[0]:
            return None
        return [tuple(r) for r in json.loads(row[0])]

    def persons(self, training_id: int) -> int | None:
        """Vom Nutzer bestätigte Besetzung (8 oder 9), ``None`` = noch nicht festgelegt."""
        row = self.con.execute("SELECT persons FROM training WHERE id = ?", (training_id,)).fetchone()
        return row[0] if row else None

    def set_persons(self, training_id: int, persons: int) -> None:
        self.con.execute("UPDATE training SET persons = ? WHERE id = ?", (persons, training_id))
        self.con.commit()

    def _write_takes(self, tid: int, result) -> None:
        from ..evaluation.rules import Fault

        for n, t in enumerate(result.takes, 1):
            timing = sum(s.fault in (Fault.EARLY, Fault.LATE) for s in t.slots)
            tone = sum(s.fault in (Fault.MISSING, Fault.WEAK) for s in t.slots)
            self.con.execute(
                "INSERT INTO take_result VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (tid, n, sum(s.time is not None for s in t.slots), t.gap_sd_ms, t.within_hint_pct,
                 timing, tone, t.rating, json.dumps(asdict(t), default=_json_default, ensure_ascii=False)),
            )

    def trainings(self, pass_id: int) -> list[TrainingRow]:
        rows = self.con.execute(
            """SELECT t.id, t.created_at, t.audio_path, COUNT(r.take_no), MIN(r.gap_sd_ms),
                      COALESCE(SUM(r.timing_faults), 0), COALESCE(SUM(r.tone_faults), 0),
                      COALESCE((SELECT rating FROM take_result WHERE training_id = t.id
                                ORDER BY gap_sd_ms LIMIT 1), ''),
                      t.title
               FROM training t LEFT JOIN take_result r ON r.training_id = t.id
               WHERE t.pass_id = ? GROUP BY t.id ORDER BY t.created_at DESC, t.id DESC""",
            (pass_id,),
        )
        return [TrainingRow(*r) for r in rows]

    def rename_training(self, training_id: int, title: str) -> None:
        """Vergibt einen Namen für die Liste, die Audiodatei bleibt unverändert. Leer = wieder der Dateiname."""
        self.con.execute("UPDATE training SET title = ? WHERE id = ?", (title.strip(), training_id))
        self.con.commit()

    def audio_references(self, audio_path: str) -> set[int]:
        """Alle Trainings (in allen Passen), die diese Audiodatei verwenden."""
        return {r[0] for r in self.con.execute("SELECT id FROM training WHERE audio_path = ?", (str(audio_path),))}

    def delete_training(self, training_id: int) -> None:
        self.con.execute("DELETE FROM training WHERE id = ?", (training_id,))
        self.con.commit()
