"""TiDB through the MySQL protocol (pymysql), one fresh database per connection.

A server must be running (TIDB_HOST / TIDB_PORT, default 127.0.0.1:4000); for fuzzing, a standalone server is enough:
    tidb-server -store unistore -path "" -P 4000 -status 10080
Fuzz the master nightly only (tiup mirror tidb-<version>.pre-nightly-linux-amd64.tar.gz): a release lags master by
months, and a hit that master already fixes is not a finding (a v8.5.8 hit was pingcap/tidb#66833, fixed on master).

Switches. A logical optimizer rule is turned off by name through mysql.opt_rule_blacklist
(target {"rule_blacklist": "predicate_push_down"}); session variables work as settings
(target {"setting": "tidb_opt_...", "off_value": "OFF"}). The blacklist is GLOBAL to the server, while the judge keeps
the default and the switched-off connection open together and reads both plans later, so this engine puts the
blacklist into the state a connection needs before every statement on it. Only one worker may use a server at a time.
"""
from __future__ import annotations

import itertools
import os
import re

from .base import Engine

_BLACKLIST = "-- tidb rule_blacklist: "          # prefix of the pseudo-statement switch_statement returns for a rule
_seq = itertools.count()


class _Con:
    def __init__(self, raw, db: str, rules: frozenset):
        self.raw, self.db, self.rules = raw, db, rules


class TiDB(Engine):
    name = "tidb"
    repo = "pingcap/tidb"
    nondet = re.compile(r"\b(rand|uuid|uuid_short|now|sysdate|curdate|curtime|current_(timestamp|time|date|user)|utc_\w+|"
                        r"unix_timestamp|connection_id|last_insert_id|row_count|found_rows|database|user|version|tidb_\w+|"
                        r"sleep|any_value|group_concat|json_arrayagg|json_objectagg|approx_\w+|bit_\w+_agg)\b", re.I)
    BASE = ["SET SESSION max_execution_time=20000", "SET SESSION tidb_mem_quota_query=1073741824"]

    def __init__(self):
        self._active: frozenset | None = None      # blacklist currently loaded in the server (None: unknown)

    # --- server
    def _raw(self, db=None):
        import pymysql
        return pymysql.connect(host=os.environ.get("TIDB_HOST", "127.0.0.1"), port=int(os.environ.get("TIDB_PORT", "4000")),
                               user="root", autocommit=True, database=db, connect_timeout=10, read_timeout=60)

    def healthy(self):
        try:
            self._raw().close()
            return True
        except Exception:
            return False

    def _set_blacklist(self, rules: frozenset) -> None:
        if rules == self._active:
            return
        c = self._raw()
        try:
            k = c.cursor()
            k.execute("DELETE FROM mysql.opt_rule_blacklist")
            for r in sorted(rules):
                k.execute("INSERT INTO mysql.opt_rule_blacklist VALUES (%s)", (r,))
            k.execute("ADMIN RELOAD opt_rule_blacklist")
        finally:
            c.close()
        self._active = rules

    # --- execution
    def connect(self, pre):
        rules = frozenset(s[len(_BLACKLIST):].strip() for s in pre if s.startswith(_BLACKLIST))
        db = f"f{os.getpid()}_{next(_seq)}"
        admin = self._raw()
        try:
            admin.cursor().execute(f"CREATE DATABASE {db}")
        finally:
            admin.close()
        con = _Con(self._raw(db), db, rules)
        self._set_blacklist(rules)
        k = con.raw.cursor()
        for s in self.BASE + [s for s in pre if not s.startswith(_BLACKLIST)]:
            k.execute(s)
        return con

    def execute(self, con, sql):
        self._set_blacklist(con.rules)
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
        if con.rules:                                  # never leave a rule switched off for the next user of the server
            try:
                self._set_blacklist(frozenset())
            except Exception:
                self._active = None

    def classify(self, exc):
        code = exc.args[0] if getattr(exc, "args", None) and isinstance(exc.args[0], int) else None
        m = str(exc).lower()
        if code in (2006, 2013) or "lost connection" in m or "server has gone away" in m:
            return "fatal"                             # the server died or dropped the session
        if "runtime error" in m or "panic" in m or "internal error" in m or "index out of range" in m or "nil pointer" in m:
            return "internal"
        return "err"

    def version(self):
        c = self._raw()
        try:
            k = c.cursor()
            k.execute("SELECT tidb_version()")
            return k.fetchone()[0].splitlines()[0].split(":")[-1].strip()
        finally:
            c.close()

    # --- plans
    def plan(self, con, sql):
        try:
            self._set_blacklist(con.rules)
            k = con.raw.cursor()
            k.execute("EXPLAIN FORMAT='brief' " + sql)
            rows = k.fetchall()
        except Exception:
            return None
        ops, full = [], []
        for r in rows:
            depth = len(r[0]) - len(r[0].lstrip("─│└├ "))
            op = r[0].strip("─│└├ ")
            ops.append(f"{depth}:{op}")
            full.append(f"{depth}:{op}{{{re.sub(r'[0-9]+', 'N', str(r[4]))}}}")
        return "|".join(ops), "|".join(full), " ".join(str(x) for r in rows for x in r).lower()

    # --- configurations
    def configs(self, switch):
        cfgs = {"default": ([], True),
                "concurrency1": (["SET SESSION tidb_executor_concurrency=1"], True)}
        if switch:
            cfgs["switch_off"] = ([switch], True)
        return cfgs

    def switch_statement(self, target):
        if target.get("rule_blacklist"):
            return _BLACKLIST + target["rule_blacklist"]
        if target.get("setting"):
            return f"SET SESSION {target['setting']}={target.get('off_value', 'OFF')}"
        return ""
