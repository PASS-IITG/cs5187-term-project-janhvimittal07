"""EDGES for PostgreSQL generators: type name -> SQL literals at the limits of that type (same role as harness/edge_values.py).

Every literal is checked against the running server by `python harness/engines/pg_edges.py check`; a literal the server
rejects is a bug in this table, not a finding.
"""
from __future__ import annotations

EDGES: dict[str, tuple[str, ...]] = {
    "SMALLINT": ("(-32768)::smallint", "(-32767)::smallint", "32766::smallint", "32767::smallint", "0::smallint", "1::smallint", "(-1)::smallint"),
    "INTEGER": ("(-2147483648)::integer", "(-2147483647)::integer", "2147483646::integer", "2147483647::integer", "0::integer", "1::integer", "(-1)::integer"),
    "BIGINT": ("(-9223372036854775808)::bigint", "(-9223372036854775807)::bigint", "9223372036854775806::bigint", "9223372036854775807::bigint",
               "0::bigint", "1::bigint", "(-1)::bigint"),
    "NUMERIC": ("'NaN'::numeric", "'Infinity'::numeric", "'-Infinity'::numeric", "0::numeric", "(-0.0)::numeric", "0.000000000000000001::numeric",
                "99999999999999999999999999999999999999::numeric", "1e-130::numeric", "1.5::numeric", "(-1.5)::numeric", "2.5::numeric"),
    "NUMERIC(10,2)": ("99999999.99::numeric(10,2)", "(-99999999.99)::numeric(10,2)", "0.01::numeric(10,2)", "0.005::numeric(10,3)", "0::numeric(10,2)"),
    "REAL": ("'NaN'::real", "'Infinity'::real", "'-Infinity'::real", "'-0'::real", "0::real", "3.4028235e38::real", "1.17549435e-38::real", "1.4e-45::real"),
    "DOUBLE PRECISION": ("'NaN'::double precision", "'Infinity'::double precision", "'-Infinity'::double precision", "'-0'::double precision",
                         "0::double precision", "1.7976931348623157e308::double precision", "2.2250738585072014e-308::double precision",
                         "5e-324::double precision", "9007199254740993::double precision"),
    "BOOLEAN": ("true", "false", "NULL::boolean"),
    "TEXT": ("''", "'a'", "'A'", "' '", "'a '", "'%'", "'_'", "'\\'", "E'\\n'", "'ß'", "'ǅ'", "repeat('x', 3000)"),
    "VARCHAR(3)": ("''::varchar(3)", "'abc'::varchar(3)", "'ab '::varchar(3)"),
    "CHAR(3)": ("''::char(3)", "'a'::char(3)", "'abc'::char(3)", "'a  '::char(3)"),
    "BYTEA": ("''::bytea", "'\\x00'::bytea", "'\\xffffffff'::bytea", "'abc'::bytea"),
    "DATE": ("'infinity'::date", "'-infinity'::date", "'5874897-12-31'::date", "'4713-01-01 BC'::date", "'2000-01-01'::date",
             "'1970-01-01'::date", "'2024-02-29'::date", "'0001-01-01'::date", "'0001-12-31 BC'::date"),
    "TIMESTAMP": ("'infinity'::timestamp", "'-infinity'::timestamp", "'294276-12-31 23:59:59.999999'::timestamp", "'4713-01-01 00:00:00 BC'::timestamp",
                  "'2000-01-01 00:00:00'::timestamp", "'1970-01-01 00:00:00'::timestamp", "'2024-02-29 23:59:59.999999'::timestamp"),
    "TIMESTAMPTZ": ("'infinity'::timestamptz", "'-infinity'::timestamptz", "'294276-12-31 23:59:59.999999+00'::timestamptz",
                    "'4713-01-01 00:00:00+00 BC'::timestamptz", "'2000-01-01 00:00:00+00'::timestamptz", "'2024-03-31 01:30:00+00'::timestamptz"),
    "TIME": ("'00:00:00'::time", "'24:00:00'::time", "'23:59:59.999999'::time", "'12:00:00'::time"),
    "TIMETZ": ("'00:00:00+1559'::timetz", "'24:00:00-1559'::timetz", "'12:00:00+00'::timetz"),
    "INTERVAL": ("'0'::interval", "'1 month'::interval", "'30 days'::interval", "'-1 month'::interval", "'infinity'::interval", "'-infinity'::interval",
                 "'178000000 years'::interval", "'1 microsecond'::interval", "'1 day -24 hours'::interval"),
    "UUID": ("'00000000-0000-0000-0000-000000000000'::uuid", "'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid"),
    "JSONB": ("'null'::jsonb", "'{}'::jsonb", "'[]'::jsonb", "'{\"a\": null}'::jsonb", "'[1, \"1\", 1.0]'::jsonb", "'1e1000'::jsonb"),
    "INT4RANGE": ("'empty'::int4range", "'(,)'::int4range", "'[1,1]'::int4range", "'[-2147483648,2147483647)'::int4range"),
    "INTEGER[]": ("'{}'::integer[]", "'{NULL}'::integer[]", "'{1,NULL,3}'::integer[]", "'[0:1]={1,2}'::integer[]", "'{{1,2},{3,4}}'::integer[]"),
}


def check() -> int:
    import psycopg
    from engines import postgres
    bad = 0
    with psycopg.connect(postgres.DSN, autocommit=True) as c:
        for k, vals in EDGES.items():
            for v in vals:
                try:
                    c.execute(f"SELECT ({v})::text").fetchall()
                except Exception as e:      # noqa: BLE001
                    bad += 1
                    print(f"REJECTED {k}: {v}: {' '.join(str(e).split())[:120]}")
    print(f"{sum(map(len, EDGES.values()))} literals, {bad} rejected")
    return bad


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.exit(1 if check() else 0)
