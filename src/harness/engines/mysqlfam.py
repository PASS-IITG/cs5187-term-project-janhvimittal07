"""TiDB and MySQL adapters (both speak the MySQL protocol; executor: engines/myproto.py).

    SLDF_ENGINE=tidb  python harness/gen_runner.py run GEN.py     # TiDB master nightly (engines/tidb_nightly.py), port 4000
    SLDF_ENGINE=mysql python harness/gen_runner.py run GEN.py     # MySQL 26.10.0.1 release (engines/mysql_server.sh), port 3307

Switches: TiDB disables one logical rule by name through mysql.opt_rule_blacklist (server-global: the executor holds a
lock file for a configuration's whole run); MySQL flips one optimizer_switch flag per session. Connection settings:
SLDF_TIDB_HOST/PORT, SLDF_MY_HOST/PORT/USER/PASSWORD. Driver: pymysql in SLDF_MY_PY (default $FUZZ_WORK/.venv/bin/python).
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import types
from pathlib import Path

from engines import Engine
from engines.myproto import EXEC_CHILD

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("FUZZ_WORK", Path.home() / "cs5187"))
PY = os.environ.get("SLDF_MY_PY", str(WORK / ".venv" / "bin" / "python"))
BLACKLIST = "-- tidb rule_blacklist: "
CONN = {"tidb": {"host": os.environ.get("SLDF_TIDB_HOST", "127.0.0.1"), "port": int(os.environ.get("SLDF_TIDB_PORT", "4000")),
                 "user": "root", "password": ""},
        "mysql": {"host": os.environ.get("SLDF_MY_HOST", "127.0.0.1"), "port": int(os.environ.get("SLDF_MY_PORT", "3307")),
                  "user": os.environ.get("SLDF_MY_USER", "fuzz"), "password": os.environ.get("SLDF_MY_PASSWORD", "fuzz")}}
EXTRA = {"tidb": {"concurrency1": ["SET SESSION tidb_executor_concurrency = 1"]}, "mysql": {}}
RULES = ["generate_column_substitute", "column_prune", "result_reorder", "build_keys", "decorrelate", "semi_join_rewrite",
         "aggregation_eliminate", "skew_distinct_agg_rewrite", "projection_eliminate", "max_min_eliminate",
         "constant_propagation", "predicate_push_down", "join_key_type_cast", "outer_join_eliminate", "partition_processor",
         "aggregation_push_down", "derive_topn_from_window", "predicate_simplification", "topn_push_down",
         "order_aware_join_reorder", "join_reorder", "outer_join_to_semi_join", "correlate", "push_down_sequence",
         "union_all_eliminate_dual_item", "eliminate_empty_selection"]

# literals at the limits of MySQL / TiDB types (strict sql_mode: out-of-range INSERTs fail, comparisons do not)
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


def switch_tidb(target: dict) -> str:
    if target.get("rule_blacklist"):
        return BLACKLIST + target["rule_blacklist"]
    if target.get("setting"):
        return f"SET SESSION {target['setting']} = {target.get('off_value', 'OFF')}"
    return ""


def switch_mysql(target: dict) -> str:
    f = target.get("optimizer_switch")
    if f and f.replace("_", "").isalnum():
        return f"SET SESSION optimizer_switch = '{f}={target.get('value', 'off')}'"
    if target.get("setting") and target["setting"].replace("_", "").isalnum():   # controls: a setting that changes results
        return f"SET SESSION {target['setting']} = {target.get('off_value', 'OFF')}"
    return ""


def human(stmt: str) -> str:
    """A switch line as a person types it (the TiDB blacklist pseudo-statement made real)."""
    s = stmt.strip().rstrip(";")
    if s.startswith(BLACKLIST):
        rules = ", ".join(f"('{r.strip()}')" for r in s[len(BLACKLIST):].split(","))
        return f"INSERT INTO mysql.opt_rule_blacklist VALUES {rules};\nADMIN RELOAD opt_rule_blacklist"
    return s


def _prefix(name):
    def prefix(config: str, sw: str) -> str:
        if config == "switch_off" and sw:
            return ";\n".join(sw.split(";")) + ";\n"
        if config in EXTRA[name]:
            return ";\n".join(EXTRA[name][config]) + ";\n"
        return ""
    return prefix


_VOCAB: dict = {}


def _vocab(name):
    def vocab() -> set:
        if name not in _VOCAB:
            c = CONN[name]
            code = ("import pymysql,sys,json;c=json.loads(sys.argv[1]);k=pymysql.connect(**c).cursor();"
                    "k.execute('SELECT word FROM information_schema.keywords');print(' '.join(r[0] for r in k.fetchall()))")
            out = subprocess.run([PY, "-I", "-c", code, __import__("json").dumps(c)], capture_output=True, text=True, timeout=60).stdout
            _VOCAB[name] = {w.lower() for w in out.split()} | {"count", "sum", "min", "max", "avg", "coalesce", "ifnull", "cast"}
        return _VOCAB[name]
    return vocab


def _child_input(name):
    def child_input(payload: dict) -> dict:
        src = "" if os.environ.get("SLDF_ORACLES", "1") == "0" else (HERE.parent / "oracles.py").read_text()
        c = CONN[name]
        lock = os.path.join(tempfile.gettempdir(), f"tidb-blacklist-{c['host']}-{c['port']}.lock") if name == "tidb" else None
        return {**payload, "engine": name, "conn": c, "oracles_src": src, "lockfile": lock, "extra_configs": EXTRA[name]}
    return child_input


TIDB = Engine(name="tidb", python=PY, exec_child=EXEC_CHILD, switch=switch_tidb, prefix=_prefix("tidb"), vocab=_vocab("tidb"),
              notes={"child_input": _child_input("tidb"), "human": human})
MYSQL = Engine(name="mysql", python=PY, exec_child=EXEC_CHILD, switch=switch_mysql, prefix=_prefix("mysql"), vocab=_vocab("mysql"),
               notes={"child_input": _child_input("mysql"), "human": human})


_HEAD = {"tidb": """TiDB (MySQL-compatible SQL; the master nightly build). Set META["engine"] = "tidb". The engine runs every generated
query in up to 3 configurations (default; tidb_executor_concurrency=1; exactly the target logical rule switched OFF through
mysql.opt_rule_blacklist) and reports""",
         "mysql": """MySQL 26.10 (the newest release). Set META["engine"] = "mysql". The engine runs every generated query in 2
