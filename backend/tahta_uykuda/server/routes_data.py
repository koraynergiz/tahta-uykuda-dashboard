"""API: AI analytics, reports, measurements, calculator, environment, simulation, board agents."""
from __future__ import annotations

import json
import time
from datetime import date
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel

from .. import analytics
from ..auth import hash_token
from ..energy import FACTOR_SOURCES, CalculatorInput, calculate
from ..ml.train import train_model
from ..reports import build_report, parse_measurements_csv, report_csv, report_pdf
from ..store import close_power_event, frame, samples_frame, save_model_run
from .context import ServerContext, current_user, dump, get_ctx, require, source_param

router = APIRouter(prefix="/api")


# ============================================================ dashboard
@router.get("/dashboard/summary")
def dashboard_summary(source: str = Depends(source_param), _: dict = Depends(current_user),
                      ctx: ServerContext = Depends(get_ctx)):
    return analytics.summary(ctx.db, ctx.cfg, source, ctx.now_for(source), ctx.sim)


@router.get("/dashboard/charts")
def dashboard_charts(source: str = Depends(source_param), _: dict = Depends(current_user),
                     ctx: ServerContext = Depends(get_ctx)):
    return analytics.charts(ctx.db, ctx.cfg, source, ctx.now_for(source))


# =================================================================== AI
@router.get("/ai/overview")
def ai_overview(source: str = Depends(source_param), _: dict = Depends(current_user),
                ctx: ServerContext = Depends(get_ctx)):
    return analytics.ai_overview(ctx.db, ctx.cfg, source, ctx.now_for(source))


@router.get("/ai/heatmap")
def ai_heatmap(source: str = Depends(source_param), _: dict = Depends(current_user),
               ctx: ServerContext = Depends(get_ctx)):
    return analytics.heatmap(ctx.db, source, ctx.tz)


@router.get("/ai/profile")
def ai_profile(board_id: str, source: str = Depends(source_param), _: dict = Depends(current_user),
               ctx: ServerContext = Depends(get_ctx)):
    return analytics.predicted_profile(ctx.db, ctx.cfg, source, board_id, ctx.now_for(source))


@router.get("/ai/decisions")
def ai_decisions(board_id: Optional[str] = None, limit: int = Query(50, ge=1, le=500),
                 source: str = Depends(source_param), _: dict = Depends(current_user),
                 ctx: ServerContext = Depends(get_ctx)):
    return analytics.recent_decisions(ctx.db, source, limit, board_id)


@router.post("/ai/train")
def ai_train(source: str = Depends(source_param), user: dict = Depends(require("admin")),
             ctx: ServerContext = Depends(get_ctx)):
    if source == "demo":
        result = ctx.sim.train()
    else:
        feedback = frame(ctx.db, "SELECT board_id, ts FROM feedback WHERE source='real'")
        overrides = frame(ctx.db, "SELECT board_id, ts, kind, until_ts FROM overrides WHERE source='real'")
        report = train_model(samples_frame(ctx.db, "real"), ctx.cfg["policy"], ctx.cfg["ml"], feedback, overrides,
                             ctx.cfg["general"]["timezone"], "real")
        save_model_run(ctx.db, report)
        result = {k: report.get(k) for k in ("status", "message", "n_samples", "n_days", "metrics")}
    ctx.db.audit(user["username"], "model_trained", f"{source}: {result['status']}")
    return result


# ============================================================== reports
def _report(ctx: ServerContext, source: str, period: str, ref: Optional[str]) -> dict:
    if period not in ("day", "week", "month"):
        raise HTTPException(400, "period must be day, week or month")
    try:
        d = date.fromisoformat(ref) if ref else ctx.now_for(source).date()
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD")
    return build_report(ctx.db, ctx.cfg, source, period, d, ctx.tz)


@router.get("/reports/summary")
def report_summary(period: str = "week", date_: Optional[str] = Query(None, alias="date"),
                   source: str = Depends(source_param), _: dict = Depends(current_user),
                   ctx: ServerContext = Depends(get_ctx)):
    return _report(ctx, source, period, date_)


