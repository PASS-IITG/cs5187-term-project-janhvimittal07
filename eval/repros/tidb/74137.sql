CREATE TABLE t(id INT PRIMARY KEY, g INT, s VARCHAR(10));
INSERT INTO t VALUES (1, 1, '1'), (2, 1, '1.0'), (3, 1, '3');

SELECT g, sum(DISTINCT s), count(*) FROM t GROUP BY g;   -- 1, 4, 3
SELECT g, avg(DISTINCT s), count(*) FROM t GROUP BY g;   -- 1, 2, 3

SET SESSION tidb_opt_skew_distinct_agg = 1;
SELECT g, sum(DISTINCT s), count(*) FROM t GROUP BY g;   -- 1, 5, 3
SELECT g, avg(DISTINCT s), count(*) FROM t GROUP BY g;   -- 1, 1.6666666666666667, 3
