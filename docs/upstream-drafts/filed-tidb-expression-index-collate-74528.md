## Filed as pingcap/tidb#74528 (2026-12-10): expression index substituted for a comparison with a different COLLATE gives wrong results

Found by: hunt `rq_nocards` (rule `generate_column_substitute`), clusters C1-C4 (57 hits: `=`, `upper()/lower() =`, `LIKE`,
`<`/`>=`/`<>`). Confirmed by hand on 2026-12-10, TiDB nightly `5d20b5fc` (pinned). MySQL 26.10.0.1 gives the correct result.
Duplicate search (GitHub pingcap/tidb, 2026-12-10): none. Closest: #56560 (open; the opposite: an expression index is *not*
chosen because collations differ), #74145 (ours; outer join, not collation).

### 1. Minimal reproduce step

```sql
CREATE TABLE ti (id INT PRIMARY KEY, s VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin);
CREATE INDEX ix1 ON ti ((s = 'ss'));
CREATE TABLE tn (id INT PRIMARY KEY, s VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin);  -- same, no index
INSERT INTO ti VALUES (15, 'ß'), (16, 'SS'), (17, 'x');
INSERT INTO tn VALUES (15, 'ß'), (16, 'SS'), (17, 'x');

SELECT id, s = _utf8mb4'ss' COLLATE utf8mb4_unicode_ci FROM ti ORDER BY id;
SELECT id, s = _utf8mb4'ss' COLLATE utf8mb4_unicode_ci FROM tn ORDER BY id;
```

### 2. What did you expect to see?

Both queries: `(15, 1), (16, 1), (17, 0)`. Under `utf8mb4_unicode_ci`, 'ß' = 'ss' and 'SS' = 'ss' (MySQL 26.10 returns this for both).

### 3. What did you see instead?

`ti`: `(15, 0), (16, 0), (17, 0)`. `tn`: `(15, 1), (16, 1), (17, 0)`.
The comparison with an explicit `COLLATE utf8mb4_unicode_ci` is replaced by the hidden column of index `ix1`, which was
computed with the column's own `utf8mb4_bin`. Same in WHERE (`... = 0` returns all three rows instead of row 17), and with
`LIKE` and `<` expression indexes (checked by hand: `(s LIKE 'a%')` vs `s LIKE 'a%' COLLATE utf8mb4_general_ci` on 'A1';
`(s < 'b')` vs `s < 'b' COLLATE utf8mb4_general_ci` on 'B'). Turning off `generate_column_substitute`
(`mysql.opt_rule_blacklist`) gives the correct result.

### 4. What is your TiDB version?

Release Version: v9.0.0-beta.2.pre-2755-g5d20b5fc6c, Git Commit Hash: 5d20b5fc6c415749b33f266cb935800c7bae2d77, built 2026-12-02 (nightly, unistore). To check on the newest nightly before filing.