@router.get("/reports/export.csv")
def report_export_csv(period: str = "week", date_: Optional[str] = Query(None, alias="date"),
                      source: str = Depends(source_param), _: dict = Depends(current_user),
                      ctx: ServerContext = Depends(get_ctx)):
    rep = _report(ctx, source, period, date_)
    name = f"tahta-uykuda-{source}-{period}-{rep['start']}.csv"
    return PlainTextResponse("﻿" + report_csv(rep), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/reports/export.pdf")
def report_export_pdf(period: str = "week", date_: Optional[str] = Query(None, alias="date"), lang: str = "tr",
                      source: str = Depends(source_param), _: dict = Depends(current_user),
                      ctx: ServerContext = Depends(get_ctx)):
    rep = _report(ctx, source, period, date_)
    name = f"tahta-uykuda-{source}-{period}-{rep['start']}.pdf"
    return Response(report_pdf(rep, "en" if lang == "en" else "tr"), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


class MeasurementIn(BaseModel):
    date: str
    phase: str
    kwh: float
    board_id: Optional[str] = None
    hours_on: Optional[float] = None
    lesson_hours: Optional[float] = None
    note: str = ""
    method: str = "wattmeter"


@router.get("/measurements")
def list_measurements(_: dict = Depends(current_user), ctx: ServerContext = Depends(get_ctx)):
    return ctx.db.query("SELECT * FROM measurements ORDER BY date DESC, id DESC")


@router.post("/measurements")
def add_measurement(body: MeasurementIn, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    if body.phase not in ("baseline", "after") or body.kwh < 0:
        raise HTTPException(400, "phase must be baseline/after and kwh >= 0")
    try:
        date.fromisoformat(body.date)
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD")
    mid = ctx.db.insert("measurements", {**dump(body), "created_at": time.time()})
    ctx.db.audit(user["username"], "measurement_added", f"{body.date} {body.phase} {body.kwh}")
    return {"id": mid}


@router.delete("/measurements/{mid}")
def delete_measurement(mid: int, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    ctx.db.execute("DELETE FROM measurements WHERE id=?", (mid,))
    return {"ok": True}


class CsvIn(BaseModel):
    csv: str


@router.post("/measurements/import")
def import_measurements(body: CsvIn, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    try:
        rows = parse_measurements_csv(body.csv)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    for r in rows:
        ctx.db.insert("measurements", {**r, "created_at": time.time()})
    ctx.db.audit(user["username"], "measurements_imported", str(len(rows)))
    return {"imported": len(rows)}


# ======================================================= calculator / env
class CalcIn(BaseModel):
    boards: float = 1
    active_w: float = 200
    sleep_w: float = 35
    saved_hours_per_day: float = 3
    school_days: float = 180
    price_per_kwh: float = 4.5
    co2_kg_per_kwh: float = 0.442
    national_boards: float = 620000


@router.post("/calculator")
def calculator(body: CalcIn, ctx: ServerContext = Depends(get_ctx)):
    e = ctx.cfg["energy"]
    values = dump(body)
    if any(v < 0 for v in values.values()):
        raise HTTPException(400, "Values must not be negative")
    inp = CalculatorInput(**values, months_per_school_year=e["months_per_school_year"],
                          household_kwh_per_year=e["household_kwh_per_year"],
                          tree_kg_co2_per_year=e["tree_kg_co2_per_year"], car_kg_co2_per_km=e["car_kg_co2_per_km"])
    return calculate(inp)


@router.get("/environment")
def environment(source: str = Depends(source_param), _: dict = Depends(current_user),
                ctx: ServerContext = Depends(get_ctx)):
    e = ctx.cfg["energy"]
    now = ctx.now_for(source)
    total_kwh, total_h = analytics.saved_kwh_between(ctx.db, source, 0, now.timestamp(), e)
    year_start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    if now.month >= 9:  # Turkish school year starts in September
        year_start = now.replace(month=9, day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    else:
        year_start = now.replace(year=now.year - 1, month=9, day=1, hour=0, minute=0, second=0,
                                 microsecond=0).timestamp()
    year_kwh, _ = analytics.saved_kwh_between(ctx.db, source, year_start, now.timestamp(), e)
    co2 = total_kwh * e["co2_kg_per_kwh"]
    # Observed average saved hours per board per school day -> nationwide projection
    days = ctx.db.scalar("SELECT COUNT(DISTINCT board_id || '-' || CAST(ts/86400 AS INTEGER)) FROM samples "
                         "WHERE source=?", (source,), 0)
    avg_h = total_h / days if days else 0.0
    inp = CalculatorInput(boards=1, active_w=e["active_w"], sleep_w=e["display_off_w"],
                          saved_hours_per_day=avg_h, school_days=e["school_days_per_year"],
                          price_per_kwh=e["price_per_kwh"], co2_kg_per_kwh=e["co2_kg_per_kwh"],
                          months_per_school_year=e["months_per_school_year"],
                          national_boards=e["national_board_count"], household_kwh_per_year=e["household_kwh_per_year"],
                          tree_kg_co2_per_year=e["tree_kg_co2_per_year"], car_kg_co2_per_km=e["car_kg_co2_per_km"])
    projection = calculate(inp)
    n_boards = ctx.db.scalar("SELECT COUNT(*) FROM boards WHERE is_demo=?", (1 if source == "demo" else 0,), 0)
    return {
        "source": source, "data_label": analytics.data_label(source),
        "total": {"kwh": total_kwh, "co2_kg": co2, "money": total_kwh * e["price_per_kwh"], "sleep_hours": total_h,
                  "households_year": total_kwh / e["household_kwh_per_year"],
                  "trees_year": co2 / e["tree_kg_co2_per_year"], "car_km": co2 / e["car_kg_co2_per_km"]},
        "school_year": {"kwh": year_kwh, "goal_kwh": e["annual_goal_kwh"],
                        "progress": year_kwh / e["annual_goal_kwh"] if e["annual_goal_kwh"] else None},
        "per_board": {"boards": n_boards, "avg_saved_hours_per_day": avg_h,
                      "kwh_per_board": total_kwh / n_boards if n_boards else 0},
        "national": {"label": "estimate", "boards": e["national_board_count"],
                     "based_on_avg_hours": avg_h, **projection["national_annual"]},
        "factors": {k: e[k] for k in ("co2_kg_per_kwh", "household_kwh_per_year", "tree_kg_co2_per_year",
                                      "car_kg_co2_per_km", "price_per_kwh")},
        "factor_sources": FACTOR_SOURCES,
    }


# ============================================================ simulation
def _sim(ctx: ServerContext):
    if ctx.sim is None or not ctx.cfg["server"].get("demo", True):
        raise HTTPException(400, "Demo mode is disabled")
    return ctx.sim


@router.get("/sim/state")
def sim_state(_: dict = Depends(current_user), ctx: ServerContext = Depends(get_ctx)):
    sim = _sim(ctx)
    if not sim.is_ready():
        sim.attach_existing()
    from ..i18n import render_all
    snap = sim.snapshot()
    for b in snap["boards"]:
        if b.get("decision", {}).get("reasons"):
            b["decision"] = {**b["decision"], "reasons": render_all(b["decision"]["reasons"])}
    return snap


class SimControl(BaseModel):
    action: str
    speed: Optional[float] = None
    minutes: Optional[int] = None


@router.post("/sim/control")
def sim_control(body: SimControl, user: dict = Depends(require("teacher")), ctx: ServerContext = Depends(get_ctx)):
    sim = _sim(ctx)
    if body.action == "start":
        sim.start()
    elif body.action == "pause":
        sim.pause()
    elif body.action == "speed":
        sim.speed = max(1.0, min(float(body.speed or 60), 1800.0))
    elif body.action == "forward":
        sim.fast_forward(body.minutes or 10)
    elif body.action == "reset":
        if user["role"] != "admin":
            raise HTTPException(403, "Only admins can reset the demo")
        result = sim.reset()
        return {"reset": result, "state": sim.snapshot()}
    else:
        raise HTTPException(400, "Unknown action")
    return sim.snapshot()


class SimEvent(BaseModel):
    kind: str
    board_id: Optional[str] = None
    minutes: Optional[int] = None


@router.post("/sim/event")
def sim_event(body: SimEvent, _: dict = Depends(require("teacher")), ctx: ServerContext = Depends(get_ctx)):
    try:
        return _sim(ctx).event(body.kind, body.board_id, body.minutes)
    except (KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc))


# ================================================================ agents
def board_auth(x_board_id: str = Header(...), authorization: str = Header(...),
               ctx: ServerContext = Depends(get_ctx)) -> dict:
    token = authorization.split(" ", 1)[1] if authorization.lower().startswith("bearer ") else ""
    row = ctx.db.one("SELECT * FROM boards WHERE id=? AND is_demo=0", (x_board_id,))
    if not row or not token or row["token_hash"] != hash_token(token):
        raise HTTPException(401, "Unknown board or wrong token")
    return row


class Heartbeat(BaseModel):
    version: str = ""
    status: dict = {}
    capabilities: dict = {}
    samples: List[list] = []
    decisions: List[dict] = []
    power_events: List[dict] = []
    overrides: List[dict] = []
    feedback: List[dict] = []
    model_version: Optional[str] = None


SAMPLE_COLS = ["ts", "weekday", "minute", "phase", "min_to_next", "min_into", "min_left", "idle_s", "events",
               "media", "presentation", "state"]


@router.post("/agent/heartbeat")
def agent_heartbeat(body: Heartbeat, board: dict = Depends(board_auth), ctx: ServerContext = Depends(get_ctx)):
    """Boards call this every few seconds. They send anonymous technical data only (counts and timestamps)."""
    db, bid = ctx.db, board["id"]
    status = body.status or {}
    db.update("boards", "id", bid, {"last_seen": time.time(), "agent_version": body.version[:20],
                                    "status": str(status.get("status", "active"))[:20],
                                    "status_json": json.dumps(status)[:8000],
                                    "capabilities_json": json.dumps(body.capabilities)[:8000]})
    if body.samples:
        rows = [[bid, *(s[:len(SAMPLE_COLS)] + [None] * (len(SAMPLE_COLS) - len(s))), "real"] for s in body.samples[:5000]]
        db.executemany("INSERT INTO samples (board_id, ts, weekday, minute, phase, min_to_next, min_into, min_left, "
                       "idle_s, events, media, presentation, state, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    for d in body.decisions[:500]:
        db.insert("decisions", {"board_id": bid, "ts": d.get("ts"), "action": d.get("action", "?"),
                                "mode": d.get("mode"), "confidence": d.get("confidence"),
                                "probability": d.get("probability"), "reasons_json": json.dumps(d.get("reasons", [])),
                                "explanation_json": json.dumps(d.get("explanation", [])),
                                "decided_by": d.get("source"), "executed": int(d.get("executed", 1)),
                                "model_version": d.get("model_version"), "source": "real"})
    for p in body.power_events[:500]:
        existing = db.one("SELECT id FROM power_events WHERE board_id=? AND start_ts=?", (bid, p.get("start_ts")))
        if existing is None:
            pid = db.insert("power_events", {"board_id": bid, "start_ts": p["start_ts"], "mode": p.get("mode", "display_off"),
                                             "source": "real"})
        else:
            pid = existing["id"]
        if p.get("end_ts"):
            close_power_event(db, pid, p["end_ts"], p.get("woke_by", "unknown"), board, ctx.cfg)
    for o in body.overrides[:200]:
        db.insert("overrides", {"board_id": bid, "ts": o["ts"], "kind": o.get("kind", "keep_awake"),
                                "until_ts": o.get("until_ts"), "by_role": "teacher", "source": "real"})
    for f in body.feedback[:200]:
        db.insert("feedback", {"board_id": bid, "ts": f["ts"], "kind": f.get("kind", "wrong_sleep"),
                               "note": str(f.get("note", ""))[:300], "source": "real"})
    commands = db.query("SELECT id, kind, payload_json FROM commands WHERE board_id=? AND delivered_ts IS NULL "
                        "ORDER BY ts", (bid,))
    if commands:
        db.execute(f"UPDATE commands SET delivered_ts=? WHERE id IN ({','.join('?' * len(commands))})",
                   (time.time(), *[c["id"] for c in commands]))
    model = db.one("SELECT id FROM model_runs WHERE source='real' AND is_active=1 ORDER BY ts DESC LIMIT 1")
    return {"commands": [{"kind": c["kind"], **json.loads(c["payload_json"] or "{}")} for c in commands],
            "model_version": f"real-{model['id']}" if model else None,
            "config": json.loads(board["config_json"] or "{}"),
            "schedule_version": db.scalar("SELECT COALESCE(SUM(id),0) + COUNT(*) FROM periods", default=0)}


@router.get("/agent/model")
def agent_model(board: dict = Depends(board_auth), ctx: ServerContext = Depends(get_ctx)):
    row = ctx.db.one("SELECT id, model_json FROM model_runs WHERE source='real' AND is_active=1 ORDER BY ts DESC LIMIT 1")
    if not row:
        raise HTTPException(404, "No active model")
    return {"version": f"real-{row['id']}", "model": json.loads(row["model_json"])}


@router.get("/agent/schedule")
def agent_schedule(board: dict = Depends(board_auth), ctx: ServerContext = Depends(get_ctx)):
    cid = board["classroom_id"]
    periods = ctx.db.query("SELECT weekday, start, \"end\", kind, subject FROM periods WHERE classroom_id=?", (cid,)) \
        if cid is not None else []
    if not periods:
        periods = ctx.db.query("SELECT weekday, start, \"end\", kind, subject FROM periods WHERE classroom_id IS NULL")
    return {"periods": periods,
            "holidays": ctx.db.query("SELECT start_date, end_date, name FROM holidays"),
            "overrides": ctx.db.query("SELECT date, start, \"end\", kind, note FROM schedule_overrides WHERE "
                                      "classroom_id IS NULL OR classroom_id=?", (cid if cid is not None else -1,)),
            "school_open": ctx.cfg["general"]["school_open"], "school_close": ctx.cfg["general"]["school_close"],
            "policy": ctx.cfg["policy"], "energy": ctx.cfg["energy"]}
