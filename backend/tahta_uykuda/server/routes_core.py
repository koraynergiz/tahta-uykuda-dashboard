"""API: login, users, boards, classrooms, timetable, settings, system."""
from __future__ import annotations

import json
import re
import secrets
import time
from datetime import date, timedelta
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import SLOGAN_EN, SLOGAN_TR, __version__
from ..analytics import board_statuses
from ..auth import ROLES, create_user, hash_password, hash_token, make_token, verify_password
from ..config import _deep_merge
from ..energy import FACTOR_SOURCES
from ..i18n import render_all
from ..overrides import COMMANDS
from ..schedule import KINDS, Period, parse_schedule_csv, standard_turkish_day
from ..store import load_timetable
from ..timeutil import hhmm
from .context import ServerContext, current_user, dump, get_ctx, require, source_param

router = APIRouter(prefix="/api")


# ================================================================== meta
@router.get("/health")
def health():
    return {"ok": True, "version": __version__}


@router.get("/meta")
def meta(ctx: ServerContext = Depends(get_ctx)):
    return {"version": __version__, "slogan": {"tr": SLOGAN_TR, "en": SLOGAN_EN},
            "demo_enabled": bool(ctx.cfg["server"].get("demo", True)), "has_real_boards": ctx.has_real_boards(),
            "default_source": ctx.default_source(), "language": ctx.cfg["general"]["language"],
            "timezone": ctx.cfg["general"]["timezone"]}


# ================================================================== auth
class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, ctx: ServerContext = Depends(get_ctx)):
    key = body.username.strip().lower()
    if not ctx.limiter.allowed(key):
        raise HTTPException(429, "Too many failed attempts – wait 5 minutes")
    user = ctx.db.one("SELECT * FROM users WHERE lower(username)=?", (key,))
    if not user or not verify_password(body.password, user["password_hash"]):
        ctx.limiter.fail(key)
        raise HTTPException(401, "Wrong username or password")
    ctx.limiter.reset(key)
    ctx.db.audit(user["username"], "login")
    return {"token": make_token(ctx.secret, user["username"], user["role"]), "username": user["username"],
            "role": user["role"]}


@router.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return user


class PasswordIn(BaseModel):
    old_password: str
    new_password: str


