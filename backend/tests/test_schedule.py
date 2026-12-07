from datetime import datetime

import pytest

from tahta_uykuda.schedule import Holiday, Override, Period, Timetable, parse_schedule_csv, standard_turkish_day
from tahta_uykuda.timeutil import get_tz

TZ = get_tz()


def dt(day, hm):
    h, m = map(int, hm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=TZ)   # 2026-12-07 is a Monday


@pytest.fixture
def tt():
    periods = []
    for wd in range(5):
        for s, e, k in standard_turkish_day():
            periods.append(Period(wd, s, e, k, "Matematik" if k == "lesson" else ""))
    return Timetable(periods)


def test_lesson_and_break_detection(tt):
    s = tt.state_at(dt(7, "08:45"))
    assert s.phase == "lesson" and s.minutes_into_period == 15 and s.minutes_left_in_period == 25
    s = tt.state_at(dt(7, "09:12"))           # 09:10-09:20 gap is filled in as a break
    assert s.phase == "break"
    assert s.minutes_to_next_lesson == pytest.approx(8)


def test_lunch_outside_and_weekend(tt):
    assert tt.state_at(dt(7, "12:40")).phase == "lunch"
    assert tt.state_at(dt(7, "07:50")).phase == "outside"
    sat = tt.state_at(dt(12, "10:00"))
    assert sat.phase == "weekend"
    assert sat.next_lesson_start == dt(14, "08:30")   # Monday


def test_holiday_skips_to_next_school_day(tt):
    tt.holidays.append(Holiday("2026-12-08", "2026-12-09", "Tatil"))
    s = tt.state_at(dt(8, "10:00"))
    assert s.phase == "holiday"
    assert s.next_lesson_start == dt(10, "08:30")


def test_override_cancels_lesson(tt):
    tt.overrides.append(Override("2026-12-07", "09:20", "10:00", "cancelled", "Öğretmen izinli"))
    assert tt.state_at(dt(7, "09:30")).phase == "free"
    assert tt.state_at(dt(7, "10:15")).phase == "lesson"


def test_csv_import_turkish_headers():
    text = "sınıf,gün,başlangıç,bitiş,tür,ders\n9-A,Pazartesi,08:30,09:10,ders,Matematik\n9-A,Salı,12:10,12:55,öğle arası,\n"
    rows = parse_schedule_csv(text)
    assert rows[0]["weekday"] == 0 and rows[0]["kind"] == "lesson" and rows[0]["classroom"] == "9-A"
    assert rows[1]["weekday"] == 1 and rows[1]["kind"] == "lunch"


def test_csv_import_reports_line_number():
    with pytest.raises(ValueError, match="Line 3"):
        parse_schedule_csv("classroom,weekday,start,end\n9-A,Monday,08:30,09:10\n9-A,Funday,08:30,09:10\n")


def test_period_validation():
    with pytest.raises(ValueError):
        Period(0, "10:00", "09:00").validate()


def test_shipped_sample_schedule_parses():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "data" / "sample" / "schedule_example.csv").read_text(encoding="utf-8")
    rows = parse_schedule_csv(text)
    assert len(rows) == 17 and {r["kind"] for r in rows} == {"lesson", "free", "lunch"}
