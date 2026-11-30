"""TiDB through the MySQL protocol (pymysql), one fresh database per connection.

A server must be running (TIDB_HOST / TIDB_PORT, default 127.0.0.1:4000); for fuzzing, a standalone server is enough:
    tidb-server -store unistore -path "" -P 4000 -status 10080
Fuzz the master nightly only (tiup mirror tidb-<version>.pre-nightly-linux-amd64.tar.gz): a release lags master by
months, and a hit that master already fixes is not a finding (a v8.5.8 hit was pingcap/tidb#66833, fixed on master).

Switches. A logical optimizer rule is turned off by name through mysql.opt_rule_blacklist
(target {"rule_blacklist": "predicate_push_down"}); session variables work as settings
(target {"setting": "tidb_opt_...", "off_value": "OFF"}). The blacklist is GLOBAL to the server, while the judge keeps
the default and the switched-off connection open together and reads both plans later, so this engine puts the
blacklist into the state a connection needs before every statement and plan on it, holding a per-server lock file for the
statement, so several harness processes can share a server. Anything else that changes the blacklist (a manual session)
must not run against a server a harness process is using.
"""
from __future__ import annotations

import contextlib
import itertools
import os
import re
import tempfile

from .base import Engine

_BLACKLIST = "-- tidb rule_blacklist: "          # prefix of the pseudo-statement switch_statement returns for a rule
_seq = itertools.count()


# logical rules that mysql.opt_rule_blacklist can switch off (optRuleList in pkg/planner/core/optimizer.go at master
# 51945ff0b9, 2026-11-30). Not in the list: the full-text resolvers and resolve_expand (needed to plan their features at
# all) and the two statistics hook points (not rewrites). Expression folding during plan building has no switch.
RULES = ["generate_column_substitute", "column_prune", "result_reorder", "build_keys", "decorrelate", "semi_join_rewrite",
         "aggregation_eliminate", "skew_distinct_agg_rewrite", "projection_eliminate", "max_min_eliminate",
         "constant_propagation", "predicate_push_down", "join_key_type_cast", "outer_join_eliminate", "partition_processor",
         "aggregation_push_down", "derive_topn_from_window", "predicate_simplification", "topn_push_down",
         "order_aware_join_reorder", "join_reorder", "outer_join_to_semi_join", "correlate", "push_down_sequence",
         "union_all_eliminate_dual_item", "eliminate_empty_selection"]


# literals at the limits of MySQL/TiDB types (default sql_mode is strict: out-of-range INSERTs fail, comparisons do not)
EDGES = {
    "TINYINT": ("-128", "127", "-127", "126", "0", "-1", "1", "NULL"),
    "TINYINT UNSIGNED": ("0", "255", "254", "1", "NULL"),
    "INT": ("-2147483648", "2147483647", "-2147483647", "2147483646", "0", "-1", "NULL"),
    "INT UNSIGNED": ("0", "4294967295", "4294967294", "NULL"),
    "BIGINT": ("-9223372036854775808", "9223372036854775807", "-9223372036854775807", "9223372036854775806", "0", "-1", "NULL"),
    "BIGINT UNSIGNED": ("0", "18446744073709551615", "18446744073709551614", "9223372036854775808", "9223372036854775807", "NULL"),
    "DOUBLE": ("1.7976931348623157e308", "-1.7976931348623157e308", "2.2250738585072014e-308", "4.9e-324", "-0.0", "0.0",
               "0.1", "1e15", "9007199254740993", "NULL"),
    "FLOAT": ("3.402823466e38", "-3.402823466e38", "1.175494351e-38", "-0.0", "0.1", "NULL"),
    "DECIMAL(65,30)": ("99999999999999999999999999999999999.999999999999999999999999999999",
                       "-99999999999999999999999999999999999.999999999999999999999999999999",
                       "0.000000000000000000000000000001", "-0.000000000000000000000000000001", "0", "NULL"),
    "DECIMAL(10,2)": ("99999999.99", "-99999999.99", "0.01", "-0.01", "0.00", "NULL"),
    "DATE": ("'1000-01-01'", "'9999-12-31'", "'1970-01-01'", "'2000-02-29'", "'0001-01-01'", "NULL"),
    "DATETIME(6)": ("'1000-01-01 00:00:00.000000'", "'9999-12-31 23:59:59.999999'", "'1970-01-01 00:00:00'",
                    "'2000-02-29 23:59:59.5'", "NULL"),
    "TIMESTAMP(6)": ("'1970-01-01 00:00:01.000000'", "'2038-01-19 03:14:07.999999'", "'2000-01-01 00:00:00'", "NULL"),
    "TIME(6)": ("'-838:59:59.000000'", "'838:59:59.000000'", "'00:00:00'", "'-00:00:01'", "'23:59:59.999999'", "NULL"),
    "YEAR": ("1901", "2155", "0", "2000", "NULL"),
    "VARCHAR(20)": ("''", "' '", "'a '", "'A'", "'a'", "'\\\\'", "'%'", "'_'", "'0'", "'-0'", "'1e3'", "NULL"),
    "BIT(8)": ("b'0'", "b'11111111'", "b'10000000'", "NULL"),
    "JSON": ("'null'", "'{}'", "'[]'", "'0'", "'\"\"'", "'[1, \"1\", null]'", "NULL"),
    "ENUM('a','b','')": ("'a'", "'b'", "''", "NULL"),
}


