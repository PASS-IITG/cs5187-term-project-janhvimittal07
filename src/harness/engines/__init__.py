"""Engine registry. `load(name)` returns an Engine instance; see base.Engine for the interface."""
from __future__ import annotations

import importlib

from .base import Engine

_REGISTRY = {
    "duckdb": ("duckdb_engine", "DuckDB"),
    "sqlite": ("sqlite_engine", "SQLite"),
    "tidb": ("tidb_engine", "TiDB"),
    "mysql": ("mysql_engine", "MySQL"),
}

NAMES = sorted(_REGISTRY)


def load(name: str) -> Engine:
    try:
        mod, cls = _REGISTRY[name]
    except KeyError:
        raise ValueError(f"unknown engine {name!r}; known: {', '.join(NAMES)}") from None
    return getattr(importlib.import_module(f".{mod}", __name__), cls)()
