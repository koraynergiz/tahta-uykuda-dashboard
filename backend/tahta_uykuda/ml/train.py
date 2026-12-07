"""Training and honest evaluation of the usage-prediction model.

Beginner note
-------------
1. We build the training table (see ``features.py``).
2. We split it BY TIME: the oldest 80 % of days are used for learning, the
   newest 20 % for testing. Testing on days the model has never seen is the
   only fair way to measure it.
3. We compute real metrics (accuracy, precision, recall, F1, ROC-AUC ...).
   Nothing here is made up: if there is not enough data the result says so.
4. A *quality gate* decides whether the model may be used. The most
   important number is **safe recall**: of all minutes in which the board
   WAS used soon after, how many would the model have protected? If this is
   below the configured target (default 95 %) the system keeps using the
   simple timetable rules.
5. If the gate passes we re-train on ALL data and export the trees with
   ``LiteForest`` so the boards can use the model cheaply.
"""
from __future__ import annotations

import time
from typing import Optional

import numpy as np
import pandas as pd

from .features import FEATURES, build_frame, slot_rate_table
from .lite import LiteForest


def _metrics(y: np.ndarray, p: np.ndarray, threshold_sleep: float) -> dict:
    from sklearn.metrics import (accuracy_score, brier_score_loss, f1_score, precision_score,
                                 recall_score, roc_auc_score)
    pred = (p >= 0.5).astype(int)
    out = {
        "n": int(len(y)),
        "positive_rate": float(y.mean()) if len(y) else 0.0,
        "accuracy": float(accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "brier": float(brier_score_loss(y, p)),
        "roc_auc": float(roc_auc_score(y, p)) if len(set(y.tolist())) == 2 else None,
    }
    positives = y == 1
    out["safe_recall"] = float((p[positives] >= threshold_sleep).mean()) if positives.any() else None
    negatives = y == 0
    out["sleepable_share"] = float((p[negatives] < threshold_sleep).mean()) if negatives.any() else None
    return out


def replay_comparison(frame: pd.DataFrame, probs: np.ndarray, policy: dict, timer_min: float = 10.0,
                      sample_min: float = 1.0) -> dict:
    """Replay recorded minutes and compare a classic idle timer with the AI policy.

    For every recorded minute we ask "would this policy have the board asleep?"
    and then check the real future label. A *wrong sleep* is a minute where the
    policy sleeps but the board was actually used within the horizon.
    """
    idle = frame["idle_min"].to_numpy()
    media = frame["media"].to_numpy() > 0
    pres = frame["presentation"].to_numpy() > 0
    label = frame["label"].to_numpy() == 1
    to_next = frame["min_to_next"].to_numpy()
    phase_lesson = frame["phase_lesson"].to_numpy() > 0
    phase_breakish = (frame["phase_break"] + frame["phase_lunch"] + frame["phase_free"]).to_numpy() > 0
    required = np.where(phase_lesson, policy["min_idle_lesson_min"],
                        np.where(phase_breakish, policy["min_idle_break_min"], policy["min_idle_outside_min"]))
    lead, window = policy["wake_lead_min"], policy["min_sleep_window_min"]

    timer_sleep = (idle >= timer_min) & ~media
    ai_sleep = ((idle >= required) & ~media & ~pres & ((to_next - lead) >= window)
                & (probs < policy["p_uncertain_threshold"]))

    def summarize(sleep: np.ndarray) -> dict:
        wrong = sleep & label
        # count episodes (consecutive wrong minutes count once)
        episodes = int(np.sum(wrong[1:] & ~wrong[:-1]) + (1 if len(wrong) and wrong[0] else 0))
        minutes = float(sleep.sum() * sample_min)
        return {"sleep_minutes": minutes, "wrong_sleep_minutes": float(wrong.sum() * sample_min),
                "wrong_sleep_episodes": episodes,
                "wrong_per_100_sleep_min": (wrong.sum() / sleep.sum() * 100) if sleep.sum() else 0.0}

    return {"method": "replay", "timer_min": timer_min, "timer": summarize(timer_sleep), "ai": summarize(ai_sleep)}


def train_model(samples: pd.DataFrame, policy: dict, ml_cfg: dict,
                feedback: Optional[pd.DataFrame] = None, overrides: Optional[pd.DataFrame] = None,
                tz: str = "Europe/Istanbul", source: str = "real") -> dict:
    """Train, evaluate and (if good enough) export a model. Always returns a report dict."""
    started = time.time()
    frame = build_frame(samples, int(policy.get("prediction_horizon_min", 10)), feedback, overrides, tz)
    days = sorted(frame["date"].unique()) if not frame.empty else []
    report: dict = {
        "source": source, "trained_at": started, "n_samples": int(len(frame)), "n_days": len(days),
        "n_boards": int(frame["board_id"].nunique()) if not frame.empty else 0,
        "features": FEATURES, "status": "insufficient_data", "metrics": None, "model": None,
        "requirements": {"min_samples": ml_cfg["min_samples"], "min_days": ml_cfg["min_days"],
                         "min_safe_recall": ml_cfg["min_safe_recall"]},
    }
    if len(frame) < ml_cfg["min_samples"] or len(days) < ml_cfg["min_days"] or frame["label"].nunique() < 2:
        report["message"] = "Not enough data yet – the timetable and inactivity rules stay in charge."
        return report

    from sklearn.ensemble import RandomForestClassifier

    def new_model() -> RandomForestClassifier:
        return RandomForestClassifier(
            n_estimators=int(ml_cfg["n_estimators"]), max_depth=int(ml_cfg["max_depth"]),
            min_samples_leaf=int(ml_cfg.get("min_samples_leaf", 5)), class_weight="balanced",
            n_jobs=1, random_state=42)

    split_day = days[max(1, int(len(days) * 0.8)) - 1]
    train = frame[frame["date"] <= split_day]
    test = frame[frame["date"] > split_day]
    if test.empty or train["label"].nunique() < 2:
        report["message"] = "Need more distinct days to build a fair test set."
        return report

    model = new_model()
    model.fit(train[FEATURES].to_numpy(dtype=np.float32), train["label"].to_numpy(),
              sample_weight=train["weight"].to_numpy())
    p_test = model.predict_proba(test[FEATURES].to_numpy(dtype=np.float32))[:, list(model.classes_).index(1)]
    metrics = _metrics(test["label"].to_numpy(), p_test, float(policy["p_sleep_threshold"]))
    metrics["train_days"], metrics["test_days"] = int((np.array(days) <= split_day).sum()), int(
        (np.array(days) > split_day).sum())
    report["metrics"] = metrics
    report["comparison"] = replay_comparison(test.reset_index(drop=True), p_test, policy)
    report["feature_importance"] = sorted(
        ({"feature": f, "importance": float(v)} for f, v in zip(FEATURES, model.feature_importances_)),
        key=lambda d: -d["importance"])

    safe = metrics.get("safe_recall")
    if safe is None or safe < float(ml_cfg["min_safe_recall"]):
        report["status"] = "failed_quality"
        report["message"] = (f"Safe recall {safe:.3f} is below the target {ml_cfg['min_safe_recall']}; "
                             "the model is NOT activated.") if safe is not None else "No positive samples in test."
        return report

    final = new_model()
    final.fit(frame[FEATURES].to_numpy(dtype=np.float32), frame["label"].to_numpy(),
              sample_weight=frame["weight"].to_numpy())
    lite = LiteForest.from_sklearn(final, FEATURES)
    report["status"] = "ready"
    report["message"] = "Model passed the quality gate and is active."
    report["model"] = {
        "forest": lite.to_json(),
        "slot_rates": slot_rate_table(samples, tz),
        "reference": {f: float(frame[f].median()) for f in FEATURES},
    }
    report["duration_s"] = round(time.time() - started, 2)
    return report
