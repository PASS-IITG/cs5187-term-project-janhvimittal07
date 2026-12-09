CREATE TABLE t(id INT PRIMARY KEY, a VARCHAR(5));
INSERT INTO t VALUES (1, NULL), (2, 'b');
INSERT INTO mysql.opt_rule_blacklist VALUES ('column_prune');
ADMIN RELOAD opt_rule_blacklist;

SELECT a FROM t ORDER BY NULL, a, id;
SELECT COUNT(*) FROM (SELECT a FROM t ORDER BY NULL, a, id LIMIT 2) x;
