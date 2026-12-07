"""A tiny Random Forest *predictor* that needs only the Python standard library.

Why?  scikit-learn is great for training, but importing it uses ~100 MB of
RAM. Smartboards have weak hardware, so after training we copy the trees
into plain lists. Predicting with them gives exactly the same result as
scikit-learn (this is checked by an automated test) while using almost no
memory.
"""
from __future__ import annotations

import json
import struct
from typing import Sequence


def _f32(x: float) -> float:
    # scikit-learn compares features as 32-bit floats; do the same to get identical answers.
    return struct.unpack("f", struct.pack("f", float(x)))[0]


class LiteForest:
    def __init__(self, trees: list[dict], feature_names: list[str]):
        self.trees = trees
        self.feature_names = feature_names

    @classmethod
    def from_sklearn(cls, forest, feature_names: list[str]) -> "LiteForest":
        classes = list(forest.classes_)
        pos = classes.index(1) if 1 in classes else None
        trees = []
        for est in forest.estimators_:
            t = est.tree_
            values = t.value[:, 0, :]
            totals = values.sum(axis=1)
            totals[totals == 0] = 1.0
            p1 = (values[:, pos] / totals) if pos is not None else values[:, 0] * 0.0
            trees.append({
                "l": t.children_left.tolist(),
                "r": t.children_right.tolist(),
                "f": t.feature.tolist(),
                "t": [float(v) for v in t.threshold.tolist()],
                "p": [round(float(v), 6) for v in p1.tolist()],
            })
        return cls(trees, feature_names)

    def predict_one(self, x: Sequence[float]) -> float:
        xs = [_f32(v) for v in x]
        total = 0.0
        for tree in self.trees:
            left, right, feat, thr = tree["l"], tree["r"], tree["f"], tree["t"]
            node = 0
            while left[node] != -1:
                node = left[node] if xs[feat[node]] <= thr[node] else right[node]
            total += tree["p"][node]
        return total / len(self.trees) if self.trees else 0.5

    def predict_many(self, rows: Sequence[Sequence[float]]) -> list[float]:
        return [self.predict_one(r) for r in rows]

    def to_json(self) -> str:
        return json.dumps({"features": self.feature_names, "trees": self.trees}, separators=(",", ":"))

    @classmethod
    def from_json(cls, text: str) -> "LiteForest":
        data = json.loads(text)
        return cls(data["trees"], data["features"])
