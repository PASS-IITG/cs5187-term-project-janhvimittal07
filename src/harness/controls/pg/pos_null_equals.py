"""PostgreSQL POSITIVE control for the result oracle: transform_null_equals=on rewrites `x = NULL` into `x IS NULL`,
a real change of meaning, so the harness MUST report config_diff hits on the queries that compare with NULL
(the "switch" is turned ON in the switch_off configuration through off_value)."""
META = {"name": "pg_pos_null_equals", "target": {"setting": "transform_null_equals", "off_value": "on"},
        "description": "positive control: a setting that changes results must be reported"}


def generate(rng):
    rows = ",".join("(" + ("NULL" if rng.random() < 0.3 else str(rng.randint(0, 5))) + ")" for _ in range(rng.randint(3, 12)))
    return {"setup": ["CREATE TABLE t(a int)", f"INSERT INTO t VALUES {rows}"],
            "queries": ["SELECT a FROM t WHERE a = NULL", "SELECT count(*) FROM t WHERE a = NULL OR a > 3",
                        f"SELECT a FROM t WHERE a = {rng.randint(0, 5)}"]}