class _Con:
    def __init__(self, raw, db: str, rules: frozenset):
        self.raw, self.db, self.rules = raw, db, rules


class TiDB(Engine):
    name = "tidb"
    repo = "pingcap/tidb"
    nondet = re.compile(r"\b(rand|uuid|uuid_short|now|sysdate|curdate|curtime|current_(timestamp|time|date|user)|utc_\w+|"
                        r"unix_timestamp|connection_id|last_insert_id|row_count|found_rows|database|user|version|tidb_\w+|"
                        r"sleep|any_value|group_concat|json_arrayagg|json_objectagg|approx_\w+|bit_\w+_agg)\b", re.I)
    config_stmt = re.compile(r"^\s*(" + re.escape(_BLACKLIST) + r"|SET\s+SESSION\s+tidb_\w+\s*=)", re.I)
    edges = EDGES
    BASE = ["SET SESSION max_execution_time=20000", "SET SESSION tidb_mem_quota_query=1073741824"]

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

    @contextlib.contextmanager
    def _rules(self, k, rules: frozenset):
        """Hold the server's lock and make its blacklist exactly `rules` for the statement run inside. The state is read
        from the table each time (another process may have changed it; a restarted server has an empty one)."""
        import fcntl
        host, port = os.environ.get("TIDB_HOST", "127.0.0.1"), os.environ.get("TIDB_PORT", "4000")
        with open(os.path.join(tempfile.gettempdir(), f"tidb-blacklist-{host}-{port}.lock"), "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                k.execute("SELECT name FROM mysql.opt_rule_blacklist")
                if frozenset(r[0] for r in k.fetchall()) != rules:
                    k.execute("DELETE FROM mysql.opt_rule_blacklist")
                    for r in sorted(rules):
                        k.execute("INSERT INTO mysql.opt_rule_blacklist VALUES (%s)", (r,))
                    k.execute("ADMIN RELOAD opt_rule_blacklist")
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    # --- execution
    def connect(self, pre):
        # a statement split out of a hit script keeps its ';' ("predicate_push_down;" is no rule: the blacklist would silently
        # do nothing and the replay would compare default with default)
        rules = frozenset(r.strip() for s in pre if s.startswith(_BLACKLIST) for r in s[len(_BLACKLIST):].strip().rstrip(";").split(","))
        db = f"f{os.getpid()}_{next(_seq)}"
        admin = self._raw()
        try:
            admin.cursor().execute(f"CREATE DATABASE {db}")
        finally:
            admin.close()
        con = _Con(self._raw(db), db, rules)
        k = con.raw.cursor()
        for s in self.BASE + [s for s in pre if not s.startswith(_BLACKLIST)]:
            k.execute(s)
        return con

    def execute(self, con, sql):
        k = con.raw.cursor()
        with self._rules(k, con.rules):
            k.execute(sql)
            return list(k.fetchall()) if k.description else []

    def close(self, con):
        if con.rules:                                  # never leave a rule switched off for the next user of the server
            try:
                with self._rules(con.raw.cursor(), frozenset()):
                    pass
            except Exception:
                pass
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
            return "fatal"                             # the server died or dropped the session
        if "runtime error" in m or "panic" in m or "internal error" in m or "index out of range" in m or "nil pointer" in m:
            return "internal"
        return "err"

    def error_text(self, exc):
        return re.sub(r"\bf\d+_\d+\b", "<db>", " ".join(str(exc).split()))       # each connection has its own database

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
            k = con.raw.cursor()
            with self._rules(k, con.rules):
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

    def all_off(self):
        return [_BLACKLIST + r for r in RULES]

    def human_statement(self, stmt):
        if stmt.startswith(_BLACKLIST):
            rules = ", ".join(f"('{r.strip()}')" for r in stmt[len(_BLACKLIST):].split(","))
            return f"INSERT INTO mysql.opt_rule_blacklist VALUES {rules};\nADMIN RELOAD opt_rule_blacklist"
        return stmt

    def switch_statement(self, target):
        if target.get("rule_blacklist"):
            return _BLACKLIST + target["rule_blacklist"]
        if target.get("setting"):
            return f"SET SESSION {target['setting']}={target.get('off_value', 'OFF')}"
        return ""
