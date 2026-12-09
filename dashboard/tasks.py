"""Tareas en SQLite: list(), board(today, limit), add(text, date), remove(id). Seguro con varios hilos y ante cortes de luz."""
from __future__ import annotations

import sqlite3
import threading
from datetime import date as Date
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

MAX_LEN = 120


@dataclass(frozen=True)
class Task:
    id: int
    text: str
    date: str | None = None  # "AAAA-MM-DD": el Kindle no la enseña hasta ese día


@dataclass(frozen=True)
class Board:
    """Qué tarea va dónde (ver GLOSSARY.md). Cada lista ya viene ordenada."""
    shown: list[Task]     # en el Kindle
    overflow: list[Task]  # tocan, pero no caben
    later: list[Task]     # con fecha futura


class Tasks:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._ready, self._lock = False, threading.Lock()

    @contextmanager
    def _db(self):
        if not self._ready:
            with self._lock:
                if not self._ready:
                    self._create()
                    self._ready = True
        con = sqlite3.connect(self.path)
        try:
            with con:  # commit o rollback
                yield con
        finally:
            con.close()

    def _create(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path)
        try:
            with con:
                con.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL)")
                if "date" not in [c[1] for c in con.execute("PRAGMA table_info(tasks)")]:  # bases de antes de las fechas
                    con.execute("ALTER TABLE tasks ADD COLUMN date TEXT")
        finally:
            con.close()

    def list(self) -> list[Task]:
        with self._db() as con:
            return [Task(*row) for row in con.execute("SELECT id, text, date FROM tasks ORDER BY id")]

    def board(self, today: Date, limit: int) -> Board:
        """Las que tocan: primero las sin fecha, luego por fecha; en empate, por orden de creación."""
        tasks = self.list()  # ya por id = orden de creación; sorted() es estable
        due = sorted((t for t in tasks if not t.date or t.date <= today.isoformat()), key=lambda t: t.date or "")
        later = sorted((t for t in tasks if t.date and t.date > today.isoformat()), key=lambda t: t.date)
        return Board(due[:limit], due[limit:], later)

    def add(self, text, date=None) -> Task:
        text, date = clean(text), clean_date(date)
        with self._db() as con:
            return Task(con.execute("INSERT INTO tasks (text, date) VALUES (?, ?)", (text, date)).lastrowid, text, date)

    def remove(self, task_id: int) -> bool:
        with self._db() as con:
            return con.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount > 0


def clean(text) -> str:
    """Una sola línea, sin espacios sobrantes, 1..MAX_LEN caracteres. Si no, ValueError."""
    if not isinstance(text, str):
        raise ValueError("la tarea tiene que ser texto")
    text = " ".join(text.split())
    if not text:
        raise ValueError("la tarea está vacía")
    if len(text) > MAX_LEN:
        raise ValueError(f"máximo {MAX_LEN} caracteres")
    return text


def clean_date(value) -> str | None:
    """None o "" = sin fecha; si no, una fecha "AAAA-MM-DD" válida. Si no, ValueError."""
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("fecha no válida (AAAA-MM-DD)")
    try:
        return Date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError("fecha no válida (AAAA-MM-DD)") from None
