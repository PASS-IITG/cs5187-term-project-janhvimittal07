"""DuckDB POSITIVE control for TLP / NoREC (SLDF_ORACLES=1): a macro that hides random() behind a harmless name, so each
evaluation of the query's own WHERE answers differently; the oracles MUST report tlp_diff / norec_diff."""
META = {"name": "duck_oracle_pos_liar", "target": {}, "description": "positive control for the semantic oracles"}


def generate(rng):
    n = rng.randint(30, 60)
    return {"setup": ["CREATE MACRO liar(x) AS x IS NOT NULL AND (x + CAST(floor(random() * 10) AS INTEGER)) % 2 = 0",
                      "CREATE TABLE t(a INTEGER, b INTEGER)", f"INSERT INTO t SELECT i, i % 7 FROM range({n}) r(i)"],
            "queries": ["SELECT a, b FROM t WHERE liar(a)", "SELECT b, count(*) FROM t WHERE liar(a) GROUP BY b"]}
