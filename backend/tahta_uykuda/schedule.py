"""Timetable logic: "what is happening in this classroom right now?"

Beginner note
-------------
A *period* is one block in the weekly timetable (a lesson, lunch, or a
free period). Breaks do not need to be typed in: any gap between two
periods during the school day is automatically treated as a break.

``Timetable.state_at(dt)`` answers the most important question of the
whole project: is it lesson time, break time, lunch, a free period,
outside school hours, a weekend or a holiday – and when does the next
lesson start?
"""
from __future__ import annotations

import csv
import io
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Iterable, Optional

from .timeutil import hhmm, minute_of_day, minutes_of, parse_hhmm

KINDS = ("lesson", "lunch", "free", "break")
PHASES = ("lesson", "break", "lunch", "free", "outside", "weekend", "holiday")

WEEKDAY_NAMES = {
    # Turkish and English names, plus 1-7 numbering (1 = Monday)
    "pazartesi": 0, "salı": 1, "sali": 1, "çarşamba": 2, "carsamba": 2, "perşembe": 3,
    "persembe": 3, "cuma": 4, "cumartesi": 5, "pazar": 6,
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4,
    "saturday": 5, "sunday": 6,
    "1": 0, "2": 1, "3": 2, "4": 3, "5": 4, "6": 5, "7": 6,
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
    "pzt": 0, "sal": 1, "çar": 2, "car": 2, "per": 3, "cum": 4, "cmt": 5, "paz": 6,
}


@dataclass
class Period:
    weekday: int          # 0 = Monday ... 6 = Sunday
    start: str            # "08:30"
    end: str              # "09:10"
    kind: str = "lesson"  # lesson | lunch | free | break
    subject: str = ""
    id: Optional[int] = None

    @property
    def start_min(self) -> int:
        return minutes_of(parse_hhmm(self.start))

    @property
    def end_min(self) -> int:
        return minutes_of(parse_hhmm(self.end))

    def validate(self) -> None:
        if not 0 <= int(self.weekday) <= 6:
            raise ValueError("weekday must be 0..6")
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if self.end_min <= self.start_min:
            raise ValueError("end must be after start")


@dataclass
class Override:
    """A temporary change for one date, e.g. a cancelled lesson or an extra lesson."""
    date: str             # "2026-12-07"
    start: str
    end: str
    kind: str = "free"    # lesson | free | lunch | break | cancelled
    note: str = ""
    id: Optional[int] = None


@dataclass
class Holiday:
    start_date: str
    end_date: str
    name: str = ""
    id: Optional[int] = None

    def contains(self, d: date) -> bool:
        return date.fromisoformat(self.start_date) <= d <= date.fromisoformat(self.end_date)


@dataclass
class ScheduleState:
    phase: str                         # see PHASES
    period: Optional[dict] = None      # the current block (lesson/lunch/free/break)
    next_lesson_start: Optional[datetime] = None
    next_lesson_subject: str = ""
    minutes_to_next_lesson: Optional[float] = None
    minutes_into_period: float = 0.0
    minutes_left_in_period: float = 0.0
    school_day: bool = True
    current_lesson_end: Optional[datetime] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["next_lesson_start"] = self.next_lesson_start.isoformat() if self.next_lesson_start else None
        d["current_lesson_end"] = self.current_lesson_end.isoformat() if self.current_lesson_end else None
        return d


