# RELATED to #122048 (not filed; same BIT-vs-string materialized-IN cause): IN subquery over MAX(bit_col) ... GROUP BY returns NULL instead of 0/1 (subquery materialization)

Found by hunt mysql4d (target `materialization`), 2026-12-11. Verified on a freshly initialised MySQL 26.10.0.1 release
server (port 3308, new data dir, stock globals). Dup check: bugs.mysql.com search was down; web search found only old,
fixed materialization/NULL bugs (#52329, #24420, #46548) and #121188 (UNION/RIGHT JOIN, no BIT). Recheck before filing.

```sql
CREATE TABLE o (id INT PRIMARY KEY, s VARCHAR(30));
INSERT INTO o VALUES (1,'1'),(2,'0');
CREATE TABLE i (id INT PRIMARY KEY, v BIT(8), g INT);
INSERT INTO i VALUES (10, 1, 0);
SELECT o.s IN (SELECT MAX(v) FROM i GROUP BY g) FROM o ORDER BY id;
-- actual (default optimizer_switch): NULL, NULL
-- expected: 1, 0   (what SET optimizer_switch='materialization=off' or 'subquery_to_derived=on' returns,
--                    and what the same subquery without GROUP BY, or with INT instead of BIT(8), returns)
```

The subquery returns one non-NULL row, so `IN` cannot be NULL. Plan (default): `Index lookup on <materialized_subquery>
using <hash_distinct_key> (<hash_field> = hash(o.s))` over `Aggregate using temporary table`. Same result for latin1 and
utf8mb4 outer column. Not yet checked on the mysql-server trunk.
