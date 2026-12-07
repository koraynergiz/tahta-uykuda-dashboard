"""Reports for the pilot experiment (daily / weekly / monthly, CSV and PDF).

Beginner note – how to run a fair experiment
---------------------------------------------
1. **Baseline** (e.g. 2 weeks): install the agent in ``observe`` mode. It
   records data but never sleeps the board. Every day, read the wattmeter
   connected to the board's socket and enter the kWh value as phase
   ``baseline``.
2. **After** (e.g. 2 weeks): switch to ``display_only`` or ``full`` mode and
   keep entering the daily wattmeter readings as phase ``after``.
3. Compare *similar days*: Monday with Monday, a day with 8 lessons with a
   day with 8 lessons. We do this by dividing kWh by the number of lesson
   hours (``kWh per lesson hour``) and by grouping by weekday.

Only numbers in the ``measured`` section come from a real meter. Everything
else is an estimate (sleep time × nominal power) or demo data.
"""
from __future__ import annotations

import csv
import io
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd

from . import SLOGAN_EN, SLOGAN_TR, __version__
from .analytics import saved_kwh_between
from .db import Database
from .store import frame


def period_bounds(period: str, ref: date) -> tuple[date, date]:
    if period == "day":
        return ref, ref
    if period == "week":
        start = ref - timedelta(days=ref.weekday())
        return start, start + timedelta(days=6)
    if period == "month":
        start = ref.replace(day=1)
        nxt = (start + timedelta(days=32)).replace(day=1)
        return start, nxt - timedelta(days=1)
    raise ValueError("period must be day, week or month")


def measured_comparison(db: Database, start: Optional[date] = None, end: Optional[date] = None,
                        board_id: Optional[str] = None) -> dict:
    sql, params = "SELECT * FROM measurements WHERE 1=1", []
    if start:
        sql += " AND date>=?"
        params.append(start.isoformat())
    if end:
        sql += " AND date<=?"
        params.append(end.isoformat())
    if board_id:
        sql += " AND board_id=?"
        params.append(board_id)
    df = frame(db, sql, tuple(params))
    out: dict = {"label": "measured", "n_baseline": 0, "n_after": 0, "available": False}
    if df.empty:
        return out
    df["weekday"] = pd.to_datetime(df["date"]).map(lambda d: d.weekday())
    df["kwh_per_lesson_hour"] = df["kwh"] / df["lesson_hours"].where(df["lesson_hours"] > 0)
    base, after = df[df["phase"] == "baseline"], df[df["phase"] == "after"]
    out.update({"n_baseline": int(len(base)), "n_after": int(len(after))})
    if base.empty or after.empty:
        return out
    b_avg, a_avg = float(base["kwh"].mean()), float(after["kwh"].mean())
    out.update({
        "available": True,
        "baseline_avg_kwh_per_day": b_avg, "after_avg_kwh_per_day": a_avg,
        "savings_percent": (b_avg - a_avg) / b_avg * 100 if b_avg else None,
        "baseline_std": float(base["kwh"].std(ddof=1)) if len(base) > 1 else None,
        "after_std": float(after["kwh"].std(ddof=1)) if len(after) > 1 else None,
    })
    nb, na = base["kwh_per_lesson_hour"].dropna(), after["kwh_per_lesson_hour"].dropna()
    if len(nb) and len(na):
        out["normalized"] = {"baseline_kwh_per_lesson_hour": float(nb.mean()),
                             "after_kwh_per_lesson_hour": float(na.mean()),
                             "savings_percent": (nb.mean() - na.mean()) / nb.mean() * 100 if nb.mean() else None}
    by_wd = []
    for wd in range(7):
        b, a = base[base["weekday"] == wd]["kwh"], after[after["weekday"] == wd]["kwh"]
        if len(b) and len(a):
            by_wd.append({"weekday": wd, "baseline": float(b.mean()), "after": float(a.mean()),
                          "savings_percent": (b.mean() - a.mean()) / b.mean() * 100 if b.mean() else None,
                          "n_baseline": int(len(b)), "n_after": int(len(a))})
    out["similar_days"] = by_wd
    return out


