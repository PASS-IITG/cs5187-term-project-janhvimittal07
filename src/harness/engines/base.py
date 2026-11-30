"""The database-specific part of the judge: everything gen_runner's worker needs to run a case on one engine.

An Engine opens a fresh, isolated database per configuration, runs statements, classifies errors, reads the plan and
says which configurations must return the same result. Everything else (comparison, reach, findings) is engine-neutral
and lives in gen_runner.

Engines are imported inside the crash-isolated worker process, so a module here must import its driver lazily and
must not import anything else from the harness.
"""
from __future__ import annotations

import re


class Engine:
    name = "?"
    repo = ""                 # GitHub repo for the upstream duplicate search, e.g. "duckdb/duckdb"
    # functions whose result is not a function of the input: a query using one is run but never compared
    nondet = re.compile(r"\b(random|now|current_(timestamp|time|date))\b", re.I)

    # --- lifecycle (server engines start / health-check / restart a server here; in-process engines do nothing)
    def start(self) -> None:
        pass

    def healthy(self) -> bool:
        return True

    # --- execution
    def connect(self, pre: list[str]):
        """A connection to a fresh, empty database with the engine's base settings and then `pre` applied."""
        raise NotImplementedError

    def execute(self, con, sql: str) -> list[tuple]:
        raise NotImplementedError

    def close(self, con) -> None:
        try:
            con.close()
        except Exception:
            pass

    def classify(self, exc: BaseException) -> str:
        """'fatal' (database unusable), 'internal' (assertion / internal error: always a bug) or 'err' (ordinary error)."""
        return "err"

    def error_text(self, exc: BaseException) -> str:
        """The error message as compared between configurations: anything that differs per connection is masked."""
        return " ".join(str(exc).split())

    def version(self) -> str:
        return "?"

    # --- plans
    def plan(self, con, sql: str) -> tuple[str, str, str] | None:
        """(operator-tree signature, expression-level signature, raw lower-case plan text) or None if EXPLAIN fails.
        The tree is the operator shape only; the expression-level signature adds each operator's details with digits
        removed, so a rewrite that changes expressions but not operators still shows; the raw text is searched for
        marker functions."""
        return None

    # --- configurations
    def configs(self, switch: str) -> dict[str, tuple[list[str], bool]]:
        """name -> (statements run after connect, compared with the default?). Must contain 'default'. When `switch`
        is non-empty it must contain 'switch_off' running it. A config that is not compared still reports internal
        errors (for example a verification mode whose results are not meant to be compared)."""
        cfgs = {"default": ([], True)}
        if switch:
            cfgs["switch_off"] = ([switch], True)
        return cfgs

    # a leading statement of a hit script that is the configuration the result differed in (not part of the setup)
    config_stmt = re.compile(r"$^")

    # SQL literals at the limits of each type, available to generators as EDGES; None = edge_values.EDGES (DuckDB syntax)
    edges: dict[str, tuple[str, ...]] | None = None

    def all_off(self) -> list[str] | None:
        """Statements that switch off every optimization the engine can switch off: the tie-breaking vote of a wrong
        result (the side that agrees with it is probably right). None if the engine has no such switches."""
        return None

    def human_statement(self, stmt: str) -> str:
        """A statement of a hit script as a person would type it (pseudo-statements of the harness made real)."""
        return stmt

    def switch_statement(self, target: dict) -> str:
        """The statement that turns the target code off, or '' if the engine has no switch for it."""
        return ""
