"""Load, validate and hash the prevention policy configuration."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from .validate import validate_schema

MODEL_DIR = Path(__file__).resolve().parents[1] / "model"
POLICY_PATH = MODEL_DIR / "prevention_policy.json"
SCHEMA_PATH = MODEL_DIR / "prevention_policy.schema.json"


def canonical_json(obj) -> str:
    """Canonical text used for hashes and decision logs: insertion-ordered keys, no spaces, ASCII."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)


def sorted_json(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True, sort_keys=True)


def config_hash(cfg: dict) -> str:
    return hashlib.sha256(sorted_json(cfg).encode()).hexdigest()


def load_config(src=None, overrides: dict | None = None) -> dict:
    """Load (path, dict or None for the shipped file), deep-merge `overrides`, validate against the schema."""
    if src is None:
        cfg = json.loads(POLICY_PATH.read_text())
    elif isinstance(src, dict):
        cfg = copy.deepcopy(src)
    else:
        cfg = json.loads(Path(src).read_text())
    for k, v in (overrides or {}).items():
        _merge(cfg, k, v)
    errs = validate_schema(cfg, json.loads(SCHEMA_PATH.read_text()))
    if errs:
        raise ValueError("invalid prevention policy: " + "; ".join(errs[:5]))
    if cfg["band"]["t_lo"] > cfg["band"]["t_hi"]:
        raise ValueError("invalid prevention policy: t_lo > t_hi")
    if cfg["windows"]["short_ms"] > cfg["windows"]["long_ms"]:
        raise ValueError("invalid prevention policy: short window longer than long window")
    return cfg


def _merge(cfg: dict, key: str, val) -> None:
    if isinstance(val, dict) and isinstance(cfg.get(key), dict) and key not in ("criticality",):
        for k, v in val.items():
            _merge(cfg[key], k, v)
    else:
        cfg[key] = copy.deepcopy(val)
