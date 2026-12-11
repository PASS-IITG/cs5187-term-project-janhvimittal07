# DUPLICATE of #122147 (not filed): IN subquery with a correlated `<=>` on the same column returns a NULL outer row (semijoin FirstMatch)

Found by hunt mysql4d (target `semijoin`, cluster C14), 2026-12-11. Verified on a freshly initialised MySQL 26.10.0.1
release server, default optimizer_switch. Dup check: web search found only 2008-2011 semijoin bugs (#45174, #45191,
#51457, #46556), all fixed; bugs.mysql.com search was down: recheck before filing.

```sql
CREATE TABLE t1 (id INT PRIMARY KEY, d INT);
CREATE TABLE t2 (id INT PRIMARY KEY, d INT, KEY(d));
INSERT INTO t1 VALUES (9, NULL), (1, 1);
INSERT INTO t2 VALUES (3, NULL), (4, 1);
SELECT t1.id FROM t1 WHERE t1.d IN (SELECT t2.d FROM t2 WHERE t2.d <=> t1.d);
-- actual: 1, 9      expected: 1   (semijoin=off returns 1)
SELECT t1.id, t1.d IN (SELECT t2.d FROM t2 WHERE t2.d <=> t1.d) FROM t1;
-- (9, NULL): the predicate the WHERE clause accepted is NULL for row 9
```

Plan: `Filter: (t1.d <=> t1.d)` over t1, then `Covering index lookup on t2 using d (d = t1.d)`. Equality propagation
replaced t2.d by t1.d inside the `<=>`, and the `=` lookup then matches the NULL key, so NULL = NULL is treated as true.
