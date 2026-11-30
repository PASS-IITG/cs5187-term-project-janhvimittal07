"""SQLite through Python's sqlite3 module (in-process; one :memory: database per configuration).

The sqlite3 module cannot reach SQLITE_TESTCTRL_OPTIMIZATIONS, so there is no per-optimization switch yet: a target
can only name a PRAGMA (`{"setting": "automatic_index", "off_value": "0"}`). The equivalence configurations below hold
for any query whose rows are compared as a sorted list.
"""
from __future__ import annotations

import re

from .base import Engine

_IDENT = re.compile(r"\b(SCAN|SEARCH|USING (?:COVERING |AUTOMATIC (?:COVERING |PARTIAL )?)?INDEX|INDEX)\s+\S+")


class SQLite(Engine):
    name = "sqlite"
    repo = "sqlite/sqlite"
    nondet = re.compile(r"\b(random|randomblob|changes|total_changes|last_insert_rowid|sqlite_version|"
                        r"date|time|datetime|julianday|unixepoch|strftime|current_(timestamp|time|date)|group_concat|string_agg)\b",
                        re.I)

    config_stmt = re.compile(r"^\s*PRAGMA\s+\w+\s*=", re.I)

    def connect(self, pre):
        import sqlite3
        con = sqlite3.connect(":memory:", isolation_level=None)
        for s in list(pre):
            con.execute(s)
        return con

    def execute(self, con, sql):
        return con.execute(sql).fetchall()

    def classify(self, exc):
        import sqlite3
        m = str(exc).lower()
        if "malformed" in m or "corrupt" in m:
            return "fatal"
        if isinstance(exc, sqlite3.InternalError):
            return "internal"
        return "err"

    def version(self):
        import sqlite3
        return sqlite3.sqlite_version

    def plan(self, con, sql):
        try:
            rows = con.execute("EXPLAIN QUERY PLAN " + sql).fetchall()
        except Exception:
            return None
        kids: dict[int, list] = {}
        for node_id, parent, _, detail in rows:
            kids.setdefault(parent, []).append((node_id, detail))

        def tree(p):
            out = []
            for nid, det in kids.get(p, []):
                op = _IDENT.sub(lambda m: m.group(1), det)          # operator without table / index names
                op = re.sub(r"\(.*\)", "", op).strip()
                sub = tree(nid)
                out.append(op + ("[" + ",".join(sub) + "]" if sub else ""))
            return out

        def full(p):
            return "|".join(re.sub(r"\d+", "N", det) + "[" + full(nid) + "]" for nid, det in kids.get(p, []))
        return ",".join(tree(0)), full(0), " ".join(r[3] for r in rows).lower()

    def configs(self, switch):
        cfgs = {"default": ([], True),
                "no_autoindex": (["PRAGMA automatic_index=0"], True),
                "reverse_unordered": (["PRAGMA reverse_unordered_selects=1"], True)}
        if switch:
            cfgs["switch_off"] = ([switch], True)
        return cfgs

    def switch_statement(self, target):
        if target.get("setting"):
            return f"PRAGMA {target['setting']}={target.get('off_value', '0')}"
        return ""
