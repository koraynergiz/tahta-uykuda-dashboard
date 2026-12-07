"""The board agent: the background service running on every smartboard.

Beginner note – what happens every few seconds
----------------------------------------------
1. Read the latest sensor report from the session helper (idle time, media...).
2. Look at the timetable: lesson? break? when is the next lesson?
3. Ask the decision engine (``decision.decide``) what to do.
4. Do it – unless we are in ``observe`` mode, where we only write it down:
   * countdown -> the teacher panel shows "sleeping in 30 s [Cancel]"
   * sleep     -> display off (helper) or suspend (logind + RTC alarm)
   * wake      -> display on
5. Once a minute, save one anonymous sample to the local database.
6. If a school server is configured, send data and receive commands.

Recovery after a power cut: the database is in WAL mode and every state
change is written immediately. On start we close any sleep event that was
left open and start again in the safe "awake" state.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Optional

from .. import __version__
from ..config import data_dir
from ..db import Database
from ..decision import ActivitySnapshot, Capabilities, OverrideState, decide
from ..energy import sleep_power
from ..i18n import render_all
from ..ml.features import live_features
from ..overrides import COMMANDS, command_to_override
from ..platform.power import PowerBackend, make_backend
from ..store import active_predictor, board_power, close_power_event, load_timetable
from ..timeutil import get_tz, minute_of_day
from .ipc import IPCServer, resolve_socket_path
from .sync import ServerSync

log = logging.getLogger("tahta_uykuda.agent")
HELPER_TIMEOUT_S = 20


class Agent:
    def __init__(self, cfg: dict, db: Optional[Database] = None, power: Optional[PowerBackend] = None,
                 capabilities: Optional[dict] = None, clock=time.time):
        self.cfg = cfg
        self.mode = cfg["agent"]["mode"]
        self.db = db or Database(data_dir(cfg) / "agent.db")
        self.power = power or make_backend(self.mode)
        self.clock = clock
        self.tz = get_tz(cfg["general"]["timezone"])
        self.board_id = cfg["agent"]["board_id"] or "local-board"
        self.lock = threading.RLock()
        if capabilities is None:
            from ..platform.capabilities import detect
            capabilities = detect()
        self.capabilities = capabilities
        s = capabilities.get("summary", {})
        self.caps = Capabilities(display_off=bool(s.get("display_off")) and self.mode in ("display_only", "full"),
                                 suspend=bool(s.get("suspend")) and self.mode == "full",
                                 rtc_wake=bool(s.get("rtc_wake")))
        if self.mode == "observe":  # decide as if everything were possible, but never execute
            self.caps = Capabilities(display_off=True, suspend=bool(s.get("suspend")), rtc_wake=bool(s.get("rtc_wake")))
        self.state = "awake"                      # awake | display_off | suspend
        self.override = OverrideState()
        self.countdown_until: Optional[float] = None
        self.countdown_mode: Optional[str] = None
        self.power_event_id: Optional[int] = None
        self.sleep_since: Optional[float] = None
        self.expected_wake: Optional[float] = None
        self.user_wake_at: Optional[float] = None
        self.helper: dict = {}
        self.helper_seen: float = 0.0
        self.last_interaction: Optional[float] = None
        self.events: deque = deque(maxlen=200)
        self.minute_events = 0
        self.minute_media = False
        self.last_sample: float = 0.0
        self.last_decision: dict = {}
        self.last_logged_code = ""
        self.predictor = active_predictor(self.db, "real")
        self.timetable = load_timetable(self.db, None, cfg)
        self.sync: Optional[ServerSync] = None
        if cfg["agent"].get("server_url") and cfg["agent"].get("token"):
            self.sync = ServerSync(self.db, cfg["agent"]["server_url"], self.board_id, cfg["agent"]["token"])
        self._ensure_board_row()
        self._recover()

    # ------------------------------------------------------------ startup
    def _ensure_board_row(self) -> None:
        if not self.db.one("SELECT id FROM boards WHERE id=?", (self.board_id,)):
            self.db.insert("boards", {"id": self.board_id, "device_name": self.board_id, "created_at": self.clock(),
                                      "config_json": json.dumps({"mode": self.mode})})

    def _recover(self) -> None:
        """Close sleep events left open by a crash or power cut (count them as ending at their start)."""
        for ev in self.db.query("SELECT id, start_ts FROM power_events WHERE end_ts IS NULL"):
            self.db.update("power_events", "id", ev["id"], {"end_ts": ev["start_ts"], "woke_by": "recovered"})
        self.power.clear_wake_alarm()

    # ------------------------------------------------------- helper input
    def on_helper_report(self, report: dict) -> dict:
        with self.lock:
            now = self.clock()
            self.helper, self.helper_seen = report, now
            events = int(report.get("events", 0) or 0)
            if events > 0:
                self.events.append((now, events))
                self.minute_events += events
                self.last_interaction = now
                if self.countdown_until:
                    self._cancel_countdown("activity")
            if report.get("media"):
                self.minute_media = True
            if report.get("cancel_countdown"):
                self._cancel_countdown("teacher")
            return self.public_state()

    def handle_command(self, kind: str, minutes: Optional[int] = None, by: str = "teacher", note: str = "") -> dict:
        """Teacher Mode. Manual commands always win over the AI."""
        with self.lock:
            now_ts = self.clock()
            now = datetime.fromtimestamp(now_ts, self.tz)
            if kind == "report_wrong":
                last = self.db.one("SELECT id FROM decisions WHERE action IN ('sleep','countdown') ORDER BY ts DESC LIMIT 1")
                self.db.insert("feedback", {"board_id": self.board_id, "ts": now_ts, "note": note[:300],
                                            "decision_id": last["id"] if last else None})
                return self.public_state()
            if kind not in COMMANDS:
                raise ValueError(f"unknown command {kind}")
            self._cancel_countdown("teacher")
            ov = command_to_override(kind, now, self.timetable.state_at(now), self.cfg["general"]["school_close"],
                                     minutes)
            self.override = ov or OverrideState()
            if ov:
                self.db.insert("overrides", {"board_id": self.board_id, "ts": now_ts, "kind": ov.kind,
                                             "until_ts": ov.until.timestamp() if ov.until else None, "by_role": by})
            if kind in ("wake", "resume") or (ov and ov.kind != "sleep_now"):
                if self.state != "awake":
                    self._wake("teacher")
                self.last_interaction = now_ts
            log.info("Teacher command: %s", kind)
        self.tick()
        return self.public_state()

    def dispatch(self, request: dict) -> dict:
        kind = request.get("type")
        if kind == "report":
            return self.on_helper_report(request)
        if kind == "command":
            return self.handle_command(str(request.get("kind")), request.get("minutes"), note=request.get("note", ""))
        return self.public_state()

    # --------------------------------------------------------------- tick
    def activity(self, now: float) -> ActivitySnapshot:
        helper_ok = now - self.helper_seen < HELPER_TIMEOUT_S
        idle = self.helper.get("idle_s") if helper_ok else None
        if idle is None and self.last_interaction:
            idle = now - self.last_interaction if helper_ok else None
        inhibitors = list(self.power.sleep_inhibitors())
        if helper_ok and self.helper.get("inhibited"):
            inhibitors.append("session")
        e5 = sum(c for t, c in self.events if now - t < 300)
        e15 = sum(c for t, c in self.events if now - t < 900)
        return ActivitySnapshot(idle_s=idle, events_5=e5, events_15=e15,
                                media_playing=bool(helper_ok and self.helper.get("media")),
                                presentation=bool(helper_ok and self.helper.get("presentation")),
                                inhibitors=inhibitors, session_helper=helper_ok)

    def tick(self) -> dict:
        with self.lock:
            now_ts = self.clock()
            now = datetime.fromtimestamp(now_ts, self.tz)
            sched = self.timetable.state_at(now)
            act = self.activity(now_ts)
            if now_ts - self.last_sample >= self.cfg["agent"]["sample_interval_s"]:
                self._sample(now, sched, act)
            slot = self.predictor.slot_rate(self.board_id, now.weekday(), minute_of_day(now)) if self.predictor else None
            feats: dict = {}

            def predict():
                if not self.predictor:
                    return None
                feats.update(live_features(now.weekday(), minute_of_day(now), sched.phase,
                                           sched.minutes_to_next_lesson, sched.minutes_into_period,
                                           sched.minutes_left_in_period, act.idle_s, act.events_5, act.events_15,
                                           act.media_playing, act.presentation, slot))
                return self.predictor.predict(feats)

            uw = (now_ts - self.user_wake_at) / 60 if self.user_wake_at else None
            d = decide(now, sched, act, self.override, self.caps, self.cfg["policy"], predict=predict,
                       asleep=self.state != "awake", slot_rate=slot, minutes_since_user_wake=uw,
                       require_rtc_for_suspend=self.cfg["agent"]["require_rtc_for_suspend"],
                       require_helper_for_countdown=self.cfg["agent"]["require_session_helper_for_countdown"])
            if self.override.kind == "sleep_now":
                self.override = OverrideState()
            self._apply(d, now_ts, feats)
            return d.to_dict()

    def _apply(self, d, now_ts: float, feats: dict) -> None:
        action = d.action
        observe = self.mode == "observe"
        if action == "countdown" and not observe:
            if self.countdown_until is None:
                self.countdown_until, self.countdown_mode = now_ts + self.cfg["policy"]["countdown_s"], d.mode
                self._log_decision(d, now_ts, feats)
            elif now_ts >= self.countdown_until:
                self._sleep(d.mode or self.countdown_mode or "display_off", d, now_ts, feats)
        elif action == "sleep" and not observe and self.state == "awake":
            self._sleep(d.mode or "display_off", d, now_ts, feats)
        elif action == "wake":
            self._log_decision(d, now_ts, feats)
            self._wake("schedule" if d.reasons and d.reasons[0]["code"] == "wake_for_lesson" else "user")
        else:
            if action not in ("countdown",):
                self.countdown_until = None
            code = d.reasons[0]["code"] if d.reasons else ""
            if observe and action in ("sleep", "countdown"):
                if self.last_logged_code != "observe":
                    self._log_decision(d, now_ts, feats, executed=False)
                    self.last_logged_code = "observe"
            elif code != self.last_logged_code:
                self._log_decision(d, now_ts, feats)
        self.last_decision = {"action": action, "mode": d.mode, "confidence": d.confidence,
                              "probability": d.probability, "reasons": d.reasons, "source": d.source,
                              "observe_only": observe and action in ("sleep", "countdown")}

    # ------------------------------------------------------------ actions
    def _sleep(self, mode: str, d, now_ts: float, feats: dict) -> None:
        self.countdown_until = None
        if mode == "display_off" and now_ts - self.helper_seen >= HELPER_TIMEOUT_S:
            # Only the session helper can switch the display off. Without it we would record savings that
            # never happened, so we stay awake instead.
            log.info("No session helper connected – cannot turn the display off; staying awake")
            return
        if mode == "suspend":
            wake_at = d.wake_at.timestamp() if d.wake_at else None
            if wake_at and not self.power.set_wake_alarm(wake_at):
                log.warning("RTC alarm could not be verified -> display off instead of suspend")
                mode = "display_off"
            self.expected_wake = wake_at
        did = self._log_decision(d, now_ts, feats)
        self.power_event_id = self.db.insert("power_events", {"board_id": self.board_id, "start_ts": now_ts,
                                                              "mode": mode, "decision_id": did})
        self.state, self.sleep_since = mode, now_ts
        log.info("Sleeping (%s)", mode)
        if mode == "suspend":
            if not self.power.suspend():
                self._wake("error")

    def _wake(self, woke_by: str) -> None:
        if self.state == "awake":
            return
        now_ts = self.clock()
        if self.power_event_id:
            board = self.db.one("SELECT * FROM boards WHERE id=?", (self.board_id,)) or {}
            close_power_event(self.db, self.power_event_id, now_ts, woke_by, board, self.cfg)
        if woke_by == "user":
            self.user_wake_at = now_ts
        self.state, self.power_event_id, self.sleep_since, self.expected_wake = "awake", None, None, None
        self.power.clear_wake_alarm()
        log.info("Awake (by %s)", woke_by)

    def on_resume(self) -> None:
        """Called when the main loop notices that the system was suspended."""
        with self.lock:
            now_ts = self.clock()
            by_schedule = self.expected_wake is not None and abs(now_ts - self.expected_wake) < 180
            self._wake("schedule" if by_schedule else "user")

    def _cancel_countdown(self, by: str) -> None:
        if self.countdown_until:
            self.countdown_until = None
            log.info("Countdown cancelled (%s)", by)

    # ------------------------------------------------------------ records
    def _sample(self, now: datetime, sched, act: ActivitySnapshot) -> None:
        self.last_sample = now.timestamp()
        self.db.insert("samples", {
            "board_id": self.board_id, "ts": now.timestamp(), "weekday": now.weekday(), "minute": minute_of_day(now),
            "phase": sched.phase, "min_to_next": sched.minutes_to_next_lesson, "min_into": sched.minutes_into_period,
            "min_left": sched.minutes_left_in_period, "idle_s": act.idle_s, "events": self.minute_events,
            "media": int(self.minute_media or act.media_playing), "presentation": int(act.presentation),
            "state": self.state})
        self.minute_events, self.minute_media = 0, False

    def _log_decision(self, d, now_ts: float, feats: dict, executed: bool = True) -> int:
        self.last_logged_code = d.reasons[0]["code"] if d.reasons else ""
        expl = self.predictor.explain(feats, lang=self.cfg["general"]["language"]) if (self.predictor and feats) else []
        reasons = d.reasons + ([{"code": "observe_mode", "params": {}}] if not executed else [])
        return self.db.insert("decisions", {
            "board_id": self.board_id, "ts": now_ts, "action": d.action, "mode": d.mode, "confidence": d.confidence,
            "probability": d.probability, "reasons_json": json.dumps(reasons), "explanation_json": json.dumps(expl),
            "decided_by": d.source, "executed": int(executed),
            "model_version": self.predictor.version if self.predictor else None})

    # ---------------------------------------------------------- reporting
    def public_state(self) -> dict:
        now_ts = self.clock()
        now = datetime.fromtimestamp(now_ts, self.tz)
        sched = self.timetable.state_at(now)
        e = board_power(self.db.one("SELECT * FROM boards WHERE id=?", (self.board_id,)) or {}, self.cfg)
        if self.state != "awake":
            status, watts = "sleep", sleep_power({**self.cfg["energy"], **e}, self.state)
        elif self.override.active(now):
            status, watts = "override", e["active_w"]
        elif self.countdown_until:
            status, watts = "countdown", e["active_w"]
        else:
            status, watts = "active", e["active_w"]
        decision = dict(self.last_decision)
        if decision.get("reasons"):
            decision["reasons"] = render_all(decision["reasons"])
        return {
            "board_id": self.board_id, "mode": self.mode, "status": status, "power_state": self.state,
            "watts": watts, "display": "off" if self.state == "display_off" else "on",
            "countdown_s": max(0, round(self.countdown_until - now_ts)) if self.countdown_until else None,
            "override": {"kind": self.override.kind, "until": self.override.until.isoformat()
                         if self.override.until else None} if self.override.active(now) else None,
            "phase": sched.phase, "current_period": sched.period,
            "next_lesson": sched.next_lesson_start.isoformat() if sched.next_lesson_start else None,
            "last_interaction": datetime.fromtimestamp(self.last_interaction, self.tz).isoformat()
            if self.last_interaction else None,
            "sleep_since": datetime.fromtimestamp(self.sleep_since, self.tz).isoformat() if self.sleep_since else None,
            "sleep_minutes": round((now_ts - self.sleep_since) / 60) if self.sleep_since else 0,
            "media": bool(self.helper.get("media")), "decision": decision,
            "model": self.predictor.version if self.predictor else None, "version": __version__,
        }

    # ----------------------------------------------------------- syncing
    def sync_once(self) -> None:
        if not self.sync:
            return
        reply = self.sync.heartbeat(self.public_state(), self.capabilities.get("summary", {}))
        if not reply:
            return
        for cmd in reply.get("commands", []):
            try:
                self.handle_command(cmd["kind"], cmd.get("minutes"), by="remote")
            except ValueError:
                log.warning("Ignoring unknown remote command %s", cmd)
        new_mode = (reply.get("config") or {}).get("mode")
        if new_mode and new_mode != self.mode:
            log.warning("Server requests mode %s; edit config.toml and restart to apply (safety).", new_mode)
        if reply.get("model_version") and reply["model_version"] != (self.predictor.version if self.predictor else None):
            data = self.sync.fetch_model()
            if data:
                self.db.execute("UPDATE model_runs SET is_active=0 WHERE source='real'")
                self.db.insert("model_runs", {"ts": self.clock(), "source": "real", "status": "ready", "n_samples": 0,
                                              "n_days": 0, "report_json": json.dumps({"from_server": data["version"]}),
                                              "model_json": json.dumps(data["model"]), "is_active": 1})
                self.predictor = active_predictor(self.db, "real")
                if self.predictor:
                    self.predictor.version = data["version"]
        if reply.get("schedule_version") != self.sync.schedule_version:
            sched = self.sync.fetch_schedule()
            if sched:
                self._store_schedule(sched)
                self.sync.schedule_version = reply.get("schedule_version")

    def _store_schedule(self, data: dict) -> None:
        with self.lock:
            self.db.execute("DELETE FROM periods")
            self.db.execute("DELETE FROM holidays")
            self.db.execute("DELETE FROM schedule_overrides")
            self.db.executemany('INSERT INTO periods (classroom_id, weekday, start, "end", kind, subject) '
                                'VALUES (NULL,?,?,?,?,?)',
                                [(p["weekday"], p["start"], p["end"], p["kind"], p.get("subject", ""))
                                 for p in data.get("periods", [])])
            self.db.executemany("INSERT INTO holidays (start_date, end_date, name) VALUES (?,?,?)",
                                [(h["start_date"], h["end_date"], h.get("name", "")) for h in data.get("holidays", [])])
            self.db.executemany('INSERT INTO schedule_overrides (classroom_id, date, start, "end", kind, note) '
                                'VALUES (NULL,?,?,?,?,?)',
                                [(o["date"], o["start"], o["end"], o["kind"], o.get("note", ""))
                                 for o in data.get("overrides", [])])
            self.timetable = load_timetable(self.db, None, self.cfg)
            log.info("Timetable updated from server (%d periods)", len(data.get("periods", [])))


def run_agent(cfg: dict) -> None:
    """Main loop used by the systemd service."""
    agent = Agent(cfg)
    ipc = IPCServer(resolve_socket_path(cfg), agent.dispatch)
    ipc.start()
    log.info("Tahta Uykuda agent %s started (mode=%s, board=%s, ML=%s)", __version__, agent.mode, agent.board_id,
             "on" if agent.predictor else "off")
    interval = float(cfg["agent"]["loop_interval_s"])
    last_wall, last_mono = time.time(), time.monotonic()
    last_sync = last_model_check = 0.0
    try:
        while True:
            time.sleep(interval)
            wall, mono = time.time(), time.monotonic()
            if (wall - last_wall) - (mono - last_mono) > 30 and agent.state == "suspend":
                agent.on_resume()   # wall clock jumped but monotonic did not -> we were suspended
            last_wall, last_mono = wall, mono
            try:
                agent.tick()
            except Exception:
                log.exception("tick failed – staying awake")
            if agent.sync and wall - last_sync > 5:
                last_sync = wall
                threading.Thread(target=agent.sync_once, daemon=True).start()
            if wall - last_model_check > 600:  # pick up a model trained locally by the nightly timer
                last_model_check = wall
                p = active_predictor(agent.db, "real")
                if p and (not agent.predictor or p.version != agent.predictor.version):
                    agent.predictor = p
                    log.info("Loaded model %s", p.version)
    except KeyboardInterrupt:
        pass
    finally:
        ipc.stop()
