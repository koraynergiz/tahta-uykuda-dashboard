"""Teacher Mode commands -> override state.

Teacher commands ALWAYS beat the AI. This file translates a button press
("pause 30 minutes", "keep awake until the end of the lesson" ...) into an
``OverrideState`` that the decision engine understands.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from .decision import OverrideState
from .schedule import ScheduleState
from .timeutil import parse_hhmm

COMMANDS = ("keep_awake", "pause_15", "pause_30", "pause_60", "until_lesson_end", "disable_auto",
            "sleep_now", "resume", "wake")


def command_to_override(kind: str, now: datetime, sched: ScheduleState, school_close: str = "17:30",
                        minutes: Optional[int] = None) -> Optional[OverrideState]:
    """Return the new override, or None when the command clears the override (resume)."""
    if kind not in COMMANDS and kind != "pause":
        raise ValueError(f"Unknown command {kind!r}")
    if kind in ("resume", "wake"):
        return None
    if kind == "keep_awake":
        close = parse_hhmm(school_close)
        until = now.replace(hour=close.hour, minute=close.minute, second=0, microsecond=0)
        if until <= now:
            until = now + timedelta(hours=1)
        return OverrideState("keep_awake", until)
    if kind.startswith("pause"):
        mins = minutes if minutes else int(kind.split("_")[1])
        return OverrideState("pause", now + timedelta(minutes=mins))
    if kind == "until_lesson_end":
        if sched.current_lesson_end:
            return OverrideState("until_lesson_end", sched.current_lesson_end)
        return OverrideState("until_lesson_end", now + timedelta(minutes=40))
    if kind == "disable_auto":
        return OverrideState("disable_auto", None)
    if kind == "sleep_now":
        return OverrideState("sleep_now", now + timedelta(minutes=1))
    return None
