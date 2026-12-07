"""Interactive demonstration mode: a virtual school with simulated smartboards.

Beginner note
-------------
This lets you show the project on any laptop (Windows, macOS, Linux) to a
jury. A virtual clock runs faster than real time (default: 1 real second =
1 simulated minute). Every simulated board uses the SAME decision engine
and the SAME machine-learning code as a real board – only the sensors and
the power switch are pretended.

Safety: this module never imports the power-management code, so it CANNOT
suspend or shut down the computer it runs on.

All data written here has ``source='demo'`` so it is never confused with
real experimental results.
"""
from __future__ import annotations

import logging
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Optional

from .db import Database
from .decision import ActivitySnapshot, Capabilities, OverrideState, decide
from .energy import sleep_power
from .ml.features import live_features
from .ml.predictor import Predictor
from .ml.train import train_model
from .overrides import command_to_override
from .schedule import Timetable, standard_turkish_day
from .store import (active_predictor, board_power, close_power_event, load_timetable, samples_frame,
                    save_model_run)
from .timeutil import get_tz, hhmm, minute_of_day, minutes_of, parse_hhmm

log = logging.getLogger(__name__)

DEMO_CLASSROOMS = [
    # name, usage intensity (0-1), video affinity, hardware profile
    ("9-A", 0.75, 0.20, "full"),
    ("9-B", 0.60, 0.15, "full"),
    ("10-A", 0.70, 0.25, "full"),
    ("10-C", 0.45, 0.10, "display_only"),
    ("11-B", 0.65, 0.20, "full"),
    ("12-A", 0.55, 0.30, "full"),
    ("Fizik Lab.", 0.80, 0.35, "full"),
    ("Kütüphane", 0.15, 0.05, "display_only"),
]
SUBJECTS = ["Matematik", "Fizik", "Kimya", "Biyoloji", "Türk Dili ve Edebiyatı", "Tarih", "Coğrafya",
            "İngilizce", "Felsefe", "Din Kültürü", "Beden Eğitimi", "Bilişim", "Görsel Sanatlar", "Müzik"]


@dataclass
class SimBoard:
    id: str
    classroom_id: int
    classroom: str
    intensity: float
    video_affinity: float
    caps: Capabilities
    state: str = "awake"                       # awake | display_off | suspend
    last_interaction: Optional[datetime] = None
    media_until: Optional[datetime] = None
    manual_media: bool = False
    override: OverrideState = field(default_factory=OverrideState)
    countdown_since: Optional[datetime] = None
    power_event_id: Optional[int] = None
    sleep_since: Optional[datetime] = None
    user_wake_at: Optional[datetime] = None
    events: deque = field(default_factory=lambda: deque(maxlen=20))
    pending_touch: int = 0
    offline: bool = False
    error: bool = False
    last_decision: dict = field(default_factory=dict)
    last_logged: str = ""


