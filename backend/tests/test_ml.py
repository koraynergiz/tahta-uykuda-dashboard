import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from tahta_uykuda.config import DEFAULTS
from tahta_uykuda.ml.features import FEATURES, build_frame
from tahta_uykuda.ml.lite import LiteForest
from tahta_uykuda.ml.predictor import Predictor
from tahta_uykuda.ml.train import train_model


def test_lite_forest_matches_sklearn_exactly():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(600, len(FEATURES))).astype(np.float32)
    y = (X[:, 0] + X[:, 3] * 0.5 + rng.normal(scale=0.3, size=600) > 0).astype(int)
    rf = RandomForestClassifier(n_estimators=20, max_depth=6, random_state=1).fit(X, y)
    lite = LiteForest.from_json(LiteForest.from_sklearn(rf, FEATURES).to_json())
    expected = rf.predict_proba(X[:100])[:, 1]
    got = np.array(lite.predict_many(X[:100].tolist()))
    assert np.allclose(expected, got, atol=1e-5)


def _samples(minutes_used):
    ts0 = 1_765_000_000
    rows = []
    for i in range(30):
        rows.append({"board_id": "b", "ts": ts0 + i * 60, "weekday": 0, "minute": 600 + i, "phase": "break",
                     "min_to_next": 30, "min_into": i, "min_left": 10, "idle_s": 60, "events": 1 if i in minutes_used else 0,
                     "media": 0, "presentation": 0, "state": "awake"})
    return pd.DataFrame(rows)


def test_label_looks_only_into_the_future():
    f = build_frame(_samples({15}), horizon_min=10)
    labels = dict(zip(((f["ts"] - f["ts"].min()) // 60).astype(int), f["label"]))
    assert labels[4] == 0          # minute 15 is 11 min ahead -> outside horizon
    assert labels[5] == 1 and labels[14] == 1
    assert labels[15] == 0         # the use itself is "now", not "future"
    assert 29 not in labels        # last rows have an incomplete future window -> dropped


def test_training_refuses_with_too_little_data():
    report = train_model(_samples({3, 15}), DEFAULTS["policy"], DEFAULTS["ml"])
    assert report["status"] == "insufficient_data" and report["model"] is None and report["metrics"] is None


def test_training_on_simulated_school(cfg):
    from tahta_uykuda.db import Database
    from tahta_uykuda.simulation import SchoolSimulator
    from tahta_uykuda.store import samples_frame
    db = Database(":memory:")
    sim = SchoolSimulator(db, cfg)
    sim.reset(history_weeks=2, train=False)
    report = train_model(samples_frame(db, "demo"), cfg["policy"], cfg["ml"], source="demo")
    assert report["n_days"] == 10
    assert report["metrics"]["test_days"] >= 1
    for key in ("accuracy", "precision", "recall", "f1", "roc_auc", "safe_recall"):
        assert 0 <= report["metrics"][key] <= 1
    assert report["comparison"]["timer"]["sleep_minutes"] >= 0
    if report["status"] == "ready":
        p = Predictor(report["model"])
        feats = {f: report["model"]["reference"][f] for f in FEATURES}
        assert 0 <= p.predict(feats) <= 1
        assert len(p.explain(feats)) == 3
