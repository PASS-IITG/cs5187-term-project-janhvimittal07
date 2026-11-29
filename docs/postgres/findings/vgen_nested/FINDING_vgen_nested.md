# PostgreSQL: NOT NULL virtual generated column + two-level partitioning -> wrong result at DEFAULT settings

Found by: pg3 (target plancat), NoREC oracle: `count(*) WHERE b IS NULL` = 0 vs `sum(CASE WHEN b IS NULL ...)` = 6.
Reproduces: 19.0 (tarball) and master 207b5293b8 (2026-11-20, 20devel).

Repro: vgen_nested.sql (this folder)

    CREATE TABLE top (k int NOT NULL, a int,
                      b int GENERATED ALWAYS AS (CASE WHEN a > 0 THEN a END) VIRTUAL NOT NULL) PARTITION BY LIST (k);
    CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k);
    CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS (a + 100) VIRTUAL) FOR VALUES IN (1);
    INSERT INTO top (k, a) VALUES (1, -1), (1, 5);
    SELECT a, b FROM top;                        -- (-1, NULL), (5, 5)
    SELECT count(*) FROM top WHERE b IS NULL;    -- 0  (plan: Result, One-Time Filter: false); should be 1
    SELECT count(*) FROM top WHERE b IS NULL OR a = 12345;   -- 1

constraint_exclusion: partition (default) -> 0, off -> 1, on -> 0. One level of partitioning: correct at the default.

Known context (NOT a new root cause): pgsql-hackers thread "Re: pgsql: Don't trust NOT NULL on virtual generated
columns of partitioned tables" (d8444163d2, in 19.0, does not fix this). Manu (2026-10-26, msg242949) reports the
same wrong result but only with constraint_exclusion = on; says the default gives the correct answer. A patch
(v1-v3, unmerged as of 2026-11-15) forbids divergent virtual expressions in partitions, including multi-level ones,
which would prevent this. New information here: with a sub-partitioned hierarchy the wrong result appears at the
DEFAULT setting. Suggested action: a short reply on that thread, not a new bug report.