configurations (default; exactly the target optimizer_switch flag flipped: off, or on for a rewrite that is off by default)
and reports"""}
_METHOD = """You are the creative part of a differential fuzzer for @HEAD@ server crashes, internal errors (Go panics reported as
"runtime error", "index out of range", "nil pointer"), results that differ between configurations, and errors that only one
configuration raises. In addition, up to 3 deterministic queries per case are checked by two semantic oracles that need no switch:
TLP (the query's rows must equal the union of its partitions by a predicate p, NOT p and p IS NULL) and NoREC (count(*) ... WHERE w
must equal sum(CASE WHEN w THEN 1 ELSE 0 END) over the same FROM). So the WHERE clauses you write are themselves test inputs: put the
predicates the target works on (outer-join-nullable columns, IS [NOT] NULL, <=>, COALESCE/IFNULL, CASE, NOT, IN / NOT IN / EXISTS
subqueries, comparisons across types, type-limit constants) in WHERE, and keep the first 3 queries of each case deterministic and
without LIMIT. Your goal is a NEW bug in the target code.

Method:
1. READ the target's code with your Read/Grep tools (the card lists the files; for TiDB also the operator implementations the rule
   dispatches to). List the conditions under which the rewrite fires (every early return) and what it assumes about its input
   (nullability, types and collations, constants, uniqueness, correlation).
2. Form a concrete HYPOTHESIS: an assumption that some input breaks (a nullable column treated as non-null, a cast that changes a
   comparison, a constant at a type limit, a shared or mutated expression, a NULL-extended row, a correlated reference).
3. Generate queries that SATISFY the preconditions and push exactly at the hypothesis. Reach is measured: the plan must change when
   exactly the target is flipped (reach rate >= 30% or the generator is rejected).

Generator rules (the judge enforces these):
* MySQL SQL only (no PostgreSQL/DuckDB syntax): CREATE TABLE t(a INT, ...), indexes, PRIMARY KEY / UNIQUE / NOT NULL constraints.
  Each case runs in its own empty database. ONLY_FULL_GROUP_BY is on (select only grouped or aggregated columns).
* Constants: from the rows you inserted and from EDGES, a dict available in your program: EDGES["BIGINT UNSIGNED"],
  EDGES["DATETIME(6)"], EDGES["DOUBLE"], EDGES["DECIMAL(65,30)"], ... -> tuple of MySQL literals at the limits of that type; use
  the key as the column type. Available keys: {edge_keys}.
* Results must be deterministic: no LIMIT/OFFSET without a full ORDER BY, no rand/uuid/now/sysdate/connection_id/tidb_* functions,
  no any_value/group_concat/json_arrayagg, window ORDER BY keys must be unique, no files/network, no SET GLOBAL, no partitioned
  tables, no stored programs.
* Include NULLs, empty tables, duplicates and type-limit rows; keep tables small (< 50 rows) unless the rewrite needs more.
* Build SQL strings with f-strings or concatenation, never with % formatting. Every setup statement must succeed.
* Hard limits (over a limit the case is REJECTED): at most 200 setup statements, 40 queries per case, 20000 characters per query,
  20000 rows per result, a 20 s statement timeout.
* Contract: a plain Python file; only `import random` (also itertools, string, math, textwrap, functools, collections); no other
  imports, no open/exec/eval/getattr/type, no dunder access, NO class definitions, no try/except at top level. It must define
    META = {{"name": "{name}", "author_model": "{model}", "engine": "@ENG@", "target": {target},
            "hypothesis": "<one paragraph: what in the code you expect to break and why>",
            "preconditions": "<the conditions in the code your queries satisfy>",
            "description": "<one line>"}}
    def generate(rng):          # rng = random.Random(seed); pure and deterministic per seed; < 5 s per case
        return {{"setup": ["CREATE TABLE ...", "INSERT ..."], "queries": ["SELECT ...", ...]}}   # 2-6 queries per case
* Issues that are ALREADY KNOWN (do not aim at these exact shapes):
{known}

Output: ONLY the complete Python file in a single ```python fenced block. No explanation outside the block."""
METHOD = {e: _METHOD.replace("@HEAD@", _HEAD[e]).replace("@ENG@", e) for e in ("tidb", "mysql")}
