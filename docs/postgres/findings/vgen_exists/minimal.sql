DROP TABLE IF EXISTS vgx_p, vgx_t;
CREATE TABLE vgx_p (a int NOT NULL,
                    c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL)
  PARTITION BY LIST (a);
CREATE TABLE vgx_p0 PARTITION OF vgx_p (c GENERATED ALWAYS AS (a + 1) VIRTUAL) FOR VALUES IN (0);
INSERT INTO vgx_p (a) VALUES (0);            -- accepted: p0's expression gives c = 1
CREATE TABLE vgx_t (x int);
INSERT INTO vgx_t VALUES (0);
SELECT a, c FROM vgx_p;                      -- read through the parent: c is NULL
SELECT x,
       EXISTS (SELECT 1 FROM vgx_p p WHERE p.a = t.x AND p.c IS NOT NULL) AS exists_says,
       (SELECT count(*) FROM vgx_p p WHERE p.a = t.x AND p.c IS NOT NULL) AS count_says
FROM vgx_t t;                                -- 19.0 and master: exists_says = t, count_says = 0
EXPLAIN (COSTS OFF, VERBOSE)
SELECT EXISTS (SELECT 1 FROM vgx_p p WHERE p.a = t.x AND p.c IS NOT NULL) FROM vgx_t t;
