## Draft (not filed): NOT EXISTS + IN in WHERE returns duplicate rows (likely the same defect as #121026)

Found by: hunt `mysql4` (firstmatch candidate, which did not reproduce as found; shrinking it gave this default-settings repro).
Confirmed by hand on 2026-12-10, MySQL 26.10.0.1, default `optimizer_switch`.
#121026 (Verified) reports EXISTS + NOT EXISTS returning duplicates because duplicate weedout is dropped; this is the same
shape with IN instead of EXISTS. Suggested action: add as a comment on #121026 rather than a new report.

```sql
CREATE TABLE t1 (id INT PRIMARY KEY, a INT, b INT);
CREATE TABLE t2 (b INT);
CREATE TABLE t3 (b INT);
INSERT INTO t1 VALUES (5, NULL, 5);
INSERT INTO t2 VALUES (-1);
INSERT INTO t3 VALUES (5), (5);

SELECT t1.id FROM t1 WHERE NOT EXISTS (SELECT 1 FROM t2 WHERE t2.b = t1.a) AND t1.b IN (SELECT t3.b FROM t3);
-- actual: 5, 5   expected: 5   (IN alone, or IN with /*+ NO_SEMIJOIN() */, gives one row)
```
Plan: `Nested loop inner join` over `Nested loop antijoin` (t1, t2) and `t3`, with no duplicate removal.
