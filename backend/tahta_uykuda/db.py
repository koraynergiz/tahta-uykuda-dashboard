"""SQLite storage.

Beginner note
-------------
SQLite keeps the whole database in ONE file, needs no server and works
offline – perfect for a smartboard. We turn on "WAL" mode so the file stays
safe if the power is cut suddenly.

Every table that holds numbers about energy has a ``source`` column:

* ``real``  – produced by a real smartboard (sleep durations are *measured*,
              energy is *estimated* from them using nominal watts)
* ``demo``  – produced by the simulation; never mix it with real results

Wattmeter readings live in ``measurements`` and are the only truly
*measured* energy numbers.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable, Optional

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','teacher','viewer')), created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS classrooms (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, building TEXT DEFAULT '', is_demo INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS boards (
    id TEXT PRIMARY KEY, classroom_id INTEGER REFERENCES classrooms(id) ON DELETE SET NULL,
    device_name TEXT NOT NULL, model TEXT DEFAULT '', token_hash TEXT DEFAULT '',
    active_w REAL, display_off_w REAL, suspend_w REAL, config_json TEXT DEFAULT '{}',
    agent_version TEXT DEFAULT '', capabilities_json TEXT DEFAULT '{}',
    last_seen REAL, status TEXT DEFAULT 'offline', status_json TEXT DEFAULT '{}',
    is_demo INTEGER DEFAULT 0, created_at REAL
);
CREATE TABLE IF NOT EXISTS periods (
    id INTEGER PRIMARY KEY, classroom_id INTEGER REFERENCES classrooms(id) ON DELETE CASCADE,
    weekday INTEGER NOT NULL, start TEXT NOT NULL, "end" TEXT NOT NULL, kind TEXT NOT NULL,
    subject TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS holidays (
    id INTEGER PRIMARY KEY, start_date TEXT NOT NULL, end_date TEXT NOT NULL, name TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS schedule_overrides (
    id INTEGER PRIMARY KEY, classroom_id INTEGER REFERENCES classrooms(id) ON DELETE CASCADE,
    date TEXT NOT NULL, start TEXT NOT NULL, "end" TEXT NOT NULL, kind TEXT NOT NULL, note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY, board_id TEXT NOT NULL, ts REAL NOT NULL, weekday INTEGER, minute REAL,
    phase TEXT, min_to_next REAL, min_into REAL, min_left REAL, idle_s REAL, events INTEGER DEFAULT 0,
    media INTEGER DEFAULT 0, presentation INTEGER DEFAULT 0, state TEXT DEFAULT 'awake',
    source TEXT NOT NULL DEFAULT 'real'
);
CREATE INDEX IF NOT EXISTS idx_samples_board_ts ON samples(board_id, ts);
CREATE INDEX IF NOT EXISTS idx_samples_source_ts ON samples(source, ts);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY, board_id TEXT NOT NULL, ts REAL NOT NULL, action TEXT NOT NULL, mode TEXT,
    confidence REAL, probability REAL, reasons_json TEXT, explanation_json TEXT, decided_by TEXT,
    executed INTEGER DEFAULT 1, model_version TEXT, source TEXT NOT NULL DEFAULT 'real'
);
CREATE INDEX IF NOT EXISTS idx_decisions_board_ts ON decisions(board_id, ts);
CREATE TABLE IF NOT EXISTS power_events (
    id INTEGER PRIMARY KEY, board_id TEXT NOT NULL, start_ts REAL NOT NULL, end_ts REAL,
    mode TEXT NOT NULL, woke_by TEXT, interrupted INTEGER DEFAULT 0, saved_wh REAL DEFAULT 0,
    decision_id INTEGER, source TEXT NOT NULL DEFAULT 'real'
);
CREATE INDEX IF NOT EXISTS idx_power_board ON power_events(board_id, start_ts);
CREATE TABLE IF NOT EXISTS overrides (
    id INTEGER PRIMARY KEY, board_id TEXT NOT NULL, ts REAL NOT NULL, kind TEXT NOT NULL,
    until_ts REAL, by_role TEXT DEFAULT 'teacher', source TEXT NOT NULL DEFAULT 'real'
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY, board_id TEXT NOT NULL, ts REAL NOT NULL, decision_id INTEGER,
    kind TEXT NOT NULL DEFAULT 'wrong_sleep', note TEXT DEFAULT '', source TEXT NOT NULL DEFAULT 'real'
);
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY, board_id TEXT, date TEXT NOT NULL, phase TEXT NOT NULL
      CHECK (phase IN ('baseline','after')), kwh REAL NOT NULL, hours_on REAL,
    lesson_hours REAL, method TEXT DEFAULT 'wattmeter', note TEXT DEFAULT '', created_at REAL
);
CREATE TABLE IF NOT EXISTS model_runs (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL,
    n_samples INTEGER, n_days INTEGER, report_json TEXT, model_json TEXT, is_active INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS commands (
    id INTEGER PRIMARY KEY, board_id TEXT NOT NULL, ts REAL NOT NULL, kind TEXT NOT NULL,
    payload_json TEXT DEFAULT '{}', delivered_ts REAL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, actor TEXT, action TEXT NOT NULL, detail TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sync_state (key TEXT PRIMARY KEY, value REAL);
"""