@router.post("/auth/password")
def change_password(body: PasswordIn, user: dict = Depends(current_user), ctx: ServerContext = Depends(get_ctx)):
    row = ctx.db.one("SELECT * FROM users WHERE username=?", (user["username"],))
    if not row or not verify_password(body.old_password, row["password_hash"]):
        raise HTTPException(400, "Old password is wrong")
    if len(body.new_password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    ctx.db.update("users", "id", row["id"], {"password_hash": hash_password(body.new_password)})
    ctx.db.audit(user["username"], "password_changed")
    return {"ok": True}


class UserIn(BaseModel):
    username: str
    password: str
    role: str = "teacher"


@router.get("/users")
def list_users(_: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    return ctx.db.query("SELECT id, username, role, created_at FROM users ORDER BY username")


@router.post("/users")
def add_user(body: UserIn, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", body.username):
        raise HTTPException(400, "Username: 3-32 letters, digits, _ . -")
    if ctx.db.one("SELECT id FROM users WHERE lower(username)=?", (body.username.lower(),)):
        raise HTTPException(400, "Username already exists")
    try:
        uid = create_user(ctx.db, body.username, body.password, body.role)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    ctx.db.audit(user["username"], "user_created", f"{body.username} ({body.role})")
    return {"id": uid}


@router.delete("/users/{uid}")
def delete_user(uid: int, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    target = ctx.db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not target:
        raise HTTPException(404, "Not found")
    if target["username"] == user["username"]:
        raise HTTPException(400, "You cannot delete yourself")
    if target["role"] == "admin" and ctx.db.scalar("SELECT COUNT(*) FROM users WHERE role='admin'") <= 1:
        raise HTTPException(400, "At least one admin must remain")
    ctx.db.execute("DELETE FROM users WHERE id=?", (uid,))
    ctx.db.audit(user["username"], "user_deleted", target["username"])
    return {"ok": True}


# ================================================================ boards
@router.get("/boards")
def boards(source: str = Depends(source_param), _: dict = Depends(current_user),
           ctx: ServerContext = Depends(get_ctx)):
    items = board_statuses(ctx.db, ctx.cfg, ctx.now_for(source), ctx.sim, source)
    for b in items:
        if b.get("decision", {}).get("reasons"):
            b["decision"] = {**b["decision"], "reasons": render_all(b["decision"]["reasons"])}
    return {"source": source, "now": ctx.now_for(source).isoformat(), "boards": items}


class BoardIn(BaseModel):
    device_name: str
    classroom_id: Optional[int] = None
    model: str = ""
    active_w: Optional[float] = None
    display_off_w: Optional[float] = None
    suspend_w: Optional[float] = None
    mode: str = "observe"
    id: Optional[str] = None


def _check_mode(mode: str) -> None:
    if mode not in ("observe", "display_only", "full"):
        raise HTTPException(400, "mode must be observe, display_only or full")


@router.post("/boards")
def add_board(body: BoardIn, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    _check_mode(body.mode)
    board_id = body.id or re.sub(r"[^a-z0-9-]", "", body.device_name.lower().replace(" ", "-"))[:40] or \
        f"board-{secrets.token_hex(3)}"
    if ctx.db.one("SELECT id FROM boards WHERE id=?", (board_id,)):
        raise HTTPException(400, "A board with this id already exists")
    token = secrets.token_urlsafe(32)
    ctx.db.insert("boards", {"id": board_id, "classroom_id": body.classroom_id, "device_name": body.device_name,
                             "model": body.model, "token_hash": hash_token(token), "active_w": body.active_w,
                             "display_off_w": body.display_off_w, "suspend_w": body.suspend_w,
                             "config_json": json.dumps({"mode": body.mode}), "created_at": time.time(),
                             "status": "offline"})
    ctx.db.audit(user["username"], "board_created", board_id)
    return {"id": board_id, "token": token,
            "note": "Copy this token into /etc/tahta-uykuda/config.toml on the board. It is shown only once."}


@router.put("/boards/{board_id}")
def edit_board(board_id: str, body: BoardIn, user: dict = Depends(require("admin")),
               ctx: ServerContext = Depends(get_ctx)):
    _check_mode(body.mode)
    row = ctx.db.one("SELECT * FROM boards WHERE id=?", (board_id,))
    if not row:
        raise HTTPException(404, "Board not found")
    config = {**json.loads(row["config_json"] or "{}"), "mode": body.mode}
    ctx.db.update("boards", "id", board_id, {
        "device_name": body.device_name, "classroom_id": body.classroom_id, "model": body.model,
        "active_w": body.active_w, "display_off_w": body.display_off_w, "suspend_w": body.suspend_w,
        "config_json": json.dumps(config)})
    ctx.db.audit(user["username"], "board_updated", board_id)
    return {"ok": True}


@router.delete("/boards/{board_id}")
def delete_board(board_id: str, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    ctx.db.execute("DELETE FROM boards WHERE id=? AND is_demo=0", (board_id,))
    ctx.db.audit(user["username"], "board_deleted", board_id)
    return {"ok": True}


@router.post("/boards/{board_id}/token")
def new_token(board_id: str, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    token = secrets.token_urlsafe(32)
    ctx.db.update("boards", "id", board_id, {"token_hash": hash_token(token)})
    ctx.db.audit(user["username"], "board_token_rotated", board_id)
    return {"id": board_id, "token": token}


class CommandIn(BaseModel):
    kind: str
    minutes: Optional[int] = None
    note: str = ""


@router.post("/boards/{board_id}/command")
def board_command(board_id: str, body: CommandIn, user: dict = Depends(require("teacher")),
                  ctx: ServerContext = Depends(get_ctx)):
    """Teacher Mode. Demo boards react immediately; real boards receive it with their next heartbeat (≤ 5 s)."""
    row = ctx.db.one("SELECT * FROM boards WHERE id=?", (board_id,))
    if not row:
        raise HTTPException(404, "Board not found")
    if body.kind not in COMMANDS and body.kind != "report_wrong":
        raise HTTPException(400, f"kind must be one of {COMMANDS + ('report_wrong',)}")
    if row["is_demo"]:
        return {"queued": False, "state": ctx.sim.event(body.kind, board_id, body.minutes)}
    if body.kind == "report_wrong":
        ctx.db.insert("feedback", {"board_id": board_id, "ts": time.time(), "kind": "wrong_sleep",
                                   "note": body.note[:300], "source": "real"})
    else:
        ctx.db.insert("commands", {"board_id": board_id, "ts": time.time(), "kind": body.kind,
                                   "payload_json": json.dumps({"minutes": body.minutes})})
    ctx.db.audit(user["username"], "board_command", f"{board_id}: {body.kind}")
    return {"queued": True}


# ============================================================ classrooms
class ClassroomIn(BaseModel):
    name: str
    building: str = ""


@router.get("/classrooms")
def classrooms(source: str = Depends(source_param), _: dict = Depends(current_user),
               ctx: ServerContext = Depends(get_ctx)):
    return ctx.db.query("SELECT c.*, (SELECT COUNT(*) FROM periods p WHERE p.classroom_id=c.id) AS n_periods "
                        "FROM classrooms c WHERE is_demo=? ORDER BY name", (1 if source == "demo" else 0,))


@router.post("/classrooms")
def add_classroom(body: ClassroomIn, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    cid = ctx.db.insert("classrooms", {"name": body.name.strip(), "building": body.building})
    ctx.db.audit(user["username"], "classroom_created", body.name)
    return {"id": cid}


@router.put("/classrooms/{cid}")
def edit_classroom(cid: int, body: ClassroomIn, _: dict = Depends(require("admin")),
                   ctx: ServerContext = Depends(get_ctx)):
    ctx.db.update("classrooms", "id", cid, {"name": body.name.strip(), "building": body.building})
    return {"ok": True}


@router.delete("/classrooms/{cid}")
def delete_classroom(cid: int, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    ctx.db.execute("DELETE FROM classrooms WHERE id=?", (cid,))
    ctx.db.audit(user["username"], "classroom_deleted", str(cid))
    _refresh_sim(ctx)
    return {"ok": True}


# ============================================================== schedule
def _refresh_sim(ctx: ServerContext) -> None:
    if ctx.sim is not None and ctx.sim.is_ready():
        ctx.sim.reload_timetables()


@router.get("/schedule")
def get_schedule(classroom_id: Optional[int] = None, source: str = Depends(source_param),
                 _: dict = Depends(current_user), ctx: ServerContext = Depends(get_ctx)):
    if classroom_id is None:
        periods = ctx.db.query("SELECT * FROM periods WHERE classroom_id IS NULL ORDER BY weekday, start")
    else:
        periods = ctx.db.query("SELECT * FROM periods WHERE classroom_id=? ORDER BY weekday, start", (classroom_id,))
    tt = load_timetable(ctx.db, classroom_id, ctx.cfg)
    now = ctx.now_for(source)
    week_start = (now - timedelta(days=now.weekday())).date()
    week = []
    for i in range(7):
        d = week_start + timedelta(days=i)
        week.append({"date": d.isoformat(), "weekday": i, "holiday": tt.is_holiday(d),
                     "blocks": [{**b, "start": hhmm(b["start"]), "end": hhmm(b["end"])} for b in tt.day_blocks(d)]})
    state = tt.state_at(now)
    return {"classroom_id": classroom_id, "uses_default": classroom_id is not None and not periods,
            "periods": periods, "week": week, "state": state.to_dict(), "now": now.isoformat(),
            "school_open": tt.school_open, "school_close": tt.school_close,
            "holidays": ctx.db.query("SELECT * FROM holidays ORDER BY start_date"),
            "overrides": ctx.db.query("SELECT * FROM schedule_overrides WHERE classroom_id IS NULL OR classroom_id=? "
                                      "ORDER BY date DESC, start", (classroom_id if classroom_id is not None else -1,))}


class PeriodIn(BaseModel):
    classroom_id: Optional[int] = None
    weekday: int
    start: str
    end: str
    kind: str = "lesson"
    subject: str = ""


def _validate_period(body: PeriodIn) -> None:
    try:
        Period(body.weekday, body.start, body.end, body.kind, body.subject).validate()
    except (ValueError, IndexError) as exc:
        raise HTTPException(400, f"Invalid period: {exc}")


@router.post("/schedule/periods")
def add_period(body: PeriodIn, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    _validate_period(body)
    pid = ctx.db.insert("periods", dump(body))
    _refresh_sim(ctx)
    return {"id": pid}


@router.put("/schedule/periods/{pid}")
def edit_period(pid: int, body: PeriodIn, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    _validate_period(body)
    ctx.db.update("periods", "id", pid, dump(body))
    _refresh_sim(ctx)
    return {"ok": True}


@router.delete("/schedule/periods/{pid}")
def delete_period(pid: int, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    ctx.db.execute("DELETE FROM periods WHERE id=?", (pid,))
    _refresh_sim(ctx)
    return {"ok": True}


class ImportIn(BaseModel):
    csv: str
    replace: bool = True


@router.post("/schedule/import")
def import_schedule(body: ImportIn, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    try:
        rows = parse_schedule_csv(body.csv)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    names = {r["classroom"] for r in rows}
    ids: dict[str, Optional[int]] = {}
    for name in names:
        if not name:
            ids[name] = None
            continue
        row = ctx.db.one("SELECT id FROM classrooms WHERE name=? AND is_demo=0", (name,))
        ids[name] = row["id"] if row else ctx.db.insert("classrooms", {"name": name})
    if body.replace:
        for cid in ids.values():
            if cid is None:
                ctx.db.execute("DELETE FROM periods WHERE classroom_id IS NULL")
            else:
                ctx.db.execute("DELETE FROM periods WHERE classroom_id=?", (cid,))
    ctx.db.executemany('INSERT INTO periods (classroom_id, weekday, start, "end", kind, subject) VALUES (?,?,?,?,?,?)',
                       [(ids[r["classroom"]], r["weekday"], r["start"], r["end"], r["kind"], r["subject"])
                        for r in rows])
    ctx.db.audit(user["username"], "schedule_imported", f"{len(rows)} rows")
    _refresh_sim(ctx)
    return {"imported": len(rows), "classrooms": sorted(n or "(default)" for n in names)}


class TemplateIn(BaseModel):
    classroom_id: Optional[int] = None
    start: str = "08:30"
    lesson_min: int = 40
    break_min: int = 10
    lessons_before_lunch: int = 5
    lunch_min: int = 45
    lessons_after_lunch: int = 3
    weekdays: List[int] = [0, 1, 2, 3, 4]


@router.post("/schedule/template")
def schedule_template(body: TemplateIn, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    day = standard_turkish_day(body.start, body.lesson_min, body.break_min, body.lessons_before_lunch,
                               body.lunch_min, body.lessons_after_lunch)
    if body.classroom_id is None:
        ctx.db.execute("DELETE FROM periods WHERE classroom_id IS NULL")
    else:
        ctx.db.execute("DELETE FROM periods WHERE classroom_id=?", (body.classroom_id,))
    rows = [(body.classroom_id, wd, s, e, k, "Öğle arası" if k == "lunch" else "")
            for wd in body.weekdays for s, e, k in day]
    ctx.db.executemany('INSERT INTO periods (classroom_id, weekday, start, "end", kind, subject) VALUES (?,?,?,?,?,?)',
                       rows)
    _refresh_sim(ctx)
    return {"created": len(rows)}


class HolidayIn(BaseModel):
    start_date: str
    end_date: str
    name: str = ""


@router.post("/holidays")
def add_holiday(body: HolidayIn, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    try:
        if date.fromisoformat(body.end_date) < date.fromisoformat(body.start_date):
            raise ValueError("end before start")
    except ValueError as exc:
        raise HTTPException(400, f"Invalid dates: {exc}")
    hid = ctx.db.insert("holidays", dump(body))
    _refresh_sim(ctx)
    return {"id": hid}


@router.delete("/holidays/{hid}")
def delete_holiday(hid: int, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    ctx.db.execute("DELETE FROM holidays WHERE id=?", (hid,))
    _refresh_sim(ctx)
    return {"ok": True}


class OverrideIn(BaseModel):
    classroom_id: Optional[int] = None
    date: str
    start: str
    end: str
    kind: str = "cancelled"
    note: str = ""


@router.post("/schedule/overrides")
def add_override(body: OverrideIn, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    if body.kind not in KINDS + ("cancelled",):
        raise HTTPException(400, "Invalid kind")
    try:
        date.fromisoformat(body.date)
        Period(0, body.start, body.end).validate()
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    oid = ctx.db.insert("schedule_overrides", dump(body))
    _refresh_sim(ctx)
    return {"id": oid}


@router.delete("/schedule/overrides/{oid}")
def delete_override(oid: int, _: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    ctx.db.execute("DELETE FROM schedule_overrides WHERE id=?", (oid,))
    _refresh_sim(ctx)
    return {"ok": True}


# ============================================================== settings
EDITABLE = {"general": ["language", "school_open", "school_close"], "policy": None, "ml": None, "energy": None,
            "privacy": None}


@router.get("/settings")
def get_settings(_: dict = Depends(current_user), ctx: ServerContext = Depends(get_ctx)):
    return {k: ctx.cfg[k] for k in EDITABLE} | {"factor_sources": FACTOR_SOURCES,
                                                "commands": list(COMMANDS), "roles": list(ROLES)}


@router.put("/settings")
def put_settings(body: dict, user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    clean: dict[str, Any] = {}
    for section, values in body.items():
        if section not in EDITABLE or not isinstance(values, dict):
            continue
        allowed = EDITABLE[section] or list(ctx.base_cfg[section].keys())
        for key, value in values.items():
            if key not in allowed:
                continue
            default = ctx.base_cfg[section][key]
            if isinstance(default, (int, float)) and not isinstance(default, bool):
                try:
                    value = type(default)(value)
                except (TypeError, ValueError):
                    raise HTTPException(400, f"{section}.{key} must be a number")
                if value < 0:
                    raise HTTPException(400, f"{section}.{key} must not be negative")
            clean.setdefault(section, {})[key] = value
    saved = _deep_merge(ctx.db.get_setting("config_overrides", {}) or {}, clean)
    ctx.db.set_setting("config_overrides", saved)
    ctx.reload_cfg()
    _refresh_sim(ctx)
    ctx.db.audit(user["username"], "settings_changed", json.dumps(clean)[:400])
    return get_settings(user, ctx)


@router.post("/settings/reset")
def reset_settings(user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    ctx.db.set_setting("config_overrides", {})
    ctx.reload_cfg()
    ctx.db.audit(user["username"], "settings_reset")
    return get_settings(user, ctx)


@router.post("/privacy/purge")
def purge(user: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    result = ctx.db.purge_older_than(int(ctx.cfg["privacy"]["retention_days"]))
    ctx.db.audit(user["username"], "data_purged", json.dumps(result))
    return result


# ================================================================ system
@router.get("/system/capabilities")
def capabilities(_: dict = Depends(require("admin"))):
    from ..platform.capabilities import detect
    return detect()


@router.get("/system/audit")
def audit(_: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    return ctx.db.query("SELECT * FROM audit_log ORDER BY ts DESC LIMIT 200")


@router.get("/system/stats")
def stats(_: dict = Depends(require("admin")), ctx: ServerContext = Depends(get_ctx)):
    return ctx.db.counts()
