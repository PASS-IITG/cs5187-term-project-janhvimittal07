## Filed as MySQL #122145 (2026-12-10)

Found by: hunt `mysql4` (cluster C1, 7 hits, reported under `semijoin=off`; on replay the *default* side is the wrong one).
Confirmed by hand on 2026-12-10, MySQL 26.10.0.1 (Linux x86_64 release tarball, `SELECT @@version` = 26.10.0), NON-default (see correction below)
`optimizer_switch`. Duplicate search on bugs.mysql.com (2026-12-10; the tracker's search ignores most words, so this is weak):
no report with an EXISTS/IN inside an outer join's ON clause. Related mechanism (semijoin run as a plain join, no dedup):
#121026 (Verified; EXISTS + NOT EXISTS in WHERE), #121965 (Open; IN/EXISTS over derived tables).

### Description

An uncorrelated EXISTS in the ON condition of a LEFT JOIN is turned into a semijoin, which is then executed as a plain inner
join with no duplicate removal (no FirstMatch, weedout, LooseScan or materialization), so every matching inner-side row
duplicates the outer-join result.

### How to repeat

```sql
CREATE TABLE a (x INT);
CREATE TABLE b (x INT);
CREATE TABLE c (u INT);
INSERT INTO a VALUES (1);
INSERT INTO b VALUES (1), (2);
INSERT INTO c VALUES (1), (2);

SELECT * FROM a LEFT JOIN b ON a.x = b.x AND EXISTS (SELECT 1 FROM c);
-- actual:   (1, 1), (1, 1)
-- expected: (1, 1)

SELECT * FROM a LEFT JOIN b ON a.x = b.x AND EXISTS (SELECT /*+ NO_SEMIJOIN() */ 1 FROM c);
-- (1, 1)   (also with SET optimizer_switch = 'semijoin=off')
```

EXPLAIN FORMAT=TREE:
```
-> Nested loop left join
    -> Table scan on a
    -> Nested loop inner join
        -> Filter: (c.u is not null)        [with WHERE c.u IS NOT NULL in the subquery; same result without it]
            -> Table scan on c
        -> Filter: (b.x = a.x)
            -> Table scan on b
```
The result has as many copies as `c` has rows (3 rows in `c` give 3 copies). With only one row in `b` the result is
correct (1 row), presumably because another plan is chosen.

### Before filing
* Check on mysql-server trunk (we have not built it).
* Decide: new report, or a comment on #121026 (same missing-dedup mechanism, different shape).

## Correction posted 2026-12-10
On a clean server the bug needs `block_nested_loop=off,materialization=off,firstmatch=off`; see mysql-122145-correction.md.
