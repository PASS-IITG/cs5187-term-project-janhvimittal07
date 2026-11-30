"""DuckDB through its Python module (in-process; one :memory: database per configuration)."""
from __future__ import annotations

import json
import re

from .base import Engine


class DuckDB(Engine):
    name = "duckdb"
    repo = "duckdb/duckdb"
    nondet = re.compile(r"\b(random|uuid|gen_random_uuid|now|current_(timestamp|time|date)|today|setseed|txid_current|sample|tablesample|"
                        r"version|getenv|sleep|any_value|arbitrary|first|last|histogram|mode|list|array_agg|string_agg|group_concat|"
                        r"arg_min|arg_max|min_by|max_by|bitstring_agg|approx_\w+|reservoir_quantile)\b|\busing\s+sample\b", re.I)
    config_stmt = re.compile(r"^\s*(SET\s+(disabled_optimizers|delim_join_as_cte|threads)\s*=|PRAGMA\s+enable_verification)", re.I)
    BASE = ["SET max_execution_time=20000", "SET memory_limit='1GB'", "SET threads=2", "SET enable_external_access=false"]

    def connect(self, pre):
        import duckdb
        con = duckdb.connect(":memory:")
        for s in self.BASE + list(pre):
            con.execute(s)
        return con

    def execute(self, con, sql):
        return con.execute(sql).fetchall()

    def classify(self, exc):
        m, n = str(exc), type(exc).__name__
        if n == "FatalException" or "FATAL Error" in m:
            return "fatal"
        if n == "InternalException" or "INTERNAL Error" in m:
            return "internal"
        return "err"

    def version(self):
        import duckdb
        return duckdb.__version__

    def optimizers(self) -> list[str]:
        """Names `SET disabled_optimizers` accepts in the running version ('extension' is a placeholder, not a pass)."""
        import duckdb
        rows = duckdb.connect(":memory:").execute("SELECT name FROM duckdb_optimizers()").fetchall()
        return [r[0] for r in rows if r[0] != "extension"]

    def all_off(self):
        return [f"SET disabled_optimizers='{','.join(self.optimizers())}'"]

    def plan(self, con, sql):
        try:
            j = json.loads(con.execute("EXPLAIN (FORMAT JSON) " + sql).fetchall()[0][1])
        except Exception:
            return None

        def tree(n):
            if isinstance(n, list):
                return "(" + ",".join(tree(x) for x in n) + ")"
            ch = n.get("children") or []
            return n.get("name", "?") + ("[" + ",".join(tree(c) for c in ch) + "]" if ch else "")

        def full(n):
            if isinstance(n, list):
                return "|".join(full(x) for x in n)
            ei = re.sub(r"\d+", "N", json.dumps(n.get("extra_info", {}), sort_keys=True))
            return n.get("name", "?") + ei + "[" + "|".join(full(c) for c in (n.get("children") or [])) + "]"
        return tree(j), full(j), json.dumps(j).lower()

    def configs(self, switch):
        cfgs = {"default": ([], True),
                "nocte": (["SET delim_join_as_cte=false"], True),
                "threads1": (["SET threads=1"], True),
                "verify": (["PRAGMA enable_verification"], False)}   # verification checks itself; its results are not compared
        if switch:
            cfgs["switch_off"] = ([switch], True)
        return cfgs

    def switch_statement(self, target):
        if target.get("optimizer"):
            return f"SET disabled_optimizers='{target['optimizer']}'"
        if target.get("setting") == "delim_join_as_cte":
            return "SET delim_join_as_cte=false"
        if target.get("setting"):
            return f"SET {target['setting']}={target.get('off_value', 'false')}"
        return ""
