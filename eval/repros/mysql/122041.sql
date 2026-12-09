CREATE TABLE t1(id INT PRIMARY KEY, k INT);
CREATE TABLE t2(id INT PRIMARY KEY, k VARCHAR(20), v INT);
INSERT INTO t1 VALUES (3, -1);
SET SESSION optimizer_switch = 'subquery_to_derived=off';
SELECT t1.id, (SELECT BIT_OR(t2.v) FROM t2 WHERE t2.k = t1.k) AS s FROM t1;
SET SESSION optimizer_switch = 'subquery_to_derived=on';
SELECT t1.id, (SELECT BIT_OR(t2.v) FROM t2 WHERE t2.k = t1.k) AS s FROM t1;