@dataclass
class Timetable:
    periods: list[Period] = field(default_factory=list)
    holidays: list[Holiday] = field(default_factory=list)
    overrides: list[Override] = field(default_factory=list)
    school_open: str = "07:30"
    school_close: str = "17:30"
    _cache: dict = field(default_factory=dict, repr=False, compare=False)

    # ------------------------------------------------------------------ helpers
    def is_holiday(self, d: date) -> bool:
        return any(h.contains(d) for h in self.holidays)

    def day_blocks(self, d: date) -> list[dict]:
        """All blocks for one date, with temporary overrides applied and breaks filled in."""
        if d in self._cache:
            return self._cache[d]
        self._cache[d] = blocks = self._compute_day_blocks(d)
        return blocks

    def _compute_day_blocks(self, d: date) -> list[dict]:
        if self.is_holiday(d):
            return []
        blocks = [
            {"start": p.start_min, "end": p.end_min, "kind": p.kind, "subject": p.subject}
            for p in self.periods if int(p.weekday) == d.weekday()
        ]
        for ov in self.overrides:
            if ov.date != d.isoformat():
                continue
            s, e = minutes_of(parse_hhmm(ov.start)), minutes_of(parse_hhmm(ov.end))
            new_blocks = []
            for b in blocks:  # cut regular blocks that overlap the override
                if b["end"] <= s or b["start"] >= e:
                    new_blocks.append(b)
                    continue
                if b["start"] < s:
                    new_blocks.append({**b, "end": s})
                if b["end"] > e:
                    new_blocks.append({**b, "start": e})
            kind = "free" if ov.kind == "cancelled" else ov.kind
            new_blocks.append({"start": s, "end": e, "kind": kind, "subject": ov.note, "override": True})
            blocks = new_blocks
        blocks.sort(key=lambda b: b["start"])
        # Fill gaps between the first and last block with automatic breaks.
        filled: list[dict] = []
        for b in blocks:
            if filled and b["start"] > filled[-1]["end"]:
                filled.append({"start": filled[-1]["end"], "end": b["start"], "kind": "break", "subject": ""})
            filled.append(b)
        return filled

    def lessons_on(self, d: date) -> list[dict]:
        return [b for b in self.day_blocks(d) if b["kind"] == "lesson"]

    def next_lesson_after(self, dt: datetime, max_days: int = 21) -> tuple[Optional[datetime], str]:
        minute = minute_of_day(dt)
        for offset in range(max_days + 1):
            d = (dt + timedelta(days=offset)).date()
            for b in self.lessons_on(d):
                if offset == 0 and b["start"] <= minute:
                    continue
                start = datetime(d.year, d.month, d.day, tzinfo=dt.tzinfo) + timedelta(minutes=b["start"])
                return start, b.get("subject", "")
        return None, ""

    # -------------------------------------------------------------- main query
    def state_at(self, dt: datetime) -> ScheduleState:
        d = dt.date()
        minute = minute_of_day(dt)
        nxt, nxt_subject = self.next_lesson_after(dt)
        to_next = (nxt - dt).total_seconds() / 60.0 if nxt else None
        base = dict(next_lesson_start=nxt, next_lesson_subject=nxt_subject, minutes_to_next_lesson=to_next)

        if self.is_holiday(d):
            return ScheduleState(phase="holiday", school_day=False, **base)
        blocks = self.day_blocks(d)
        if not blocks:
            phase = "weekend" if d.weekday() >= 5 else "holiday"
            return ScheduleState(phase=phase, school_day=False, **base)
        for b in blocks:
            if b["start"] <= minute < b["end"]:
                end_dt = datetime(d.year, d.month, d.day, tzinfo=dt.tzinfo) + timedelta(minutes=b["end"])
                return ScheduleState(
                    phase=b["kind"],
                    period={"start": hhmm(b["start"]), "end": hhmm(b["end"]), "kind": b["kind"],
                            "subject": b.get("subject", "")},
                    minutes_into_period=minute - b["start"],
                    minutes_left_in_period=b["end"] - minute,
                    current_lesson_end=end_dt if b["kind"] == "lesson" else None,
                    **base,
                )
        return ScheduleState(phase="outside", **base)

    def school_hours_contains(self, dt: datetime) -> bool:
        m = minute_of_day(dt)
        return minutes_of(parse_hhmm(self.school_open)) <= m < minutes_of(parse_hhmm(self.school_close))


# ---------------------------------------------------------------- CSV import
def parse_weekday(value: str) -> int:
    key = str(value).strip().lower()
    if key not in WEEKDAY_NAMES:
        raise ValueError(f"Unknown weekday: {value!r}")
    return WEEKDAY_NAMES[key]


def parse_schedule_csv(text: str) -> list[dict]:
    """Parse a timetable CSV.

    Expected header (Turkish or English column names are accepted)::

        classroom,weekday,start,end,kind,subject
        9-A,Pazartesi,08:30,09:10,lesson,Matematik

    Returns a list of dictionaries; raises ValueError with the line number on errors.
    """
    aliases = {
        "sinif": "classroom", "sınıf": "classroom", "classroom": "classroom", "class": "classroom",
        "gun": "weekday", "gün": "weekday", "weekday": "weekday", "day": "weekday",
        "baslangic": "start", "başlangıç": "start", "start": "start",
        "bitis": "end", "bitiş": "end", "end": "end",
        "tur": "kind", "tür": "kind", "kind": "kind", "type": "kind",
        "ders": "subject", "subject": "subject",
    }
    kind_alias = {"ders": "lesson", "öğle arası": "lunch", "ogle arasi": "lunch", "öğle": "lunch",
                  "boş": "free", "bos": "free", "teneffüs": "break", "teneffus": "break"}
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames:
        raise ValueError("CSV is empty")
    mapping = {name: aliases.get(name.strip().lower(), name.strip().lower()) for name in reader.fieldnames}
    rows = []
    for line_no, raw in enumerate(reader, start=2):
        row = {mapping[k]: (v or "").strip() for k, v in raw.items() if k is not None}
        try:
            kind = row.get("kind") or "lesson"
            kind = kind_alias.get(kind.lower(), kind.lower())
            p = Period(weekday=parse_weekday(row["weekday"]), start=row["start"], end=row["end"],
                       kind=kind, subject=row.get("subject", ""))
            p.validate()
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Line {line_no}: {exc}") from exc
        rows.append({"classroom": row.get("classroom", ""), **asdict(p)})
    return rows


def standard_turkish_day(start: str = "08:30", lesson_min: int = 40, break_min: int = 10,
                         lessons_before_lunch: int = 5, lunch_min: int = 45,
                         lessons_after_lunch: int = 3) -> list[tuple[str, str, str]]:
    """Generate a typical Turkish high-school day (used for demo data and as a template)."""
    out: list[tuple[str, str, str]] = []
    t = minutes_of(parse_hhmm(start))
    for i in range(lessons_before_lunch):
        out.append((hhmm(t), hhmm(t + lesson_min), "lesson"))
        t += lesson_min + (break_min if i < lessons_before_lunch - 1 else 0)
    out.append((hhmm(t), hhmm(t + lunch_min), "lunch"))
    t += lunch_min
    for i in range(lessons_after_lunch):
        out.append((hhmm(t), hhmm(t + lesson_min), "lesson"))
        t += lesson_min + break_min
    return out


def periods_from_rows(rows: Iterable[dict]) -> list[Period]:
    return [Period(weekday=int(r["weekday"]), start=r["start"], end=r["end"], kind=r.get("kind", "lesson"),
                   subject=r.get("subject", "") or "", id=r.get("id")) for r in rows]
