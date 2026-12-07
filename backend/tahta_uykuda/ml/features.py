"""Feature engineering – turning raw samples into numbers a model can learn from.

Beginner note
-------------
Every minute, each board stores one *sample*: the time, which part of the
timetable it is (lesson, break ...), how long nobody has touched the board,
how many interaction bursts happened, and whether video is playing. No
content, text or images are ever stored – only counts and timestamps.

The *label* (the answer we want the model to predict) is:
"Was the board used at any time in the next N minutes?"  (1 = yes, 0 = no)
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

FEATURES = [
    "weekday", "tod_sin", "tod_cos",
    "phase_lesson", "phase_break", "phase_lunch", "phase_free", "phase_outside",
    "min_to_next", "min_into", "min_left",
    "idle_min", "events_5", "events_15", "media", "presentation", "slot_rate",
]

FEATURE_LABELS = {
    "weekday": ("Haftanın günü", "Day of week"),
    "tod_sin": ("Günün saati", "Time of day"),
    "tod_cos": ("Günün saati", "Time of day"),
    "phase_lesson": ("Ders saati mi", "Is lesson time"),
    "phase_break": ("Teneffüs mü", "Is break"),
    "phase_lunch": ("Öğle arası mı", "Is lunch"),
    "phase_free": ("Boş ders mi", "Is free period"),
    "phase_outside": ("Okul saatleri dışı mı", "Is outside school hours"),
    "min_to_next": ("Sonraki derse kalan süre", "Minutes to next lesson"),
    "min_into": ("Bu dilimde geçen süre", "Minutes into this period"),
    "min_left": ("Bu dilimin kalan süresi", "Minutes left in this period"),
    "idle_min": ("Son etkileşimden beri geçen süre", "Minutes since last interaction"),
    "events_5": ("Son 5 dk etkileşim sayısı", "Interactions in last 5 min"),
    "events_15": ("Son 15 dk etkileşim sayısı", "Interactions in last 15 min"),
    "media": ("Video/ses oynatılıyor", "Media playing"),
    "presentation": ("Sunum açık", "Presentation open"),
    "slot_rate": ("Bu saatteki geçmiş kullanım oranı", "Historical use rate for this time slot"),
}

SLOT_MIN = 15


def _phase_onehot(phase: str) -> dict:
    p = phase if phase in ("lesson", "break", "lunch", "free") else "outside"
    return {f"phase_{k}": 1.0 if p == k else 0.0 for k in ("lesson", "break", "lunch", "free", "outside")}


def live_features(weekday: int, minute: float, phase: str, min_to_next: Optional[float], min_into: float,
                  min_left: float, idle_s: Optional[float], events_5: int, events_15: int, media: bool,
                  presentation: bool, slot_rate: Optional[float]) -> dict:
    """Features for one moment (used by the agent and the simulation)."""
    angle = 2 * math.pi * (minute / 1440.0)
    f = {
        "weekday": float(weekday),
        "tod_sin": math.sin(angle),
        "tod_cos": math.cos(angle),
        **_phase_onehot(phase),
        "min_to_next": float(min(min_to_next, 240.0)) if min_to_next is not None else 240.0,
        "min_into": float(min(min_into or 0.0, 120.0)),
        "min_left": float(min(min_left or 0.0, 120.0)),
        "idle_min": float(min(idle_s / 60.0, 120.0)) if idle_s is not None else -1.0,
        "events_5": float(events_5),
        "events_15": float(events_15),
        "media": 1.0 if media else 0.0,
        "presentation": 1.0 if presentation else 0.0,
        "slot_rate": float(slot_rate) if slot_rate is not None else -1.0,
    }
    return f


def vector(f: dict) -> list[float]:
    return [float(f[name]) for name in FEATURES]


def _window_sum(ts: np.ndarray, values: np.ndarray, seconds: float, forward: bool) -> np.ndarray:
    """Sum of ``values`` in a time window before (including now) or after (excluding now) each row."""
    cum = np.concatenate([[0.0], np.cumsum(values)])
    idx = np.arange(len(ts))
    if forward:
        end = np.searchsorted(ts, ts + seconds, side="right")
        return cum[end] - cum[idx + 1]
    start = np.searchsorted(ts, ts - seconds, side="right")
    return cum[idx + 1] - cum[start]


def build_frame(samples: pd.DataFrame, horizon_min: int = 10,
                feedback: Optional[pd.DataFrame] = None,
                overrides: Optional[pd.DataFrame] = None,
                tz: str = "Europe/Istanbul") -> pd.DataFrame:
    """Build the training table (features + label + weight) from raw samples.

    ``samples`` columns: board_id, ts, weekday, minute, phase, min_to_next, min_into, min_left,
    idle_s, events, media, presentation, state.
    """
    if samples.empty:
        return pd.DataFrame(columns=FEATURES + ["label", "weight", "board_id", "ts", "date"])
    df = samples.sort_values(["board_id", "ts"]).reset_index(drop=True).copy()
    df["used_now"] = ((df["events"].fillna(0) > 0) | (df["media"].fillna(0) > 0)).astype(float)
    df["date"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(tz).dt.date
    df["slot"] = (df["minute"] // SLOT_MIN).astype(int)

    parts = []
    for _, g in df.groupby("board_id", sort=False):
        g = g.copy()
        ts = g["ts"].to_numpy(dtype=float)
        ev = g["events"].fillna(0).to_numpy(dtype=float)
        used = g["used_now"].to_numpy(dtype=float)
        g["events_5"] = _window_sum(ts, ev, 5 * 60 - 1, forward=False)
        g["events_15"] = _window_sum(ts, ev, 15 * 60 - 1, forward=False)
        g["future_used"] = _window_sum(ts, used, horizon_min * 60, forward=True)
        # A label is only trustworthy if we actually observed the whole future window.
        g["complete"] = (ts + horizon_min * 60) <= ts[-1]
        parts.append(g)
    df = pd.concat(parts, ignore_index=True)

    # Historical slot usage rate, computed ONLY from earlier days (no peeking into the future).
    daily = df.groupby(["board_id", "weekday", "slot", "date"], as_index=False)["used_now"].mean()
    daily = daily.sort_values("date")
    daily["slot_rate"] = daily.groupby(["board_id", "weekday", "slot"])["used_now"].transform(
        lambda s: s.shift(1).expanding().mean())
    df = df.merge(daily[["board_id", "weekday", "slot", "date", "slot_rate"]],
                  on=["board_id", "weekday", "slot", "date"], how="left")

    angle = 2 * np.pi * (df["minute"].astype(float) / 1440.0)
    df["tod_sin"], df["tod_cos"] = np.sin(angle), np.cos(angle)
    phase = df["phase"].where(df["phase"].isin(["lesson", "break", "lunch", "free"]), "outside")
    for k in ("lesson", "break", "lunch", "free", "outside"):
        df[f"phase_{k}"] = (phase == k).astype(float)
    df["min_to_next"] = df["min_to_next"].fillna(240.0).clip(upper=240.0)
    df["min_into"] = df["min_into"].fillna(0.0).clip(upper=120.0)
    df["min_left"] = df["min_left"].fillna(0.0).clip(upper=120.0)
    df["idle_min"] = (df["idle_s"] / 60.0).clip(upper=120.0).fillna(-1.0)
    df["media"] = df["media"].fillna(0).astype(float)
    df["presentation"] = df["presentation"].fillna(0).astype(float)
    df["slot_rate"] = df["slot_rate"].fillna(-1.0)
    df["weekday"] = df["weekday"].astype(float)
    df["label"] = (df["future_used"] > 0).astype(int)
    df["weight"] = 1.0

    # Teacher feedback: "the AI slept while we needed the board" -> strong positive label.
    if feedback is not None and not feedback.empty:
        for row in feedback.itertuples():
            mask = (df["board_id"] == row.board_id) & (df["ts"] >= row.ts - 15 * 60) & (df["ts"] <= row.ts)
            df.loc[mask, "label"] = 1
            df.loc[mask, "weight"] = 5.0
    # Teacher pressed "keep awake": the board was needed during that time.
    if overrides is not None and not overrides.empty:
        for row in overrides.itertuples():
            if row.kind not in ("keep_awake", "pause", "until_lesson_end"):
                continue
            end = row.until_ts if row.until_ts and not pd.isna(row.until_ts) else row.ts + 30 * 60
            mask = (df["board_id"] == row.board_id) & (df["ts"] >= row.ts) & (df["ts"] <= end)
            df.loc[mask, "label"] = 1
            df.loc[mask, "weight"] = np.maximum(df.loc[mask, "weight"], 3.0)

    keep = df["complete"] & (df["state"].fillna("awake") == "awake")
    return df.loc[keep, FEATURES + ["label", "weight", "board_id", "ts", "date", "phase"]].reset_index(drop=True)


def slot_rate_table(samples: pd.DataFrame, tz: str = "Europe/Istanbul") -> dict:
    """{board_id: {"weekday-slot": rate}} from all history (used at prediction time)."""
    if samples.empty:
        return {}
    df = samples.copy()
    df["used_now"] = ((df["events"].fillna(0) > 0) | (df["media"].fillna(0) > 0)).astype(float)
    df["slot"] = (df["minute"] // SLOT_MIN).astype(int)
    table: dict = {}
    for (board, wd, slot), rate in df.groupby(["board_id", "weekday", "slot"])["used_now"].mean().items():
        table.setdefault(str(board), {})[f"{int(wd)}-{int(slot)}"] = round(float(rate), 4)
    return table


def lookup_slot_rate(table: dict, board_id: str, weekday: int, minute: float) -> Optional[float]:
    return (table.get(str(board_id)) or {}).get(f"{int(weekday)}-{int(minute // SLOT_MIN)}")