def build_report(db: Database, cfg: dict, source: str, period: str, ref: date, tz) -> dict:
    start, end = period_bounds(period, ref)
    t0 = datetime(start.year, start.month, start.day, tzinfo=tz).timestamp()
    t1 = datetime(end.year, end.month, end.day, tzinfo=tz).timestamp() + 86400
    energy = cfg["energy"]
    kwh, hours = saved_kwh_between(db, source, t0, min(t1, time.time() if source == "real" else t1), energy)
    sleeps = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=? AND start_ts>=? AND start_ts<?",
                       (source, t0, t1), 0)
    interrupted = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=? AND start_ts>=? AND start_ts<? AND "
                            "interrupted=1", (source, t0, t1), 0)
    feedback = db.scalar("SELECT COUNT(*) FROM feedback WHERE source=? AND ts>=? AND ts<?", (source, t0, t1), 0)
    overrides = db.scalar("SELECT COUNT(*) FROM overrides WHERE source=? AND ts>=? AND ts<?", (source, t0, t1), 0)
    awake_min = db.scalar("SELECT COUNT(*) FROM samples WHERE source=? AND ts>=? AND ts<? AND state='awake'",
                          (source, t0, t1), 0)
    used_kwh = awake_min * energy["active_w"] / 60000.0
    est_pct = kwh / (kwh + used_kwh) * 100 if (kwh + used_kwh) else None
    days = []
    d = start
    while d <= end:
        a = datetime(d.year, d.month, d.day, tzinfo=tz).timestamp()
        dk, dh = saved_kwh_between(db, source, a, a + 86400, energy)
        n = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=? AND start_ts>=? AND start_ts<?",
                      (source, a, a + 86400), 0)
        w = db.scalar("SELECT COUNT(*) FROM power_events WHERE source=? AND start_ts>=? AND start_ts<? AND "
                      "interrupted=1", (source, a, a + 86400), 0)
        days.append({"date": d.isoformat(), "saved_kwh": round(dk, 3), "sleep_hours": round(dh, 2), "sleeps": n,
                     "interrupted": w, "money": round(dk * energy["price_per_kwh"], 2),
                     "co2_kg": round(dk * energy["co2_kg_per_kwh"], 3)})
        d += timedelta(days=1)
    wrong = db.query("SELECT p.board_id, p.start_ts, p.end_ts, p.mode, p.woke_by FROM power_events p WHERE "
                     "p.source=? AND p.start_ts>=? AND p.start_ts<? AND p.interrupted=1 ORDER BY p.start_ts",
                     (source, t0, t1))
    model = db.one("SELECT report_json FROM model_runs WHERE source=? AND is_active=1 ORDER BY ts DESC LIMIT 1",
                   (source,))
    import json
    return {
        "app_version": __version__, "generated_at": datetime.now(tz).isoformat(), "source": source,
        "data_label": "demo" if source == "demo" else "estimated",
        "period": period, "start": start.isoformat(), "end": end.isoformat(),
        "estimated": {"saved_kwh": kwh, "sleep_hours": hours, "money": kwh * energy["price_per_kwh"],
                      "co2_kg": kwh * energy["co2_kg_per_kwh"], "savings_percent": est_pct,
                      "awake_kwh": used_kwh, "currency": energy["currency"]},
        "measured": measured_comparison(db, start, end) if source == "real" else {"available": False,
                                                                                  "label": "measured"},
        "ai": {"sleeps": sleeps, "interrupted": interrupted, "teacher_reports": feedback,
               "teacher_overrides": overrides,
               "correct_rate": (1 - interrupted / sleeps) if sleeps else None,
               "model_metrics": json.loads(model["report_json"]).get("metrics") if model else None},
        "days": days, "incorrect_sleeps": wrong,
        "factors": {k: energy[k] for k in ("active_w", "display_off_w", "suspend_w", "price_per_kwh",
                                           "co2_kg_per_kwh")},
    }