class SchoolSimulator:
    def __init__(self, db: Database, cfg: dict, seed: int = 7):
        self.db, self.cfg = db, cfg
        self.tz = get_tz(cfg["general"]["timezone"])
        self.lock = threading.RLock()
        self.boards: list[SimBoard] = []
        self.timetables: dict[int, Timetable] = {}
        self.now: Optional[datetime] = None
        self.speed = 60.0          # simulated seconds per real second
        self.running = False
        self.auto_activity = True
        self.seed = seed
        self.predictor: Optional[Predictor] = None
        self.model_report: Optional[dict] = None
        self.event_log: deque = deque(maxlen=60)
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._sample_buffer: list[tuple] = []
        self._decision_buffer: list[tuple] = []
        self.history_mode = False
        self.observe_only = False

    # ================================================================ setup
    def is_ready(self) -> bool:
        return bool(self.boards)

    def reset(self, history_weeks: int = 3, train: bool = True) -> dict:
        """Delete all demo data, build the virtual school, generate history and train the demo model."""
        self.stop()
        t0 = time.time()
        with self.lock:
            db = self.db
            for table in ("samples", "decisions", "power_events", "overrides", "feedback", "model_runs"):
                db.execute(f"DELETE FROM {table} WHERE source='demo'")
            db.execute("DELETE FROM commands WHERE board_id IN (SELECT id FROM boards WHERE is_demo=1)")
            db.execute("DELETE FROM boards WHERE is_demo=1")
            db.execute("DELETE FROM classrooms WHERE is_demo=1")
            rng = random.Random(self.seed)
            self.boards = []
            day = standard_turkish_day()
            for name, intensity, video, profile in DEMO_CLASSROOMS:
                cid = db.insert("classrooms", {"name": name, "building": "Demo", "is_demo": 1})
                free_slots = set(rng.sample([(wd, i) for wd in range(5) for i in range(8)], rng.randint(1, 3)))
                rows = []
                for wd in range(5):
                    lesson_idx = 0
                    for start, end, kind in day:
                        k, subject = kind, ""
                        if kind == "lesson":
                            subject = rng.choice(SUBJECTS)
                            if (wd, lesson_idx) in free_slots:
                                k, subject = "free", "Boş ders"
                            lesson_idx += 1
                        elif kind == "lunch":
                            subject = "Öğle arası"
                        rows.append((cid, wd, start, end, k, subject))
                db.executemany('INSERT INTO periods (classroom_id, weekday, start, "end", kind, subject) '
                               'VALUES (?,?,?,?,?,?)', rows)
                board_id = "demo-" + name.lower().replace(" ", "").replace(".", "").replace("ü", "u").replace(
                    "ç", "c").replace("ı", "i").replace("ş", "s").replace("ğ", "g").replace("ö", "o")
                caps = Capabilities(display_off=True, suspend=profile == "full", rtc_wake=profile == "full")
                db.insert("boards", {
                    "id": board_id, "classroom_id": cid, "device_name": f"ETAP-{name}", "model": "Demo 75\"",
                    "is_demo": 1, "created_at": time.time(), "status": "active",
                    "capabilities_json": f'{{"display_off": true, "suspend": {str(caps.suspend).lower()}, '
                                         f'"rtc_wake": {str(caps.rtc_wake).lower()}, "simulated": true}}',
                })
                self.boards.append(SimBoard(board_id, cid, name, intensity, video, caps))
            self.reload_timetables()

            today = datetime.now(self.tz).replace(hour=0, minute=0, second=0, microsecond=0)
            start_day = today + timedelta(days=(7 - today.weekday()) % 7)  # next Monday (or today)
            report = {"history_days": 0}
            if history_weeks > 0:
                report["history_days"] = self._generate_history(start_day, history_weeks)
            self.now = start_day.replace(hour=8, minute=0)
            for b in self.boards:
                b.state, b.override, b.countdown_since, b.power_event_id = "awake", OverrideState(), None, None
                b.last_interaction = self.now - timedelta(minutes=30)
                b.events.clear()
            self.predictor = None
            if train:
                report["model"] = self.train()
            report["seconds"] = round(time.time() - t0, 1)
            self._log("reset", None, {"days": report["history_days"]})
            return report

    def reload_timetables(self) -> None:
        with self.lock:
            self.timetables = {b.classroom_id: load_timetable(self.db, b.classroom_id, self.cfg) for b in self.boards}

    def attach_existing(self) -> bool:
        """Re-use demo boards that already exist in the database (after a server restart)."""
        rows = self.db.query("SELECT b.*, c.name AS cname FROM boards b JOIN classrooms c ON c.id=b.classroom_id "
                             "WHERE b.is_demo=1 ORDER BY c.id")
        if not rows:
            return False
        lookup = {n: (i, v, p) for n, i, v, p in DEMO_CLASSROOMS}
        self.boards = []
        for r in rows:
            intensity, video, profile = lookup.get(r["cname"], (0.5, 0.15, "full"))
            caps = Capabilities(True, profile == "full", profile == "full")
            self.boards.append(SimBoard(r["id"], r["classroom_id"], r["cname"], intensity, video, caps))
        self.db.execute("UPDATE power_events SET end_ts=start_ts, woke_by='restart' WHERE source='demo' AND end_ts IS NULL")
        self.reload_timetables()
        last = self.db.scalar("SELECT MAX(ts) FROM samples WHERE source='demo'")
        self.now = (datetime.fromtimestamp(last, self.tz) if last else datetime.now(self.tz)).replace(second=0, microsecond=0)
        for b in self.boards:
            b.last_interaction = self.now - timedelta(minutes=30)
        self.predictor = active_predictor(self.db, "demo")
        return True

    def _generate_history(self, start_day: datetime, weeks: int) -> int:
        """Fast-forward through past school days: week 1 observe-only (baseline), then rule-based mode."""
        self.history_mode = True
        days = 0
        try:
            first = start_day - timedelta(days=7 * weeks)
            for offset in range(7 * weeks):
                day = first + timedelta(days=offset)
                if day.weekday() >= 5:
                    continue
                self.observe_only = offset < 7
                self._run_day(day)
                days += 1
            self._flush()
        finally:
            self.history_mode = False
            self.observe_only = False
        return days

    def _run_day(self, day: datetime) -> None:
        open_m = minutes_of(parse_hhmm(self.cfg["general"]["school_open"]))
        close_m = minutes_of(parse_hhmm(self.cfg["general"]["school_close"]))
        self.now = day.replace(hour=0, minute=0) + timedelta(minutes=open_m)
        for b in self.boards:
            b.state, b.override, b.countdown_since = "awake", OverrideState(), None
            b.last_interaction = self.now - timedelta(hours=12)
            b.events.clear()
        while minute_of_day(self.now) < close_m:
            self._step_minute()
            self.now += timedelta(minutes=1)
        self._end_of_day()

    def train(self) -> dict:
        report = train_model(samples_frame(self.db, "demo"), self.cfg["policy"], self.cfg["ml"],
                             tz=self.cfg["general"]["timezone"], source="demo")
        save_model_run(self.db, report)
        self.predictor = active_predictor(self.db, "demo")
        self.model_report = report
        return {k: report.get(k) for k in ("status", "message", "n_samples", "n_days", "metrics")}

    # ============================================================ clock thread
    def start(self) -> None:
        with self.lock:
            if not self.boards and not self.attach_existing():
                self.reset()
            if self._thread and self._thread.is_alive():
                self.running = True
                return
            self.running = True
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="sim-clock", daemon=True)
            self._thread.start()

    def pause(self) -> None:
        self.running = False

    def stop(self) -> None:
        self.running = False
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None

    def _loop(self) -> None:
        carry = 0.0
        last = time.monotonic()
        while not self._stop.is_set():
            time.sleep(0.2)
            nowm = time.monotonic()
            dt, last = nowm - last, nowm
            if not self.running:
                continue
            carry += dt * self.speed
            steps = int(carry // 60)
            if steps <= 0:
                continue
            carry -= steps * 60
            with self.lock:
                for _ in range(min(steps, 120)):
                    self._advance_one()
                self._flush()

    def _advance_one(self) -> None:
        close_m = minutes_of(parse_hhmm(self.cfg["general"]["school_close"]))
        self._step_minute()
        self.now += timedelta(minutes=1)
        if minute_of_day(self.now) >= close_m:
            self._end_of_day()
            self._jump_to_next_morning()

    def _jump_to_next_morning(self) -> None:
        open_m = minutes_of(parse_hhmm(self.cfg["general"]["school_open"]))
        day = (self.now + timedelta(days=1)).replace(hour=0, minute=0, second=0)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        self.now = day + timedelta(minutes=open_m)
        for b in self.boards:
            b.state, b.override, b.countdown_since, b.media_until = "awake", OverrideState(), None, None
            b.manual_media = False
            b.last_interaction = self.now - timedelta(hours=12)
            b.events.clear()
            b.sleep_since = None
        self._log("new_day", None, {"date": self.now.date().isoformat()})

    def fast_forward(self, minutes: int) -> None:
        with self.lock:
            for _ in range(max(0, min(int(minutes), 24 * 60))):
                self._advance_one()
            self._flush()

    # ============================================================ behaviour
    def _rng(self, *key) -> random.Random:
        return random.Random("|".join(map(str, (self.seed,) + key)))

    def _generated_events(self, b: SimBoard, sched, t: datetime) -> tuple[int, bool]:
        """How many interaction bursts does the (virtual) teacher make this minute? Is a video playing?"""
        if not self.auto_activity and not self.history_mode:
            return 0, False
        phase = sched.phase
        minute_rng = self._rng(b.id, t.isoformat())
        if phase in ("lesson", "free") and sched.period:
            pr = self._rng(b.id, t.date().isoformat(), sched.period["start"])
            uses = pr.random() < (b.intensity if phase == "lesson" else b.intensity * 0.3)
            video_start = pr.randint(3, 25) if pr.random() < b.video_affinity else None
            video_len = pr.randint(4, 12)
            first_use = pr.randint(0, 6)
            if not uses:
                return 0, False
            m = int(sched.minutes_into_period)
            video = video_start is not None and video_start <= m < video_start + video_len
            if m < first_use:
                return 0, video
            p = 0.15 if video else 0.6
            return (minute_rng.randint(1, 4) if minute_rng.random() < p else 0), video
        p = {"break": 0.05, "lunch": 0.02, "outside": 0.01}.get(phase, 0.0)
        return (1 if minute_rng.random() < p else 0), False

    # ============================================================ one minute
    def _step_minute(self) -> None:
        t = self.now
        policy = self.cfg["policy"]
        for b in self.boards:
            if b.offline:
                continue
            tt = self.timetables.get(b.classroom_id)
            if tt is None:
                continue
            sched = tt.state_at(t)
            gen_events, gen_video = self._generated_events(b, sched, t)
            events = gen_events + b.pending_touch
            b.pending_touch = 0
            if gen_video and (b.media_until is None or b.media_until < t):
                b.media_until = t + timedelta(minutes=1)
            media = b.manual_media or (b.media_until is not None and b.media_until > t)
            if media and b.state != "awake":
                events = max(events, 1)  # someone pressed play -> they must have woken the board

            # A person touches a sleeping board -> it wakes (display_off) / teacher presses power (suspend)
            if events and b.state != "awake":
                self._wake(b, "user")
            if events:
                b.last_interaction = t
                b.events.append((t, events))
                if b.countdown_since:  # activity cancels the countdown
                    b.countdown_since = None
                    self._log("countdown_cancelled", b, {})

            if b.state != "suspend":
                self._record_sample(b, t, sched, events, media)

            idle_s = (t - b.last_interaction).total_seconds() if b.last_interaction else None
            e5 = sum(c for ts, c in b.events if (t - ts).total_seconds() < 300)
            e15 = sum(c for ts, c in b.events if (t - ts).total_seconds() < 900)
            activity = ActivitySnapshot(idle_s=idle_s, events_5=e5, events_15=e15, media_playing=media,
                                        presentation=False, inhibitors=[], session_helper=True)
            slot_rate = self.predictor.slot_rate(b.id, t.weekday(), minute_of_day(t)) if self.predictor else None
            feats = None

            def predict() -> Optional[float]:
                nonlocal feats
                if not self.predictor or self.history_mode:
                    return None
                feats = live_features(t.weekday(), minute_of_day(t), sched.phase, sched.minutes_to_next_lesson,
                                      sched.minutes_into_period, sched.minutes_left_in_period, idle_s, e5, e15,
                                      media, False, slot_rate)
                return self.predictor.predict(feats)

            uw = (t - b.user_wake_at).total_seconds() / 60 if b.user_wake_at else None
            d = decide(t, sched, activity, b.override, b.caps, policy, predict=predict,
                       asleep=b.state != "awake", slot_rate=slot_rate, minutes_since_user_wake=uw)
            if b.override.kind == "sleep_now":
                b.override = OverrideState()
            self._apply(b, d, t, feats)

    def _apply(self, b: SimBoard, d, t: datetime, feats: Optional[dict]) -> None:
        action = d.action
        if self.observe_only and action in ("sleep", "countdown"):
            if b.last_logged != "observe":  # log only the first minute of each idle stretch
                self._record_decision(b, t, d, feats, executed=False)
                b.last_logged = "observe"
            return
        if action == "countdown":
            if b.countdown_since is None:
                b.countdown_since = t
                self._record_decision(b, t, d, feats)
                self._log("countdown", b, {"mode": d.mode})
                return
            # countdown already shown for a minute (> countdown_s) without anyone cancelling it -> sleep
            action = "sleep"
            d = replace(d, action="sleep")
        else:
            b.countdown_since = None
        if action == "sleep" and b.state == "awake":
            did = self._record_decision(b, t, d, feats)
            b.state, b.sleep_since = d.mode or "display_off", t
            b.power_event_id = self.db.insert("power_events", {
                "board_id": b.id, "start_ts": t.timestamp(), "mode": b.state, "decision_id": did, "source": "demo"})
            self._log("sleep", b, {"mode": b.state})
        elif action == "wake":
            self._record_decision(b, t, d, feats)
            self._wake(b, "schedule" if d.reasons and d.reasons[0]["code"] == "wake_for_lesson" else "teacher")
        elif action == "stay_awake":
            key = d.reasons[0]["code"] if d.reasons else ""
            if key != b.last_logged:
                if self.history_mode:
                    b.last_logged = key
                else:
                    self._record_decision(b, t, d, feats)
        b.last_decision = {"action": action, "mode": d.mode, "confidence": d.confidence,
                           "probability": d.probability, "reasons": d.reasons, "source": d.source}

    def _wake(self, b: SimBoard, woke_by: str) -> None:
        if b.state == "awake":
            return
        t = self.now
        if b.power_event_id:
            board_row = self.db.one("SELECT * FROM boards WHERE id=?", (b.id,)) or {}
            close_power_event(self.db, b.power_event_id, t.timestamp(), woke_by, board_row, self.cfg)
        if woke_by == "user":
            b.user_wake_at = t
        b.state, b.power_event_id, b.sleep_since, b.countdown_since = "awake", None, None, None
        self._log("wake", b, {"by": woke_by})

    def _end_of_day(self) -> None:
        for b in self.boards:
            if b.state != "awake":
                self._wake(b, "end_of_day")
        self._flush()

    # ============================================================ recording
    def _record_sample(self, b: SimBoard, t: datetime, sched, events: int, media: bool) -> None:
        idle_s = (t - b.last_interaction).total_seconds() if b.last_interaction else None
        self._sample_buffer.append((
            b.id, t.timestamp(), t.weekday(), minute_of_day(t), sched.phase, sched.minutes_to_next_lesson,
            sched.minutes_into_period, sched.minutes_left_in_period, idle_s, events, int(media), 0,
            "awake" if b.state == "awake" else b.state, "demo"))
        if len(self._sample_buffer) > 5000:
            self._flush()

    def _record_decision(self, b: SimBoard, t: datetime, d, feats: Optional[dict], executed: bool = True) -> int:
        import json
        expl = self.predictor.explain(feats) if (self.predictor and feats) else []
        b.last_logged = d.reasons[0]["code"] if d.reasons else ""
        return self.db.insert("decisions", {
            "board_id": b.id, "ts": t.timestamp(), "action": d.action, "mode": d.mode,
            "confidence": d.confidence, "probability": d.probability, "reasons_json": json.dumps(d.reasons),
            "explanation_json": json.dumps(expl), "decided_by": d.source, "executed": int(executed),
            "model_version": self.predictor.version if self.predictor else None, "source": "demo"})

    def _flush(self) -> None:
        if self._sample_buffer:
            self.db.executemany(
                "INSERT INTO samples (board_id, ts, weekday, minute, phase, min_to_next, min_into, min_left, idle_s,"
                " events, media, presentation, state, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                self._sample_buffer)
            self._sample_buffer = []

    def _log(self, kind: str, b: Optional[SimBoard], data: dict) -> None:
        if self.history_mode:
            return
        self.event_log.appendleft({"time": self.now.isoformat() if self.now else None, "kind": kind,
                                   "board": b.id if b else None, "classroom": b.classroom if b else None, **data})

    # ============================================================ user actions
    def board(self, board_id: str) -> SimBoard:
        for b in self.boards:
            if b.id == board_id:
                return b
        raise KeyError(board_id)

    def event(self, kind: str, board_id: Optional[str] = None, minutes: Optional[int] = None) -> dict:
        """Handle a button press from the Demo page."""
        with self.lock:
            if not self.boards and not self.attach_existing():
                self.reset()
            t = self.now
            targets = [self.board(board_id)] if board_id else self.boards
            if kind == "lesson_start":
                self._jump(lambda s: s.phase == "lesson" and s.minutes_into_period < 1)
            elif kind == "lesson_end":
                self._jump(lambda s: s.phase != "lesson", require_first=lambda s: s.phase == "lesson")
            elif kind == "break":
                self._jump(lambda s: s.phase in ("break", "lunch"))
            elif kind == "end_of_day":
                close_m = minutes_of(parse_hhmm(self.cfg["general"]["school_close"]))
                self.fast_forward(int(close_m - minute_of_day(self.now)))
            elif kind == "next_day":
                self._end_of_day()
                self._jump_to_next_morning()
            elif kind == "free_period":
                for b in targets:
                    self._make_free(b)
                self.reload_timetables()
            elif kind == "touch":
                for b in targets:
                    b.pending_touch += 3
                self._advance_one()
            elif kind in ("video_start", "video_stop"):
                for b in targets:
                    b.manual_media = kind == "video_start"
                    if kind == "video_start":
                        b.pending_touch += 1
                self._advance_one()
            elif kind in ("keep_awake", "pause_15", "pause_30", "pause_60", "until_lesson_end", "disable_auto",
                          "sleep_now", "resume", "wake"):
                for b in targets:
                    self._teacher(b, kind, minutes)
                self._advance_one()
            elif kind == "report_wrong":
                for b in targets:
                    last = self.db.one("SELECT id FROM decisions WHERE board_id=? AND action IN ('sleep','countdown') "
                                       "ORDER BY ts DESC LIMIT 1", (b.id,))
                    self.db.insert("feedback", {"board_id": b.id, "ts": t.timestamp(), "kind": "wrong_sleep",
                                                "decision_id": last["id"] if last else None, "source": "demo"})
                    self._log("feedback", b, {})
            elif kind in ("toggle_offline", "toggle_error"):
                for b in targets:
                    if kind == "toggle_offline":
                        b.offline = not b.offline
                    else:
                        b.error = not b.error
            elif kind == "auto_activity":
                self.auto_activity = not self.auto_activity
            else:
                raise ValueError(f"Unknown event {kind}")
            self._flush()
            return self.snapshot()

    def _teacher(self, b: SimBoard, kind: str, minutes: Optional[int]) -> None:
        sched = self.timetables[b.classroom_id].state_at(self.now)
        if kind == "wake":
            self._wake(b, "teacher")
            b.last_interaction = self.now
            return
        ov = command_to_override(kind, self.now, sched, self.cfg["general"]["school_close"], minutes)
        b.override = ov or OverrideState()
        b.countdown_since = None
        if kind != "resume" and ov:
            self.db.insert("overrides", {"board_id": b.id, "ts": self.now.timestamp(), "kind": ov.kind,
                                         "until_ts": ov.until.timestamp() if ov.until else None, "source": "demo"})
        if ov and ov.kind != "sleep_now" and b.state != "awake":
            self._wake(b, "teacher")
        self._log("teacher", b, {"command": kind})

    def _make_free(self, b: SimBoard) -> None:
        sched = self.timetables[b.classroom_id].state_at(self.now)
        if sched.phase == "lesson" and sched.period:
            start, end = sched.period["start"], sched.period["end"]
        elif sched.next_lesson_start:
            start = hhmm(minute_of_day(sched.next_lesson_start))
            end = hhmm(minute_of_day(sched.next_lesson_start) + 40)
        else:
            return
        day = (sched.next_lesson_start if sched.phase != "lesson" else self.now).date().isoformat()
        self.db.insert("schedule_overrides", {"classroom_id": b.classroom_id, "date": day, "start": start,
                                              "end": end, "kind": "cancelled", "note": "Boş ders (demo)"})
        self._log("free_period", b, {"start": start})

    def _jump(self, target, require_first=None, limit: int = 12 * 60) -> None:
        """Fast-forward minute by minute until any board's timetable matches ``target``."""
        def match(fn) -> bool:
            return any(fn(self.timetables[b.classroom_id].state_at(self.now)) for b in self.boards)
        steps = 0
        if require_first and not match(require_first):
            while not match(require_first) and steps < limit:
                self._advance_one()
                steps += 1
        while steps < limit:
            self._advance_one()
            steps += 1
            if match(target):
                break

    # ============================================================ read model
    def snapshot(self) -> dict:
        with self.lock:
            boards = []
            for b in self.boards:
                tt = self.timetables.get(b.classroom_id)
                sched = tt.state_at(self.now) if tt and self.now else None
                power = board_power({}, self.cfg)
                if b.offline:
                    status, watts = "offline", None
                elif b.error:
                    status, watts = "error", power["active_w"]
                elif b.state != "awake":
                    status, watts = "sleep", sleep_power({**self.cfg["energy"], **power}, b.state)
                elif b.override.active(self.now):
                    status, watts = "override", power["active_w"]
                elif b.countdown_since:
                    status, watts = "countdown", power["active_w"]
                else:
                    status, watts = "active", power["active_w"]
                boards.append({
                    "id": b.id, "classroom": b.classroom, "classroom_id": b.classroom_id,
                    "device_name": f"ETAP-{b.classroom}", "connection": "offline" if b.offline else "online",
                    "status": status, "power_state": b.state, "watts": watts,
                    "phase": sched.phase if sched else None,
                    "current_period": sched.period if sched else None,
                    "next_lesson": sched.next_lesson_start.isoformat() if sched and sched.next_lesson_start else None,
                    "next_lesson_subject": sched.next_lesson_subject if sched else "",
                    "last_interaction": b.last_interaction.isoformat() if b.last_interaction else None,
                    "sleep_since": b.sleep_since.isoformat() if b.sleep_since else None,
                    "sleep_minutes": round((self.now - b.sleep_since).total_seconds() / 60) if b.sleep_since else 0,
                    "override": {"kind": b.override.kind, "until": b.override.until.isoformat()
                                 if b.override.until else None} if b.override.active(self.now) else None,
                    "media": b.manual_media or (b.media_until is not None and b.media_until > self.now),
                    "decision": b.last_decision,
                    "capabilities": {"display_off": b.caps.display_off, "suspend": b.caps.suspend,
                                     "rtc_wake": b.caps.rtc_wake},
                })
            return {
                "source": "demo", "now": self.now.isoformat() if self.now else None, "running": self.running,
                "speed": self.speed, "auto_activity": self.auto_activity,
                "model": {"active": self.predictor is not None,
                          "version": self.predictor.version if self.predictor else None},
                "boards": boards, "events": list(self.event_log)[:30],
            }
