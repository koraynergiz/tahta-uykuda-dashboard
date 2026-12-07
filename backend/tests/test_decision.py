from datetime import datetime, timedelta

from tahta_uykuda.config import DEFAULTS
from tahta_uykuda.decision import ActivitySnapshot, Capabilities, OverrideState, decide
from tahta_uykuda.schedule import ScheduleState
from tahta_uykuda.timeutil import get_tz

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=get_tz())
POLICY = DEFAULTS["policy"]
FULL = Capabilities(display_off=True, suspend=True, rtc_wake=True)


def sched(phase="break", to_next=30.0):
    return ScheduleState(phase=phase, next_lesson_start=NOW + timedelta(minutes=to_next) if to_next else None,
                         minutes_to_next_lesson=to_next, minutes_into_period=5, minutes_left_in_period=5)


def idle(minutes, **kw):
    return ActivitySnapshot(idle_s=minutes * 60, **kw)


def codes(d):
    return [r["code"] for r in d.reasons]


def test_teacher_override_beats_everything():
    d = decide(NOW, sched("outside", None), idle(120), OverrideState("pause", NOW + timedelta(minutes=30)),
               FULL, POLICY, predict=lambda: 0.0)
    assert d.action == "stay_awake" and d.source == "teacher"


def test_teacher_sleep_now():
    d = decide(NOW, sched("lesson", 30), idle(0), OverrideState("sleep_now", NOW + timedelta(minutes=1)), FULL, POLICY)
    assert d.action == "sleep" and d.source == "teacher"


def test_video_keeps_board_awake_even_without_touch():
    d = decide(NOW, sched("lesson", 60), idle(45, media_playing=True), OverrideState(), FULL, POLICY,
               predict=lambda: 0.01)
    assert d.action == "stay_awake" and "media_playing" in codes(d)


def test_recent_touch_keeps_awake():
    d = decide(NOW, sched("break", 60), idle(1), OverrideState(), FULL, POLICY)
    assert d.action == "stay_awake" and "recent_activity" in codes(d)


def test_lesson_soon_prevents_short_sleep():
    d = decide(NOW, sched("break", 8), idle(30), OverrideState(), FULL, POLICY, predict=lambda: 0.0)
    assert d.action == "stay_awake" and "lesson_soon" in codes(d)


def test_unknown_idle_sensor_never_assumes_empty_room():
    d = decide(NOW, sched("break", 60), ActivitySnapshot(idle_s=None), OverrideState(), FULL, POLICY)
    assert d.action == "stay_awake"


def test_rules_only_uses_countdown_in_school_day():
    d = decide(NOW, sched("free", 60), idle(10), OverrideState(), FULL, POLICY, predict=lambda: None)
    assert d.action == "countdown" and "ml_not_ready" in codes(d)


def test_ml_thresholds():
    low = decide(NOW, sched("free", 120), idle(10), OverrideState(), FULL, POLICY, predict=lambda: 0.05)
    mid = decide(NOW, sched("free", 120), idle(10), OverrideState(), FULL, POLICY, predict=lambda: 0.25)
    high = decide(NOW, sched("free", 120), idle(10), OverrideState(), FULL, POLICY, predict=lambda: 0.8)
    assert (low.action, mid.action, high.action) == ("sleep", "countdown", "stay_awake")
    assert low.mode == "suspend" and low.wake_at == NOW + timedelta(minutes=118)


def test_lesson_time_is_always_uncertain():
    d = decide(NOW, sched("lesson", 120), idle(25), OverrideState(), FULL, POLICY, predict=lambda: 0.01)
    assert d.action == "countdown" and "lesson_time_protect" in codes(d)


def test_no_rtc_means_display_only():
    caps = Capabilities(display_off=True, suspend=True, rtc_wake=False)
    d = decide(NOW, sched("free", 120), idle(10), OverrideState(), caps, POLICY, predict=lambda: 0.01)
    assert d.mode == "display_off" and "no_rtc" in codes(d)


def test_countdown_requires_helper():
    d = decide(NOW, sched("free", 60), idle(10, session_helper=False), OverrideState(), FULL, POLICY,
               predict=lambda: 0.25)
    assert d.action == "stay_awake" and "countdown_needs_helper" in codes(d)


def test_wake_before_lesson():
    d = decide(NOW, sched("break", 2), idle(30), OverrideState(), FULL, POLICY, asleep=True)
    assert d.action == "wake"
    d = decide(NOW, sched("break", 20), idle(30), OverrideState(), FULL, POLICY, asleep=True)
    assert d.action == "keep_sleeping"


def test_recent_user_wake_doubles_patience():
    d = decide(NOW, sched("break", 60), idle(5), OverrideState(), FULL, POLICY, predict=lambda: 0.0,
               minutes_since_user_wake=3)
    assert d.action == "stay_awake"
