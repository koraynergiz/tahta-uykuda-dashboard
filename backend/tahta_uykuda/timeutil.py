"""Small date/time helpers (all times are timezone-aware)."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone, tzinfo

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

_TZ_CACHE: dict[str, tzinfo] = {}


def get_tz(name: str = "Europe/Istanbul") -> tzinfo:
    if name not in _TZ_CACHE:
        try:
            _TZ_CACHE[name] = ZoneInfo(name) if ZoneInfo else timezone(timedelta(hours=3))
        except Exception:  # tz database missing -> Turkey is UTC+3 all year
            _TZ_CACHE[name] = timezone(timedelta(hours=3))
    return _TZ_CACHE[name]


def now(tz: str = "Europe/Istanbul") -> datetime:
    return datetime.now(get_tz(tz))


def parse_hhmm(value: str) -> time:
    value = value.strip()
    hour, minute = value.split(":")[:2]
    return time(int(hour), int(minute))


def minutes_of(t: time) -> int:
    return t.hour * 60 + t.minute


def hhmm(minutes: int) -> str:
    minutes = int(minutes) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def minute_of_day(dt: datetime) -> float:
    return dt.hour * 60 + dt.minute + dt.second / 60.0


def to_ts(dt: datetime) -> float:
    return dt.timestamp()


def from_ts(ts: float, tz: str = "Europe/Istanbul") -> datetime:
    return datetime.fromtimestamp(ts, get_tz(tz))
