"""The decision engine: should this smartboard sleep, stay awake or wake up?

Beginner note
-------------
This is the "brain" of Tahta Uykuda. It combines three things:

1. **Safety rules** that can never be broken (teacher override, video
   playing, recent touch, lesson starting soon ...).
2. **The timetable** (lesson / break / lunch / free period / after school).
3. **The machine-learning prediction** – the probability that someone
   will use the board in the next few minutes. This is only used when a
   trained model exists AND passed its quality check; otherwise simple
   rules are used.

The rules are checked from top to bottom. The first rule that says
"stay awake" wins – this is why teachers always have the last word.

The function is *pure*: it does not touch the hardware. That makes it easy
to test and lets the simulation and the real agent share the same brain.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Optional

from .schedule import ScheduleState

SCHOOL_DAY_PHASES = ("lesson", "break", "lunch", "free")


@dataclass
class ActivitySnapshot:
    idle_s: Optional[float]           # seconds since last touch/keyboard/mouse; None = sensor unavailable
    events_5: int = 0                 # number of interaction bursts in the last 5 min (counts only!)
    events_15: int = 0
    media_playing: bool = False
    presentation: bool = False
    inhibitors: list[str] = field(default_factory=list)
    session_helper: bool = True       # can we show a countdown on screen?


@dataclass
class OverrideState:
    kind: Optional[str] = None        # keep_awake | pause | until_lesson_end | disable_auto | sleep_now
    until: Optional[datetime] = None

    def active(self, now: datetime) -> bool:
        if not self.kind:
            return False
        return self.until is None or now < self.until


@dataclass
class Capabilities:
    display_off: bool = True
    suspend: bool = False
    rtc_wake: bool = False


@dataclass
class Decision:
    action: str                        # stay_awake | countdown | sleep | keep_sleeping | wake
    mode: Optional[str] = None         # display_off | suspend
    confidence: float = 0.5
    probability: Optional[float] = None
    reasons: list[dict] = field(default_factory=list)
    wake_at: Optional[datetime] = None
    source: str = "rules"              # rules | ml+rules | teacher

    def to_dict(self) -> dict:
        d = asdict(self)
        d["wake_at"] = self.wake_at.isoformat() if self.wake_at else None
        return d


def _r(code: str, **params) -> dict:
    return {"code": code, "params": params}


def _required_idle_min(phase: str, policy: dict) -> float:
    if phase == "lesson":
        return float(policy["min_idle_lesson_min"])
    if phase in ("break", "lunch", "free"):
        return float(policy["min_idle_break_min"])
    return float(policy["min_idle_outside_min"])


def decide(
    now: datetime,
    sched: ScheduleState,
    activity: ActivitySnapshot,
    override: OverrideState,
    caps: Capabilities,
    policy: dict,
    predict: Optional[Callable[[], Optional[float]]] = None,
    asleep: bool = False,
    slot_rate: Optional[float] = None,
    minutes_since_user_wake: Optional[float] = None,
    require_rtc_for_suspend: bool = True,
    require_helper_for_countdown: bool = True,
) -> Decision:
    """Return the decision for this moment. See the module docstring."""
    lead = float(policy["wake_lead_min"])
    to_next = sched.minutes_to_next_lesson
    wake_at = sched.next_lesson_start - timedelta(minutes=lead) if sched.next_lesson_start else None
    override_on = override.active(now)

    # ------------------------------------------------------------ already asleep
    if asleep:
        if override_on and override.kind != "sleep_now":
            return Decision("wake", confidence=1.0, source="teacher",
                            reasons=[_r("teacher_override", until=_fmt(override.until))])
        if to_next is not None and to_next <= lead:
            return Decision("wake", confidence=1.0, reasons=[_r("wake_for_lesson", minutes=round(to_next))])
        if activity.idle_s is not None and activity.idle_s < 30:
            return Decision("wake", confidence=1.0, reasons=[_r("recent_activity", idle=0)])
        return Decision("keep_sleeping", confidence=0.9, wake_at=wake_at, reasons=[_r(f"phase_{sched.phase}")])

    # --------------------------------------------------- 1. teacher has priority
    if override_on and override.kind == "sleep_now":
        mode, mode_reasons = _choose_mode(to_next, lead, caps, policy, require_rtc_for_suspend)
        return Decision("sleep", mode=mode or "display_off", confidence=1.0, source="teacher",
                        wake_at=wake_at, reasons=[_r("teacher_sleep"), *mode_reasons])
    if override_on:
        code = "auto_disabled" if override.kind == "disable_auto" else "teacher_override"
        return Decision("stay_awake", confidence=1.0, source="teacher",
                        reasons=[_r(code, until=_fmt(override.until))])

    # -------------------------------------------- 2. protect running lessons
    if activity.media_playing:
        return Decision("stay_awake", confidence=0.99, reasons=[_r("media_playing")])
    if activity.presentation:
        return Decision("stay_awake", confidence=0.97, reasons=[_r("presentation")])
    if activity.inhibitors:
        return Decision("stay_awake", confidence=0.95,
                        reasons=[_r("inhibitor", who=", ".join(activity.inhibitors[:3]))])

    # ------------------------------------------------- 3. recent interaction
    phase = sched.phase
    if activity.idle_s is None:
        # Unknown sensor: never assume the room is empty during the school day.
        idle_min = 0.0 if phase in SCHOOL_DAY_PHASES else float(policy["min_idle_outside_min"])
    else:
        idle_min = activity.idle_s / 60.0
    required = _required_idle_min(phase, policy)
    if minutes_since_user_wake is not None and minutes_since_user_wake < 15:
        required *= 2  # someone just woke it up: be twice as patient (fewer sleep/wake cycles)
    if idle_min < required:
        return Decision("stay_awake", confidence=0.9, reasons=[_r("recent_activity", idle=round(idle_min, 1))])

    # ------------------------------------------------ 4. lesson starting soon
    if to_next is not None and (to_next - lead) < float(policy["min_sleep_window_min"]):
        return Decision("stay_awake", confidence=0.9, reasons=[_r("lesson_soon", minutes=round(to_next))])

    # ------------------------------------------------ 5. unusual activity
    if slot_rate is not None and slot_rate < 0.05 and activity.events_15 >= 3:
        return Decision("stay_awake", confidence=0.7, reasons=[_r("unusual_activity")])

    reasons = [_r(f"phase_{phase}"), _r("idle_long", idle=round(idle_min))]

    # ------------------------------------------------ 6. machine learning
    p = predict() if predict else None
    horizon = policy.get("prediction_horizon_min", 10)
    if p is None:
        reasons.append(_r("ml_not_ready"))
        if phase in SCHOOL_DAY_PHASES or (phase == "outside" and to_next is not None and to_next < 180):
            action, confidence = "countdown", 0.6
        else:
            action, confidence = "sleep", 0.8
        source = "rules"
    else:
        pct = round(p * 100)
        source = "ml+rules"
        if p >= float(policy["p_uncertain_threshold"]):
            return Decision("stay_awake", probability=p, confidence=p, source=source,
                            reasons=[*reasons, _r("ml_high", p=pct)])
        if p >= float(policy["p_sleep_threshold"]):
            action = "countdown"
            reasons.append(_r("ml_uncertain", p=pct))
        else:
            action = "sleep"
            reasons.append(_r("ml_low", p=pct, horizon=horizon))
        confidence = 1.0 - p

    if phase == "lesson":  # lesson time is always treated as uncertain
        action = "countdown"
        reasons.append(_r("lesson_time_protect"))

    mode, mode_reasons = _choose_mode(to_next, lead, caps, policy, require_rtc_for_suspend)
    if mode is None:
        return Decision("stay_awake", probability=p, confidence=0.5, source=source, reasons=reasons + mode_reasons)
    if action == "countdown" and require_helper_for_countdown and not activity.session_helper:
        return Decision("stay_awake", probability=p, confidence=0.5, source=source,
                        reasons=reasons + [_r("countdown_needs_helper")])
    return Decision(action, mode=mode, probability=p, confidence=round(confidence, 3), source=source,
                    wake_at=wake_at, reasons=reasons + mode_reasons)


def _choose_mode(to_next: Optional[float], lead: float, caps: Capabilities, policy: dict,
                 require_rtc: bool) -> tuple[Optional[str], list[dict]]:
    gap = (to_next - lead) if to_next is not None else float("inf")
    if gap >= float(policy["suspend_min_gap_min"]) and caps.suspend:
        if caps.rtc_wake or not require_rtc:
            shown = "∞" if gap == float("inf") else round(gap)
            return "suspend", [_r("suspend_long_gap", minutes=shown)]
        if caps.display_off:
            return "display_off", [_r("no_rtc")]
    if caps.display_off:
        return "display_off", [_r("display_only")]
    if caps.suspend and (caps.rtc_wake or not require_rtc):
        return "suspend", []
    return None, []


def _fmt(dt: Optional[datetime]) -> str:
    return dt.strftime("%H:%M") if dt else "—"
