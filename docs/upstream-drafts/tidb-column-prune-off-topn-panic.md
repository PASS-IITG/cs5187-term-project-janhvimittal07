# FILED as pingcap/tidb#73977 (2026-12-01): `index out of range` panic for `ORDER BY NULL, a, id LIMIT n` in a derived table when `column_prune` is disabled

Target: pingcap/tidb. Found by the rule-targeted hunt `tidb1` (target rule `column_prune`, round 1) on 2026-12-01;
minimized by hand on an isolated server. Upstream search (2026-12-01): no matching issue.
Severity note: needs `column_prune` in `mysql.opt_rule_blacklist` (a documented admin feature); the default configuration
returns the correct result. Decide with the user whether to file.

```sql
CREATE TABLE t(id INT PRIMARY KEY, a VARCHAR(5));
INSERT INTO t VALUES (1, NULL), (2, 'b');
INSERT INTO mysql.opt_rule_blacklist VALUES ('column_prune');
ADMIN RELOAD opt_rule_blacklist;
SELECT COUNT(*) FROM (SELECT a FROM t ORDER BY NULL, a, id LIMIT 2) x;
-- expected: 2
-- actual:   ERROR 1105 (HY000): runtime error: index out of range [1] with length 0
```

* Needs a constant first sort key (`NULL`), then two more keys of which one (`id`) is not in the select list, and `LIMIT`
  (TopN). `ORDER BY NULL, a` or `ORDER BY a, id` work; an INT `a` works; VARCHAR and ENUM `a` fail.
* Also with all logical rules blacklisted. Without the blacklist: correct result.
* TiDB master nightly v9.0.0-beta.2.pre-2740-g8024cc8885 (2026-12-01), unistore.

## Filed

pingcap/tidb#73977, 2026-12-01. Simplest form: `SELECT a FROM t ORDER BY NULL, a, id` (no LIMIT needed). Related: #53692, whose reproducer no longer fails on 8024cc8885.
