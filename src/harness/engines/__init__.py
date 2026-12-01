"""Engine adapters: everything the engine judge, triage and rule cards need to know about one database engine.

    SLDF_ENGINE=postgres python harness/gen_runner.py check GEN.py      # default engine: duckdb (unchanged behaviour)

An adapter is a small object (see Engine below). The engine-independent core (gen_runner: sandbox, case generation,
skeletons, quality verdict, feedback; hunt_loop; triage) asks the adapter for:
  python         interpreter that runs the executor child (it must be able to import the engine's driver)
  exec_child     executor child source: reads {"cases", "switch", "markers"} on stdin, prints one JSON line per case in
                 the format gen_runner.execute() parses (see gen_runner.EXEC_CHILD, the DuckDB reference implementation)
  switch(target) the statement that turns the target off (DuckDB: disabled_optimizers, PostgreSQL: SET enable_x = off)
  prefix(config, switch)  statements to put in front of a reproducer found in `config`
  vocab()        keywords + function names (for query skeletons)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Engine:
    name: str
    python: str
    exec_child: str
    switch: Callable[[dict], str]
    prefix: Callable[[str, str], str]
    vocab: Callable[[], set]
    notes: dict = field(default_factory=dict)


def current_name() -> str:
    return os.environ.get("SLDF_ENGINE", "duckdb").lower()


def get(name: str | None = None) -> Engine:
    name = (name or current_name()).lower()
    if name == "duckdb":
        import gen_runner                       # the reference implementation lives there (unchanged)
        return gen_runner.DUCKDB
    if name in ("postgres", "postgresql", "pg"):
        from engines import postgres
        return postgres.ENGINE
    if name in ("tidb", "mysql"):
        from engines import mysqlfam
        return mysqlfam.TIDB if name == "tidb" else mysqlfam.MYSQL
    raise ValueError(f"unknown engine {name!r} (known: duckdb, postgres, tidb, mysql)")
