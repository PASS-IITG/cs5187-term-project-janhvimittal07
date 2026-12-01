"""MySQL POSITIVE control for the result comparison: div_precision_increment=0 changes the scale of `/` results (7/3 is 2.3333
by default, 2 with 0), a real change of meaning, so the harness MUST report config_diff hits (as pg/pos_null_equals does)."""
META = {"name": "mysql_pos_div_precision", "engine": "mysql", "target": {"setting": "div_precision_increment", "off_value": "0"},
        "description": "positive control: a setting that changes results must be reported"}


def generate(rng):
    rows = ",".join("(" + str(rng.randint(1, 50)) + ")" for _ in range(rng.randint(3, 10)))
    return {"setup": ["CREATE TABLE t(a INT)", f"INSERT INTO t VALUES {rows}"],
            "queries": ["SELECT a / 3 FROM t", "SELECT sum(a) / 7 FROM t", f"SELECT a FROM t WHERE a / 3 > {rng.randint(1, 10)}"]}
