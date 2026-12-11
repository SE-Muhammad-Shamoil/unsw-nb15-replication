"""Pure-Python scorer for the exported light model (no numpy, no xgboost).

The same logic is re-implemented in TypeScript (frontend/src/app/core/scoring.ts). Both are tested against
backend/model/golden.json, which holds the ORIGINAL library's probabilities.
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path


def f32(x: float) -> float:
    """Round to float32 exactly like the training library does."""
    return struct.unpack("f", struct.pack("f", x))[0]


class LightModel:
    def __init__(self, spec: dict):
        self.version = spec["version"]
        self.categorical = spec["categorical"]
        self.categories = spec["categories"]
        self.numeric = spec["numeric"]
        self.scale = spec["scale"]
        self.min = spec["min"]
        self.feature_names = spec["feature_names"]
        self.base_margin = spec["base_margin"]
        self.trees = []
        for t in spec["trees"]:
            self.trees.append(dict(left=t["left"], right=t["right"], feature=t["feature"],
                                   value=[f32(v) for v in t["value"]], weight=t["weight"]))
        # original (raw) feature each column of the model matrix comes from, for explanations
        self.origin = [self._origin(n) for n in self.feature_names]
        self._cat_offset = {}
        off = 0
        for c in self.categorical:
            self._cat_offset[c] = off
            off += len(self.categories[c])
        self._n_cat = off

    def _origin(self, name: str) -> str:
        """Raw feature a model-matrix column came from ("num__sttl" -> sttl, "cat__proto_tcp" -> proto)."""
        rest = name.split("__", 1)[1]
        if name.startswith("num__"):
            return rest
        return next(c for c in self.categorical if rest.startswith(c + "_"))

    @classmethod
    def load(cls, path: str | Path) -> "LightModel":
        return cls(json.loads(Path(path).read_text()))

    # ------------------------------------------------------------------ preprocessing
    def vector(self, flow: dict) -> list[float]:
        x = [0.0] * len(self.feature_names)
        for c in self.categorical:
            cats = self.categories[c]
            v = str(flow[c])
            if v in cats:
                x[self._cat_offset[c] + cats.index(v)] = 1.0
        for i, name in enumerate(self.numeric):
            x[self._n_cat + i] = f32(float(flow[name]) * self.scale[i] + self.min[i])
        return x

    def unknown_categories(self, flow: dict) -> list[str]:
        return [c for c in self.categorical if str(flow[c]) not in self.categories[c]]

    # ------------------------------------------------------------------ scoring
    def margin(self, x: list[float]) -> float:
        total = self.base_margin
        for t in self.trees:
            node = 0
            while t["left"][node] != -1:
                node = t["left"][node] if x[t["feature"][node]] < t["value"][node] else t["right"][node]
            total += t["value"][node]
        return total

    @staticmethod
    def sigmoid(m: float) -> float:
        return 1.0 / (1.0 + math.exp(-m)) if m >= 0 else math.exp(m) / (1.0 + math.exp(m))

    def predict(self, flow: dict) -> float:
        return self.sigmoid(self.margin(self.vector(flow)))

    def contributions(self, flow: dict) -> tuple[float, dict[str, float]]:
        """Saabas path attribution in margin space: bias + sum(contrib) == margin (exactly)."""
        x = self.vector(flow)
        bias = self.base_margin
        contrib: dict[str, float] = {}
        for t in self.trees:
            node = 0
            bias += t["weight"][0]
            while t["left"][node] != -1:
                nxt = t["left"][node] if x[t["feature"][node]] < t["value"][node] else t["right"][node]
                name = self.origin[t["feature"][node]]
                contrib[name] = contrib.get(name, 0.0) + (t["weight"][nxt] - t["weight"][node])
                node = nxt
        return bias, contrib

    def top_contributions(self, flow: dict, k: int = 5) -> list[dict]:
        _, contrib = self.contributions(flow)
        items = sorted(contrib.items(), key=lambda kv: -abs(kv[1]))[:k]
        return [{"feature": n, "contribution": c} for n, c in items]
