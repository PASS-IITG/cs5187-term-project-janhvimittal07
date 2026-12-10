## Filed as pingcap/tidb#74530 (2026-12-10): decorrelated scalar COUNT subquery groups by the inner column's collation, not the comparison's

Found by: hunt `rq_direct` C1 (11 hits) and C3 (2 hits), plus `rq_nofeedback` C2, rule `decorrelate`. Confirmed by hand
2026-12-10 on TiDB nightly `5d20b5fc` (pinned). MySQL 26.10.0.1 (fresh server, default settings) gives the correct result.
`pkg/planner/core/rule_decorrelate.go` has no commits on master since 2026-12-02.
Duplicate search (GitHub pingcap/tidb, 2026-12-10): none for decorrelation. Same mechanism in the semi-join rewrite:
#73033 (open, `SEMI_JOIN_REWRITE()`). Related but different: #74270 (index join), #74157 (Apply cache).

### 1. Minimal reproduce step

```sql
CREATE TABLE o (s VARCHAR(10) COLLATE utf8mb4_bin);
CREATE TABLE i (s VARCHAR(10) COLLATE utf8mb4_general_ci);
INSERT INTO o VALUES ('b');
INSERT INTO i VALUES ('b'), ('B');

SELECT (SELECT COUNT(*) FROM i WHERE i.s = o.s) FROM o;                           -- 2
SELECT (SELECT /*+ NO_DECORRELATE() */ COUNT(*) FROM i WHERE i.s = o.s) FROM o;   -- 1
SELECT COUNT(*) FROM o JOIN i ON i.s = o.s;                                       -- 1

-- the mirrored case returns two rows for a one-row table
CREATE TABLE u1 (id INT, s VARCHAR(20) COLLATE utf8mb4_general_ci);
CREATE TABLE u2 (id INT PRIMARY KEY, s VARCHAR(20) COLLATE utf8mb4_bin);
INSERT INTO u1 VALUES (1, 'a');
INSERT INTO u2 VALUES (12, 'a'), (13, 'A');
SELECT u1.id, (SELECT COUNT(*) FROM u2 WHERE u2.s = u1.s COLLATE utf8mb4_general_ci) FROM u1;
```

### 2. What did you expect to see?

First query: `1`. `utf8mb4_bin` vs `utf8mb4_general_ci` compares with `utf8mb4_bin`, so only 'b' matches (the plain join and
the Apply plan agree). Last query: one row, `(1, 2)`: the explicit `COLLATE utf8mb4_general_ci` matches 'a' and 'A'.

### 3. What did you see instead?

First query: `2`. Last query: two rows, `(1, 1), (1, 1)`. The plan aggregates the inner table grouped by `i.s` in the
column's own collation, then joins on the original comparison:

```
Projection   ifnull(Column#10, ?)
└─HashJoin   left outer join, equal:[eq(o.s, i.s)]
  ├─HashAgg(Build)   group by:i.s, funcs:count(...)
  │ └─TableReader ... TableFullScan
  └─TableReader(Probe) ... TableFullScan
```

With general_ci grouping, 'b' and 'B' fall into one group of count 2, which then matches 'b' in binary. With bin grouping
and a general_ci comparison, both groups match the outer row, duplicating it. Also with BIT_OR and with VARBINARY vs
general_ci (hunt cluster rq_direct C3). `NO_DECORRELATE()` or blacklisting `decorrelate` gives the correct result.

### 4. What is your TiDB version?

Release Version: v9.0.0-beta.2.pre-2755-g5d20b5fc6c, Git Commit Hash: 5d20b5fc6c415749b33f266cb935800c7bae2d77, built 2026-12-02 (nightly, unistore).
