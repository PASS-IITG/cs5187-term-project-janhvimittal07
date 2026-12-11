# DUPLICATE of #121433 (not filed): join on columns with different collations loses rows when "range checked for each record" uses the index

Found by hunt mysql4d (clusters C13 duplicateweedout, C15 semijoin), 2026-12-11; reduced to a plain join. Verified on a
freshly initialised MySQL 26.10.0.1 release server, default settings. Dup check: web search found nothing; bugs.mysql.com
search was down: recheck before filing.

```sql
CREATE TABLE t1 (id INT PRIMARY KEY, s VARCHAR(20) COLLATE utf8mb4_0900_ai_ci, KEY(s));
CREATE TABLE i1 (id INT PRIMARY KEY, s VARCHAR(20) COLLATE utf8mb4_bin);
INSERT INTO t1 VALUES (3, 'a '), (11, 'a');
INSERT INTO i1 VALUES (23, 'a');
SELECT t1.id FROM i1 JOIN t1 ON t1.s = i1.s;                    -- actual: 11       expected: 3, 11
SELECT t1.id FROM t1 IGNORE INDEX(s) JOIN i1 ON t1.s = i1.s;    -- 3, 11
SELECT 'a ' COLLATE utf8mb4_bin = 'a';                          -- 1 (utf8mb4_bin is PAD SPACE)
```

The comparison is done in utf8mb4_bin (the _bin collation wins for the same character set), where 'a ' = 'a'. The plan is
`Index range scan on t1 (re-planned for each iteration)`: the per-row range is built on t1.s's own NO PAD collation
(utf8mb4_0900_ai_ci), so 'a ' falls outside it. ref access is (correctly) not used; the dynamic range access should be
rejected for the same reason. Same root cause in IN-subqueries under DuplicateWeedout (C13) and FirstMatch (C15).
