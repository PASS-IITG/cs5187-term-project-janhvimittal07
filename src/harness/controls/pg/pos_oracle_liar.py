"""PostgreSQL POSITIVE control for TLP / NoREC: a predicate function declared IMMUTABLE that is in fact random. Each
evaluation of the query's own WHERE answers differently, so the partitions of TLP and the two NoREC forms cannot agree:
the oracles MUST report tlp_diff / norec_diff. (No configuration switch: the configuration differential sees nothing
reliable here, only the new oracles do.)"""
META = {"name": "pg_pos_oracle_liar", "target": {}, "description": "positive control: TLP/NoREC detect inconsistent predicates"}


def generate(rng):
    n = rng.randint(30, 60)
    return {"setup": ["CREATE FUNCTION liar(x int) RETURNS boolean LANGUAGE plpgsql IMMUTABLE AS $$ BEGIN RETURN x IS NOT NULL AND (x + (random() * 10)::int) % 2 = 0; END $$",
                      "CREATE TABLE t(a int, b int)",
                      f"INSERT INTO t SELECT g, g % 7 FROM generate_series(1, {n}) g"],
            "queries": ["SELECT a, b FROM t WHERE liar(a)", "SELECT b, count(*) FROM t WHERE liar(a) GROUP BY b"]}
