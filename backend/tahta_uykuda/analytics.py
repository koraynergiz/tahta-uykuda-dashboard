"""Numbers for the dashboard, environment page and AI panel.

Every function takes ``source`` ('real' or 'demo') and ``now`` so the
same code serves real boards (wall-clock time) and the simulation
(virtual time). Each result carries a ``data_label``:

* ``estimated`` – derived from measured sleep durations × nominal watts
* ``measured``  – from wattmeter readings
* ``demo``      – produced by the simulation
"""
from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd

from .db import Database
from .energy import sleep_power
from .i18n import render_all
from .ml.features import FEATURE_LABELS, live_features
from .store import active_predictor, frame, load_timetable

ONLINE_SECONDS = 180


def data_label(source: str) -> str:
    return "demo" if source == "demo" else "estimated"


def _day_start(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _events_frame(db: Database, source: str, since: float, now_ts: float) -> pd.DataFrame:
    """Power (sleep) events overlapping [since, now], with ongoing events cut at ``now``."""
    df = frame(db, "SELECT p.*, b.active_w AS b_active, b.display_off_w AS b_doff, b.suspend_w AS b_susp "
                   "FROM power_events p LEFT JOIN boards b ON b.id=p.board_id "
                   "WHERE p.source=? AND (p.end_ts IS NULL OR p.end_ts>=?) AND p.start_ts<=?",
               (source, since, now_ts))
    if df.empty:
        return df
    df["end"] = df["end_ts"].fillna(now_ts).clip(upper=now_ts)
    df["start"] = df["start_ts"].clip(lower=since)
    df = df[df["end"] > df["start"]].copy()
    return df


def _saved_wh_rows(df: pd.DataFrame, energy: dict) -> pd.Series:
    active = df["b_active"].fillna(energy["active_w"])
    sleep = np.where(df["mode"] == "suspend", df["b_susp"].fillna(energy["suspend_w"]),
                     df["b_doff"].fillna(energy["display_off_w"]))
    return (active - sleep).clip(lower=0) * (df["end"] - df["start"]) / 3600.0


def saved_kwh_between(db: Database, source: str, since: float, until: float, energy: dict) -> tuple[float, float]:
    df = _events_frame(db, source, since, until)
    if df.empty:
        return 0.0, 0.0
    return float(_saved_wh_rows(df, energy).sum() / 1000.0), float((df["end"] - df["start"]).sum() / 3600.0)


def board_statuses(db: Database, cfg: dict, now: datetime, sim=None, source: str = "real") -> list[dict]:
    if source == "demo":
        return sim.snapshot()["boards"] if sim and sim.is_ready() else []
    rows = db.query("SELECT b.*, c.name AS classroom FROM boards b LEFT JOIN classrooms c ON c.id=b.classroom_id "
                    "WHERE b.is_demo=0 ORDER BY c.name, b.device_name")
    out = []
    for r in rows:
        status = json.loads(r["status_json"] or "{}")
        online = r["last_seen"] is not None and time.time() - r["last_seen"] < ONLINE_SECONDS
        tt = load_timetable(db, r["classroom_id"], cfg)
        sched = tt.state_at(now)
        state = status.get("status", "active") if online else "offline"
        out.append({
            "id": r["id"], "classroom": r["classroom"] or "—", "classroom_id": r["classroom_id"],
            "device_name": r["device_name"], "connection": "online" if online else "offline", "status": state,
            "power_state": status.get("power_state", "unknown"), "watts": status.get("watts"),
            "phase": sched.phase, "current_period": sched.period,
            "next_lesson": sched.next_lesson_start.isoformat() if sched.next_lesson_start else None,
            "next_lesson_subject": sched.next_lesson_subject,
            "last_interaction": status.get("last_interaction"), "sleep_since": status.get("sleep_since"),
            "sleep_minutes": status.get("sleep_minutes", 0), "override": status.get("override"),
            "media": status.get("media", False), "decision": status.get("decision", {}),
            "capabilities": json.loads(r["capabilities_json"] or "{}"), "last_seen": r["last_seen"],
            "agent_version": r["agent_version"], "mode": json.loads(r["config_json"] or "{}").get("mode"),
        })
    return out


def summary(db: Database, cfg: dict, source: str, now: datetime, sim=None) -> dict:
    energy = cfg["energy"]
    boards = board_statuses(db, cfg, now, sim, source)
    count = Counter(b["status"] for b in boards)
    now_ts = now.timestamp()
    today = _day_start(now).timestamp()
    month = _day_start(now).replace(day=1).timestamp()
    today_kwh, today_h = saved_kwh_between(db, source, today, now_ts, energy)
    month_kwh, month_h = saved_kwh_between(db, source, month, now_ts, energy)
    total_kwh, total_h = saved_kwh_between(db, source, 0, now_ts, energy)
    sleeps_today = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=? AND start_ts>=? AND start_ts<=?",
                             (source, today, now_ts), 0)
    wrong_today = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=? AND start_ts>=? AND start_ts<=? AND "
                            "interrupted=1", (source, today, now_ts), 0)
    nexts = [b["next_lesson"] for b in boards if b.get("next_lesson")]
    model = db.one("SELECT ts, report_json FROM model_runs WHERE source=? AND is_active=1 ORDER BY ts DESC LIMIT 1",
                   (source,))
    metrics = json.loads(model["report_json"]).get("metrics") if model else None
    return {
        "source": source, "data_label": data_label(source), "now": now.isoformat(),
        "boards": {"total": len(boards), "active": count.get("active", 0) + count.get("countdown", 0),
                   "sleep": count.get("sleep", 0), "override": count.get("override", 0),
                   "offline": count.get("offline", 0), "error": count.get("error", 0)},
        "today": {"kwh": today_kwh, "hours": today_h, "money": today_kwh * energy["price_per_kwh"],
                  "co2_kg": today_kwh * energy["co2_kg_per_kwh"], "sleeps": sleeps_today, "wrong_sleeps": wrong_today},
        "month": {"kwh": month_kwh, "hours": month_h, "money": month_kwh * energy["price_per_kwh"],
                  "co2_kg": month_kwh * energy["co2_kg_per_kwh"]},
        "total": {"kwh": total_kwh, "hours": total_h, "money": total_kwh * energy["price_per_kwh"],
                  "co2_kg": total_kwh * energy["co2_kg_per_kwh"]},
        "ai": {"model_active": model is not None,
               "safe_recall": metrics.get("safe_recall") if metrics else None,
               "accuracy": metrics.get("accuracy") if metrics else None,
               "roc_auc": metrics.get("roc_auc") if metrics else None,
               "trained_at": model["ts"] if model else None,
               "live_correct_rate": (1 - wrong_today / sleeps_today) if sleeps_today else None},
        "next_lesson": min(nexts) if nexts else None,
        "currency": energy["currency"],
    }