def report_csv(report: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Tahta Uykuda report", report["period"], report["start"], report["end"],
                f"source={report['source']}", f"label={report['data_label']}"])
    w.writerow([])
    w.writerow(["date", "saved_kwh_estimated", "sleep_hours", "sleeps", "interrupted_sleeps", "money", "co2_kg"])
    for d in report["days"]:
        w.writerow([d["date"], d["saved_kwh"], d["sleep_hours"], d["sleeps"], d["interrupted"], d["money"],
                    d["co2_kg"]])
    w.writerow([])
    m = report["measured"]
    w.writerow(["measured (wattmeter)", "available" if m.get("available") else "not available"])
    if m.get("available"):
        w.writerow(["baseline_avg_kwh_per_day", m["baseline_avg_kwh_per_day"]])
        w.writerow(["after_avg_kwh_per_day", m["after_avg_kwh_per_day"]])
        w.writerow(["savings_percent", m["savings_percent"]])
    w.writerow([])
    w.writerow(["incorrect sleeps", "board_id", "start", "end", "mode", "woke_by"])
    for r in report["incorrect_sleeps"]:
        w.writerow(["", r["board_id"], datetime.fromtimestamp(r["start_ts"]).isoformat(),
                    datetime.fromtimestamp(r["end_ts"]).isoformat() if r["end_ts"] else "", r["mode"], r["woke_by"]])
    return buf.getvalue()


# ---------------------------------------------------------------- PDF
_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",          # Pardus / Debian
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",     # macOS
    "/Library/Fonts/Arial Unicode.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
_TR_ASCII = str.maketrans("ğĞşŞıİçÇöÖüÜ", "gGsSiIcCoOuU")


