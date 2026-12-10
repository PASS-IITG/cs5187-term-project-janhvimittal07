## Filed as pingcap/tidb#74529 (2026-12-10): outer join elimination removes a LEFT JOIN below a window function, changing COUNT(*) OVER

Found by: hunts `rq_nocards` C5 (46 hits) and `rq_nofeedback` C3 (14 hits), rule `outer_join_eliminate`. Confirmed by hand
2026-12-10 on TiDB nightly `5d20b5fc` (pinned). MySQL 26.10.0.1 (fresh server, default settings) gives the correct result.
`pkg/planner/core/rule_join_elimination.go` has no commits on master since 2026-12-02.
Duplicate search (GitHub pingcap/tidb, 2026-12-10): none for window functions. Same mechanism through LIMIT: #74082 (ours,
open), #74080 (ours, closed). Prepared-statement variant with ROW_NUMBER: #74492 (different trigger: plan cache).

### 1. Minimal reproduce step

```sql
CREATE TABLE t1 (id INT PRIMARY KEY, a INT);
CREATE TABLE t2 (id INT PRIMARY KEY, a INT);
INSERT INTO t1 VALUES (1, 1);
INSERT INTO t2 VALUES (1, 1), (2, 1);

SELECT DISTINCT d.c FROM (SELECT COUNT(*) OVER (PARTITION BY t1.a + 0) AS c FROM t1 LEFT JOIN t2 ON t1.a = t2.a) d;
SELECT d.c FROM (SELECT COUNT(*) OVER (PARTITION BY t1.a + 0) AS c FROM t1 LEFT JOIN t2 ON t1.a = t2.a) d GROUP BY d.c;
```

### 2. What did you expect to see?

`2` for both. The LEFT JOIN yields two rows (t1's row matches both t2 rows), so `COUNT(*) OVER` is 2.

### 3. What did you see instead?

`1` for both. EXPLAIN shows no access to `t2` at all:

```
HashAgg
└─Shuffle
  └─Window
    └─Sort
      └─ShuffleReceiver
        └─Projection
          └─TableReader
            └─TableFullScan  table:t1
```

The join is removed because the DISTINCT / GROUP BY above only uses t1-side columns, but the window function between them
depends on how many rows the join produces. Without DISTINCT the result is correct (`2, 2`). It needs a PARTITION BY
*expression* (`t1.a + 0`, `t1.a * 1`, `t1.a DIV 2`); with `PARTITION BY t1.a` or `OVER ()` the result is correct.
Disabling `outer_join_eliminate` (`mysql.opt_rule_blacklist`) gives `2`.

### 4. What is your TiDB version?

Release Version: v9.0.0-beta.2.pre-2755-g5d20b5fc6c, Git Commit Hash: 5d20b5fc6c415749b33f266cb935800c7bae2d77, built 2026-12-02 (nightly, unistore).