class Database:
    """Thread-safe wrapper around one SQLite file."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys=ON")
            if self.path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA)
            self._conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            self._conn.commit()

    # -------------------------------------------------------------- basics
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            self._conn.commit()
            return cur

    def executemany(self, sql: str, rows: Iterable[Iterable[Any]]) -> None:
        with self._lock:
            self._conn.executemany(sql, [tuple(r) for r in rows])
            self._conn.commit()

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, tuple(params)).fetchall()]

    def one(self, sql: str, params: Iterable[Any] = ()) -> Optional[dict]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Iterable[Any] = (), default: Any = None) -> Any:
        with self._lock:
            row = self._conn.execute(sql, tuple(params)).fetchone()
        return default if row is None or row[0] is None else row[0]

    def insert(self, table: str, values: dict) -> int:
        cols = ", ".join(f'"{c}"' for c in values)
        marks = ", ".join("?" for _ in values)
        return int(self.execute(f'INSERT INTO {table} ({cols}) VALUES ({marks})', values.values()).lastrowid)

    def update(self, table: str, key: str, key_value: Any, values: dict) -> None:
        if not values:
            return
        sets = ", ".join(f'"{c}"=?' for c in values)
        self.execute(f'UPDATE {table} SET {sets} WHERE "{key}"=?', [*values.values(), key_value])

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------ settings
    def get_setting(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value_json FROM settings WHERE key=?", (key,))
        return json.loads(row["value_json"]) if row else default

    def set_setting(self, key: str, value: Any) -> None:
        self.execute("INSERT INTO settings(key, value_json) VALUES(?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json", (key, json.dumps(value)))

    def audit(self, actor: str, action: str, detail: str = "") -> None:
        self.insert("audit_log", {"ts": time.time(), "actor": actor, "action": action, "detail": detail[:500]})

    # ------------------------------------------------------- data retention
    def purge_older_than(self, days: int) -> dict:
        """Delete raw technical data older than ``days`` (privacy: data minimisation)."""
        cutoff = time.time() - days * 86400
        out = {}
        for table, col in (("samples", "ts"), ("decisions", "ts"), ("commands", "ts"), ("audit_log", "ts")):
            out[table] = self.execute(f"DELETE FROM {table} WHERE {col} < ?", (cutoff,)).rowcount
        return out

    def counts(self) -> dict:
        tables = ["boards", "classrooms", "periods", "samples", "decisions", "power_events", "overrides",
                  "feedback", "measurements", "model_runs", "users"]
        return {t: self.scalar(f"SELECT COUNT(*) FROM {t}", default=0) for t in tables}