# ---------------------------------------------------------------- charts
def _split_by_bucket(df: pd.DataFrame, bucket_s: int, origin: float, energy: dict) -> pd.DataFrame:
    """Split sleep intervals into fixed time buckets (e.g. hours) and sum saved Wh per bucket."""
    rows = []
    for r in df.itertuples():
        s, e = r.start, r.end
        active = r.b_active if r.b_active == r.b_active and r.b_active else energy["active_w"]
        sw = sleep_power(energy, r.mode)
        while s < e:
            b = origin + ((s - origin) // bucket_s) * bucket_s
            seg_end = min(e, b + bucket_s)
            rows.append({"bucket": b, "sleep_s": seg_end - s, "saved_wh": (active - sw) * (seg_end - s) / 3600,
                         "sleep_wh": sw * (seg_end - s) / 3600})
            s = seg_end
    return pd.DataFrame(rows, columns=["bucket", "sleep_s", "saved_wh", "sleep_wh"])


def charts(db: Database, cfg: dict, source: str, now: datetime) -> dict:
    energy = cfg["energy"]
    tz = now.tzinfo
    now_ts = now.timestamp()
    day0 = _day_start(now)
    label = data_label(source)

    # Hourly consumption today: awake minutes (samples) × active W + sleep time × sleep W.
    ev_today = _events_frame(db, source, day0.timestamp(), now_ts)
    hours = _split_by_bucket(ev_today, 3600, day0.timestamp(), energy) if not ev_today.empty else pd.DataFrame(
        columns=["bucket", "sleep_s", "saved_wh", "sleep_wh"])
    awake = frame(db, "SELECT CAST((ts-?)/3600 AS INTEGER) AS h, COUNT(*) AS n FROM samples WHERE source=? AND "
                      "ts>=? AND ts<=? AND state='awake' GROUP BY h", (day0.timestamp(), source, day0.timestamp(), now_ts))
    awake_map = dict(zip(awake["h"], awake["n"])) if not awake.empty else {}
    hourly = []
    for h in range(6, 20):
        b = day0.timestamp() + h * 3600
        sel = hours[hours["bucket"] == b] if not hours.empty else hours
        awake_wh = awake_map.get(h, 0) * energy["active_w"] / 60.0
        sleep_wh = float(sel["sleep_wh"].sum()) if not sel.empty else 0.0
        saved = float(sel["saved_wh"].sum()) if not sel.empty else 0.0
        hourly.append({"hour": f"{h:02d}:00", "consumption_kwh": round((awake_wh + sleep_wh) / 1000, 3),
                       "without_system_kwh": round((awake_wh + sleep_wh + saved) / 1000, 3)})

    # Daily savings (last 30 days), weekly (12 weeks), monthly (12 months)
    since = (day0 - timedelta(days=370)).timestamp()
    ev = _events_frame(db, source, since, now_ts)
    if not ev.empty:
        ev["saved_wh"] = _saved_wh_rows(ev, energy)
        ev["date"] = pd.to_datetime(ev["start"], unit="s", utc=True).dt.tz_convert(tz)
        daily_s = ev.groupby(ev["date"].dt.date)["saved_wh"].sum() / 1000
        sleep_h_s = ev.groupby(ev["date"].dt.date).apply(lambda g: float((g["end"] - g["start"]).sum() / 3600))
        wrong_s = ev.groupby(ev["date"].dt.date)["interrupted"].sum()
        count_s = ev.groupby(ev["date"].dt.date)["id"].count()
    else:
        daily_s = sleep_h_s = wrong_s = count_s = pd.Series(dtype=float)
    daily = []
    for i in range(29, -1, -1):
        d = (day0 - timedelta(days=i)).date()
        daily.append({"date": d.isoformat(), "kwh": round(float(daily_s.get(d, 0.0)), 3),
                      "money": round(float(daily_s.get(d, 0.0)) * energy["price_per_kwh"], 2),
                      "sleep_hours": round(float(sleep_h_s.get(d, 0.0)), 2),
                      "sleeps": int(count_s.get(d, 0)), "wrong_sleeps": int(wrong_s.get(d, 0))})
    weekly, monthly = [], []
    week0 = day0 - timedelta(days=day0.weekday())
    for i in range(11, -1, -1):
        ws = week0 - timedelta(weeks=i)
        we = ws + timedelta(days=7)
        kwh = sum(float(v) for k, v in daily_s.items() if ws.date() <= k < we.date())
        weekly.append({"week": ws.date().isoformat(), "kwh": round(kwh, 3)})
    for i in range(11, -1, -1):
        y, m = day0.year, day0.month - i
        while m <= 0:
            y, m = y - 1, m + 12
        kwh = sum(float(v) for k, v in daily_s.items() if k.year == y and k.month == m)
        monthly.append({"month": f"{y}-{m:02d}", "kwh": round(kwh, 3)})

    cumulative, acc = [], 0.0
    for d in daily:
        acc += d["money"]
        cumulative.append({"date": d["date"], "money": round(acc, 2)})

    # Active vs sleeping boards today in 15-minute steps
    timeline = []
    samp = frame(db, "SELECT CAST((ts-?)/900 AS INTEGER) AS q, COUNT(DISTINCT board_id) AS n FROM samples WHERE "
                     "source=? AND ts>=? AND ts<=? AND state='awake' GROUP BY q",
                 (day0.timestamp(), source, day0.timestamp(), now_ts))
    awake_q = dict(zip(samp["q"], samp["n"])) if not samp.empty else {}
    for q in range(6 * 4, 20 * 4):
        mid = day0.timestamp() + q * 900 + 450
        if mid > now_ts:
            break
        sleeping = int(((ev_today["start"] <= mid) & (ev_today["end"] > mid)).sum()) if not ev_today.empty else 0
        timeline.append({"time": (day0 + timedelta(minutes=15 * q)).strftime("%H:%M"),
                         "active": int(awake_q.get(q, 0)), "sleeping": sleeping})

    # Before / after: measured if wattmeter data exists, otherwise estimated
    meas = frame(db, "SELECT phase, AVG(kwh) AS avg_kwh, COUNT(*) AS n FROM measurements GROUP BY phase")
    before_after = {"label": "measured", "rows": meas.to_dict("records")} if len(meas) == 2 else None
    if before_after is None:
        total_saved = float(daily_s.sum()) if len(daily_s) else 0.0
        awake_total = db.scalar("SELECT COUNT(*) FROM samples WHERE source=? AND state='awake'", (source,), 0)
        used_kwh = awake_total * energy["active_w"] / 60000.0
        before_after = {"label": label, "rows": [
            {"phase": "baseline", "kwh": round(used_kwh + total_saved, 2)},
            {"phase": "after", "kwh": round(used_kwh, 2)}]}

    # AI performance over time
    runs = db.query("SELECT ts, status, report_json FROM model_runs WHERE source=? ORDER BY ts", (source,))
    ai_runs = []
    for r in runs:
        m = (json.loads(r["report_json"]) or {}).get("metrics") or {}
        ai_runs.append({"ts": r["ts"], "status": r["status"], "safe_recall": m.get("safe_recall"),
                        "accuracy": m.get("accuracy"), "roc_auc": m.get("roc_auc")})
    live = [{"date": d["date"], "correct_rate": round(1 - d["wrong_sleeps"] / d["sleeps"], 3)}
            for d in daily if d["sleeps"]]

    return {"source": source, "data_label": label, "hourly": hourly, "daily": daily, "weekly": weekly,
            "monthly": monthly, "money_cumulative": cumulative, "active_vs_sleep": timeline,
            "before_after": before_after, "ai_runs": ai_runs, "ai_live": live}


# --------------------------------------------------------------- AI panel
def ai_overview(db: Database, cfg: dict, source: str, now: datetime) -> dict:
    runs = db.query("SELECT id, ts, status, n_samples, n_days, report_json, is_active FROM model_runs WHERE source=? "
                    "ORDER BY ts DESC LIMIT 20", (source,))
    latest = json.loads(runs[0]["report_json"]) if runs else None
    active = next((json.loads(r["report_json"]) for r in runs if r["is_active"]), None)
    n_samples = db.scalar("SELECT COUNT(*) FROM samples WHERE source=?", (source,), 0)
    days = db.scalar("SELECT COUNT(DISTINCT CAST(ts/86400 AS INTEGER)) FROM samples WHERE source=?", (source,), 0)
    sleeps = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=?", (source,), 0)
    interrupted = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=? AND interrupted=1", (source,), 0)
    fb = db.scalar("SELECT COUNT(*) FROM feedback WHERE source=?", (source,), 0)
    overrides = db.scalar("SELECT COUNT(*) FROM overrides WHERE source=?", (source,), 0)
    reasons = Counter()
    for r in db.query("SELECT reasons_json FROM decisions WHERE source=? ORDER BY ts DESC LIMIT 3000", (source,)):
        for code in json.loads(r["reasons_json"] or "[]"):
            reasons[code["code"]] += 1
    importance = (active or latest or {}).get("feature_importance") or []
    for item in importance:
        item["label_tr"], item["label_en"] = FEATURE_LABELS.get(item["feature"], (item["feature"],) * 2)
    return {
        "source": source, "data_label": data_label(source),
        "status": "active" if active else (latest["status"] if latest else "no_model"),
        "samples": n_samples, "days": days,
        "requirements": cfg["ml"], "active": _strip(active), "latest": _strip(latest),
        "history": [{"id": r["id"], "ts": r["ts"], "status": r["status"], "n_samples": r["n_samples"],
                     "n_days": r["n_days"], "is_active": bool(r["is_active"]),
                     "metrics": (json.loads(r["report_json"]) or {}).get("metrics")} for r in runs],
        "decisions": {"sleeps": sleeps, "successful": sleeps - interrupted, "interrupted": interrupted,
                      "teacher_reports": fb, "teacher_overrides": overrides},
        "reasons": [{"code": c, "count": n, **render_all([{"code": c}])[0]} for c, n in reasons.most_common(12)],
        "feature_importance": importance,
        "comparison": (active or latest or {}).get("comparison"),
    }


def _strip(report: Optional[dict]) -> Optional[dict]:
    if not report:
        return None
    return {k: v for k, v in report.items() if k not in ("model", "features")}


def heatmap(db: Database, source: str, tz) -> dict:
    df = frame(db, "SELECT weekday, CAST(minute/60 AS INTEGER) AS hour, AVG(CASE WHEN events>0 OR media>0 THEN 1.0 "
                   "ELSE 0.0 END) AS rate, COUNT(*) AS n FROM samples WHERE source=? GROUP BY weekday, hour",
               (source,))
    cells = [{"weekday": int(r.weekday), "hour": int(r.hour), "rate": round(float(r.rate), 3), "n": int(r.n)}
             for r in df.itertuples()]
    return {"source": source, "data_label": data_label(source), "cells": cells}


def predicted_profile(db: Database, cfg: dict, source: str, board_id: str, now: datetime) -> dict:
    """Model prediction for every 15 minutes of the next school day (assuming 10 idle minutes)."""
    predictor = active_predictor(db, source)
    board = db.one("SELECT * FROM boards WHERE id=?", (board_id,))
    if not predictor or not board:
        return {"available": False, "points": []}
    tt = load_timetable(db, board["classroom_id"], cfg)
    day = _day_start(now) + timedelta(days=1)
    while day.weekday() >= 5 or tt.is_holiday(day.date()):
        day += timedelta(days=1)
    points = []
    for q in range(7 * 4, 18 * 4):
        t = day + timedelta(minutes=15 * q)
        s = tt.state_at(t)
        slot = predictor.slot_rate(board_id, t.weekday(), t.hour * 60 + t.minute)
        f = live_features(t.weekday(), t.hour * 60 + t.minute, s.phase, s.minutes_to_next_lesson,
                          s.minutes_into_period, s.minutes_left_in_period, 600, 0, 0, False, False, slot)
        points.append({"time": t.strftime("%H:%M"), "probability": round(predictor.predict(f), 3), "phase": s.phase})
    return {"available": True, "date": day.date().isoformat(), "assumption": "idle_10_min", "points": points}


def recent_decisions(db: Database, source: str, limit: int = 50, board_id: Optional[str] = None) -> list[dict]:
    sql = ("SELECT d.*, c.name AS classroom FROM decisions d LEFT JOIN boards b ON b.id=d.board_id "
           "LEFT JOIN classrooms c ON c.id=b.classroom_id WHERE d.source=?")
    params: list = [source]
    if board_id:
        sql += " AND d.board_id=?"
        params.append(board_id)
    rows = db.query(sql + " ORDER BY d.ts DESC LIMIT ?", (*params, limit))
    for r in rows:
        r["reasons"] = render_all(json.loads(r.pop("reasons_json") or "[]"))
        r["explanation"] = json.loads(r.pop("explanation_json") or "[]")
    return rows
