"""Higher-level helpers on top of the database (timetables, models, energy)."""
from __future__ import annotations

import json
import time
from typing import Optional

import pandas as pd

from .db import Database
from .energy import interval_saved_wh, sleep_power
from .ml.predictor import Predictor
from .schedule import Holiday, Override, Period, Timetable


def load_timetable(db: Database, classroom_id: Optional[int], cfg: dict) -> Timetable:
    """Timetable for one classroom. Classrooms without their own periods use the school default
    (periods whose classroom_id is NULL)."""
    rows = []
    if classroom_id is not None:
        rows = db.query("SELECT * FROM periods WHERE classroom_id=? ORDER BY weekday, start", (classroom_id,))
    if not rows:
        rows = db.query("SELECT * FROM periods WHERE classroom_id IS NULL ORDER BY weekday, start")
    periods = [Period(weekday=r["weekday"], start=r["start"], end=r["end"], kind=r["kind"],
                      subject=r["subject"] or "", id=r["id"]) for r in rows]
    holidays = [Holiday(r["start_date"], r["end_date"], r["name"] or "", r["id"])
                for r in db.query("SELECT * FROM holidays")]
    ov_rows = db.query("SELECT * FROM schedule_overrides WHERE classroom_id IS NULL OR classroom_id=?",
                       (classroom_id if classroom_id is not None else -1,))
    overrides = [Override(r["date"], r["start"], r["end"], r["kind"], r["note"] or "", r["id"]) for r in ov_rows]
    g = cfg["general"]
    return Timetable(periods, holidays, overrides, g.get("school_open", "07:30"), g.get("school_close", "17:30"))


def board_power(board: dict, cfg: dict) -> dict:
    e = cfg["energy"]
    return {
        "active_w": board.get("active_w") or e["active_w"],
        "display_off_w": board.get("display_off_w") or e["display_off_w"],
        "suspend_w": board.get("suspend_w") or e["suspend_w"],
    }


def close_power_event(db: Database, event_id: int, end_ts: float, woke_by: str, board: dict, cfg: dict) -> dict:
    ev = db.one("SELECT * FROM power_events WHERE id=?", (event_id,))
    if not ev or ev["end_ts"]:
        return ev or {}
    power = board_power(board, cfg)
    sleep_w = sleep_power({**cfg["energy"], **power}, ev["mode"])
    duration = max(0.0, end_ts - ev["start_ts"])
    saved = interval_saved_wh(duration, power["active_w"], sleep_w)
    interrupted = int(woke_by == "user" and duration < cfg["policy"]["interrupted_sleep_min"] * 60)
    db.update("power_events", "id", event_id,
              {"end_ts": end_ts, "woke_by": woke_by, "saved_wh": saved, "interrupted": interrupted})
    return {**ev, "end_ts": end_ts, "saved_wh": saved, "interrupted": interrupted}


def samples_frame(db: Database, source: str, since: Optional[float] = None,
                  board_id: Optional[str] = None) -> pd.DataFrame:
    sql = ("SELECT board_id, ts, weekday, minute, phase, min_to_next, min_into, min_left, idle_s, events, "
           "media, presentation, state FROM samples WHERE source=?")
    params: list = [source]
    if since:
        sql += " AND ts>=?"
        params.append(since)
    if board_id:
        sql += " AND board_id=?"
        params.append(board_id)
    with db._lock:
        return pd.read_sql_query(sql + " ORDER BY board_id, ts", db._conn, params=params)


def frame(db: Database, sql: str, params: tuple = ()) -> pd.DataFrame:
    with db._lock:
        return pd.read_sql_query(sql, db._conn, params=params)


def save_model_run(db: Database, report: dict) -> int:
    model = report.pop("model", None)
    is_active = 1 if report["status"] == "ready" else 0
    if is_active:
        db.execute("UPDATE model_runs SET is_active=0 WHERE source=?", (report["source"],))
    return db.insert("model_runs", {
        "ts": time.time(), "source": report["source"], "status": report["status"],
        "n_samples": report["n_samples"], "n_days": report["n_days"], "report_json": json.dumps(report),
        "model_json": json.dumps(model) if model else None, "is_active": is_active,
    })


def active_predictor(db: Database, source: str) -> Optional[Predictor]:
    row = db.one("SELECT id, model_json FROM model_runs WHERE source=? AND is_active=1 ORDER BY ts DESC LIMIT 1",
                 (source,))
    if not row or not row["model_json"]:
        return None
    return Predictor(json.loads(row["model_json"]), version=f"{source}-{row['id']}", source=source)