def report_pdf(report: dict, lang: str = "tr") -> bytes:
    from fpdf import FPDF

    font_path = next((p for p in _FONT_CANDIDATES if Path(p).is_file()), None)
    pdf = FPDF()
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()
    if font_path:
        pdf.add_font("U", "", font_path)
        family = "U"
    else:
        family = "Helvetica"

    def txt(s: str) -> str:
        return s if font_path else s.translate(_TR_ASCII).encode("latin-1", "replace").decode("latin-1")

    tr = lang == "tr"

    def line(text: str, size: int = 10, h: float = 6, color=(15, 23, 42)) -> None:
        pdf.set_font(family, size=size)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, h, txt(text), new_x="LMARGIN", new_y="NEXT")

    pdf.set_fill_color(11, 31, 58)
    pdf.rect(0, 0, 210, 28, "F")
    pdf.set_xy(10, 7)
    pdf.set_font(family, size=18)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 8, txt("Tahta Uykuda"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(family, size=9)
    pdf.set_text_color(94, 234, 212)
    pdf.cell(0, 6, txt(SLOGAN_TR if tr else SLOGAN_EN), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    titles = {"day": ("Günlük rapor", "Daily report"), "week": ("Haftalık rapor", "Weekly report"),
              "month": ("Aylık rapor", "Monthly report")}
    line(f"{titles[report['period']][0 if tr else 1]}: {report['start']} – {report['end']}", 14, 8)
    label = {"demo": ("DEMO VERİSİ – simülasyon, gerçek ölçüm değildir", "DEMO DATA – simulation, not a real measurement"),
             "estimated": ("TAHMİNİ – uyku süresi × nominal güç", "ESTIMATED – sleep time × nominal power")}
    line(label[report["data_label"]][0 if tr else 1], 10, 6, (194, 65, 12))
    pdf.ln(2)

    e = report["estimated"]
    cur = e["currency"]
    rows = [
        ("Tasarruf edilen enerji (tahmini)" if tr else "Energy saved (estimated)", f"{e['saved_kwh']:.2f} kWh"),
        ("Uyku süresi" if tr else "Sleep time", f"{e['sleep_hours']:.1f} h"),
        ("Mali tasarruf (tahmini)" if tr else "Money saved (estimated)", f"{e['money']:.2f} {cur}"),
        ("Önlenen CO2 (tahmini)" if tr else "CO2 avoided (estimated)", f"{e['co2_kg']:.2f} kg"),
        ("Tasarruf oranı (tahmini)" if tr else "Savings share (estimated)",
         f"%{e['savings_percent']:.1f}" if e["savings_percent"] is not None else "—"),
    ]
    a = report["ai"]
    rows += [
        ("Uyku kararı sayısı" if tr else "Sleep decisions", str(a["sleeps"])),
        ("Hatalı olabilecek uyku (3 dk içinde uyandırıldı)" if tr else "Possibly wrong sleeps (woken < 3 min)",
         str(a["interrupted"])),
        ("Öğretmen hata bildirimi" if tr else "Teacher error reports", str(a["teacher_reports"])),
        ("Öğretmen müdahalesi" if tr else "Teacher overrides", str(a["teacher_overrides"])),
    ]
    for k, v in rows:
        pdf.set_font(family, size=10)
        pdf.set_text_color(51, 65, 85)
        pdf.cell(120, 7, txt(k), border="B")
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 7, txt(v), border="B", new_x="LMARGIN", new_y="NEXT", align="R")
    pdf.ln(4)

    m = report["measured"]
    line("Wattmetre ölçümleri (gerçek)" if tr else "Wattmeter measurements (real)", 12, 7)
    if m.get("available"):
        line((f"Önce: {m['baseline_avg_kwh_per_day']:.3f} kWh/gün (n={m['n_baseline']})  •  "
              f"Sonra: {m['after_avg_kwh_per_day']:.3f} kWh/gün (n={m['n_after']})  •  "
              f"Tasarruf: %{m['savings_percent']:.1f}") if tr else
             (f"Before: {m['baseline_avg_kwh_per_day']:.3f} kWh/day (n={m['n_baseline']})  •  "
              f"After: {m['after_avg_kwh_per_day']:.3f} kWh/day (n={m['n_after']})  •  "
              f"Savings: {m['savings_percent']:.1f}%"))
    else:
        line("Bu dönem için hem 'önce' hem 'sonra' ölçümü yok." if tr else
             "No baseline AND after measurements for this period.", 10, 6, (100, 116, 139))
    pdf.ln(3)

    line("Günlük döküm" if tr else "Daily breakdown", 12, 7)
    pdf.set_font(family, size=9)
    headers = ["Tarih" if tr else "Date", "kWh", "Uyku sa" if tr else "Sleep h", "Uyku" if tr else "Sleeps",
               "Hatalı?" if tr else "Wrong?", cur]
    widths = [40, 30, 30, 25, 25, 30]
    pdf.set_fill_color(236, 253, 245)
    for h, wdt in zip(headers, widths):
        pdf.cell(wdt, 7, txt(h), border=1, fill=True, align="C")
    pdf.ln()
    for d in report["days"]:
        for v, wdt in zip([d["date"], f"{d['saved_kwh']:.2f}", f"{d['sleep_hours']:.1f}", str(d["sleeps"]),
                           str(d["interrupted"]), f"{d['money']:.2f}"], widths):
            pdf.cell(wdt, 6, txt(v), border=1, align="C")
        pdf.ln()
    pdf.ln(4)
    f = report["factors"]
    line(("Varsayımlar: aktif {active_w} W, ekran kapalı {display_off_w} W, askıda {suspend_w} W, "
          "{price_per_kwh} {cur}/kWh, {co2_kg_per_kwh} kg CO2/kWh. Wattmetre ile doğrulayın.") .format(cur=cur, **f)
         if tr else
         ("Assumptions: active {active_w} W, display off {display_off_w} W, suspended {suspend_w} W, "
          "{price_per_kwh} {cur}/kWh, {co2_kg_per_kwh} kg CO2/kWh. Verify with a wattmeter.").format(cur=cur, **f),
         8, 5, (100, 116, 139))
    line(f"Tahta Uykuda v{report['app_version']} • {report['generated_at'][:16]}", 8, 5, (100, 116, 139))
    return bytes(pdf.output())


# --------------------------------------------------------- measurement import
def parse_measurements_csv(text: str) -> list[dict]:
    """CSV columns: date,phase,kwh[,board_id,hours_on,lesson_hours,note]

    phase is ``baseline`` (before installation, Turkish: once/önce) or ``after`` (sonra).
    """
    phase_alias = {"baseline": "baseline", "once": "baseline", "önce": "baseline", "before": "baseline",
                   "after": "after", "sonra": "after"}
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    out = []
    for i, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        try:
            d = date.fromisoformat(row.get("date") or row.get("tarih"))
            phase = phase_alias[(row.get("phase") or row.get("donem") or row.get("dönem")).lower()]
            kwh = float((row.get("kwh") or "").replace(",", "."))
            if kwh < 0:
                raise ValueError("kwh must be >= 0")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Line {i}: {exc}") from exc

        def num(key: str) -> Optional[float]:
            v = row.get(key)
            return float(v.replace(",", ".")) if v else None
        out.append({"date": d.isoformat(), "phase": phase, "kwh": kwh, "board_id": row.get("board_id") or None,
                    "hours_on": num("hours_on"), "lesson_hours": num("lesson_hours"),
                    "note": row.get("note", ""), "method": "wattmeter"})
    return out
