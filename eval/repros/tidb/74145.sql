CREATE TABLE t1(id INT PRIMARY KEY, k INT);
CREATE TABLE t2(id INT PRIMARY KEY, k INT, a INT, KEY ix0(((a IS NULL))));
INSERT INTO t1 VALUES (1, NULL);

SELECT (t2.a IS NULL) FROM t1 LEFT JOIN t2 ON t1.k = t2.k;                          -- NULL
SELECT t1.id FROM t1 LEFT JOIN t2 ON t1.k = t2.k WHERE (t2.a IS NULL) = 1;          -- empty
SELECT t1.id FROM t1 LEFT JOIN t2 IGNORE INDEX (ix0) ON t1.k = t2.k WHERE (t2.a IS NULL) = 1;  -- 1
