"""MySQL through pymysql, one fresh database per connection.

Server: MYSQL_HOST / MYSQL_PORT (default 127.0.0.1:3306), user MYSQL_USER / MYSQL_PASSWORD (default fuzz / fuzz).
Switches are optimizer_switch flags, which are per session (no shared state between connections, unlike TiDB's blacklist):
target {"optimizer_switch": "semijoin"} turns a default-on flag off; {"optimizer_switch": "subquery_to_derived",
"value": "on"} turns a default-off rewrite on. MySQL publishes no nightly builds: a hit on a release only counts after it
reproduces on a build of the current development source.
"""
from __future__ import annotations

import itertools
import os
import re

from .base import Engine
from .tidb_engine import EDGES as MYSQL_EDGES     # the same MySQL types and literal limits

_seq = itertools.count()
# flags that are not rewrites of the query (index visibility) or need a debug build (hypergraph): never part of all_off
_NOT_A_REWRITE = {"use_invisible_indexes", "hypergraph_optimizer"}


class _Con:
    def __init__(self, raw, db: str):
        self.raw, self.db = raw, db


class MySQL(Engine):
    name = "mysql"
    repo = "mysql/mysql-server"
    nondet = re.compile(r"\b(rand|uuid|uuid_short|now|sysdate|curdate|curtime|current_(timestamp|time|date|user)|utc_\w+|"
                        r"unix_timestamp|connection_id|last_insert_id|row_count|found_rows|database|user|version|sleep|"
                        r"any_value|group_concat|json_arrayagg|json_objectagg|benchmark|get_lock)\b", re.I)
    config_stmt = re.compile(r"^\s*SET\s+SESSION\s+optimizer_switch\s*=", re.I)
    edges = MYSQL_EDGES
    BASE = ["SET SESSION max_execution_time=20000", "SET SESSION sql_mode=DEFAULT"]

    def _raw(self, db=None):
        import pymysql
        return pymysql.connect(host=os.environ.get("MYSQL_HOST", "127.0.0.1"), port=int(os.environ.get("MYSQL_PORT", "3306")),
                               user=os.environ.get("MYSQL_USER", "fuzz"), password=os.environ.get("MYSQL_PASSWORD", "fuzz"),
                               autocommit=True, database=db, connect_timeout=10, read_timeout=60)

    def healthy(self):
        try:
            self._raw().close()
            return True
        except Exception:
            return False

    def connect(self, pre):
        db = f"f{os.getpid()}_{next(_seq)}"
        admin = self._raw()
        try:
            admin.cursor().execute(f"CREATE DATABASE {db}")
        finally:
            admin.close()
        con = _Con(self._raw(db), db)
        k = con.raw.cursor()
        for s in self.BASE + [s.strip().rstrip(";") for s in pre]:
            k.execute(s)
        return con

    def execute(self, con, sql):
        k = con.raw.cursor()
        k.execute(sql)
        return list(k.fetchall()) if k.description else []

    def close(self, con):
        try:
            con.raw.close()
        except Exception:
            pass
        try:
            admin = self._raw()
            admin.cursor().execute(f"DROP DATABASE IF EXISTS {con.db}")
            admin.close()
        except Exception:
            pass

    def classify(self, exc):
        code = exc.args[0] if getattr(exc, "args", None) and isinstance(exc.args[0], int) else None
        m = str(exc).lower()
        if code in (2006, 2013) or "lost connection" in m or "server has gone away" in m:
            return "fatal"                             # the server crashed or dropped the session
        if code == 1815 or "internal error" in m or "assertion" in m:
            return "internal"
        return "err"

    def error_text(self, exc):
        return re.sub(r"\bf\d+_\d+\b", "<db>", " ".join(str(exc).split()))

    def version(self):
        c = self._raw()
        try:
            k = c.cursor()
            k.execute("SELECT version()")
            return k.fetchone()[0]
        finally:
            c.close()

    def switches(self) -> dict[str, str]:
        c = self._raw()
        try:
            k = c.cursor()
            k.execute("SELECT @@optimizer_switch")
            return dict(kv.split("=") for kv in k.fetchone()[0].split(","))
        finally:
            c.close()

    def plan(self, con, sql):
        try:
            k = con.raw.cursor()
            k.execute("EXPLAIN FORMAT=TREE " + sql)
            text = k.fetchone()[0]
        except Exception:
            return None
        ops, full = [], []
        for ln in text.splitlines():
            if not ln.strip():
                continue
            depth = len(ln) - len(ln.lstrip())
            body = re.sub(r"\s*\(cost=[^)]*\)|\s*\(actual[^)]*\)", "", ln.strip().removeprefix("-> "))
            ops.append(f"{depth}:{re.split(r'[:(]| on | using ', body)[0].strip()}")
            full.append(f"{depth}:{re.sub(r'[0-9]+', 'N', body)}")
        return "|".join(ops), "|".join(full), text.lower()

    def configs(self, switch):
        cfgs = {"default": ([], True)}
        if switch:
            cfgs["switch_off"] = ([switch], True)
        return cfgs

    def all_off(self):
        flags = [f"{k}=off" for k, v in self.switches().items() if v == "on" and k not in _NOT_A_REWRITE]
        return [f"SET SESSION optimizer_switch='{','.join(flags)}'"]

    def switch_statement(self, target):
        if target.get("optimizer_switch"):
            return f"SET SESSION optimizer_switch='{target['optimizer_switch']}={target.get('value', 'off')}'"
        return ""
