"""Using a trained model: probability + a human-readable explanation."""
from __future__ import annotations

import json
from typing import Optional

from .features import FEATURE_LABELS, FEATURES, lookup_slot_rate, vector
from .lite import LiteForest


class Predictor:
    """Wraps an exported model. ``predict`` returns P(board used in the next N minutes)."""

    def __init__(self, model: dict, version: str = "", source: str = "real"):
        forest = model["forest"]
        self.forest = LiteForest.from_json(forest if isinstance(forest, str) else json.dumps(forest))
        self.slot_rates = model.get("slot_rates", {})
        self.reference = model.get("reference", {})
        self.version = version
        self.source = source

    def slot_rate(self, board_id: str, weekday: int, minute: float) -> Optional[float]:
        return lookup_slot_rate(self.slot_rates, board_id, weekday, minute)

    def predict(self, features: dict) -> float:
        return self.forest.predict_one(vector(features))

    def explain(self, features: dict, top: int = 3, lang: str = "tr") -> list[dict]:
        """Which features pushed the prediction most?

        Method ("ablation"): replace one feature at a time with its typical
        (median) value and see how much the probability changes. Big change =
        important for THIS decision. Simple, honest and cheap to compute.
        """
        base = self.predict(features)
        effects = []
        seen = set()
        for name in FEATURES:
            if name not in self.reference:
                continue
            group = ("tod_sin", "tod_cos") if name in ("tod_sin", "tod_cos") else (name,)
            if group in seen:
                continue
            seen.add(group)
            changed = dict(features)
            for g in group:
                changed[g] = self.reference[g]
            delta = base - self.predict(changed)
            label = FEATURE_LABELS[name][0 if lang == "tr" else 1]
            effects.append({"feature": name, "label": label, "value": features[name], "effect": round(delta, 4)})
        effects.sort(key=lambda e: -abs(e["effect"]))
        return effects[:top]
