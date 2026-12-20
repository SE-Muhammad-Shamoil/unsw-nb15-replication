"""Flowwatch prevention: integer-only response policy engine, recommender and executors (Paper 2).

SAFETY: the default mode is dry-run. Nothing in this package changes a firewall; the only executor that could
(LabNftExecutor) refuses everything outside the lab profile (see executors.py).
"""
from .config import canonical_json, config_hash, load_config  # noqa: F401
from .engine import ClockError, Engine  # noqa: F401
