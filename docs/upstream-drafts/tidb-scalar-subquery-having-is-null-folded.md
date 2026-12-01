# DRAFT (not filed): `x IS NULL` is false although `x` is NULL — expression over an aggregate after decorrelation (scalar COUNT/HAVING subquery, LEFT JOIN LATERAL)

Target: pingcap/tidb. Found by the rule-targeted hunt `tidb1` (target rule `decorrelate`, round 3) on 2026-12-01 and
verified by hand on an isolated server. It is a neighbour of #66619 (closed 2026-03-11, fix PR #66809 "return NULL for
empty scalar COUNT/HAVING subquery after decorrelation"): that fix makes the subquery's VALUE NULL, but when the subquery
selects an expression over COUNT (`count(*) + 0`, `count(v) - count(*)`), `IS NULL` on the result is still folded to
false. The tests of #66809 check only a bare `count(1)` value. Upstream search (2026-12-01): no other matching issue.

## 1. Minimal reproduce step

```sql
CREATE TABLE n(k INT);
CREATE TABLE i(w INT, v INT);
INSERT INTO n VALUES (1);

SELECT s, s IS NULL
FROM (SELECT (SELECT count(*) + 0 FROM i WHERE i.w = n.k HAVING max(i.v) IS NOT NULL) AS s FROM n) q;

SELECT n.k FROM n
WHERE (SELECT count(*) + 0 FROM i WHERE i.w = n.k HAVING max(i.v) IS NOT NULL) IS NULL;
```

## 2. What did you expect to see?

`i` is empty, so the scalar aggregate yields one row with `max(i.v)` = NULL, `HAVING` removes it, and the subquery is
NULL (TiDB agrees: `s` is NULL). Then `s IS NULL` must be 1 and the second query must return the row:

```
NULL  1
1
```

## 3. What did you see instead?

```
NULL  0
(empty set)
```

The same row reports `s` = NULL and `s IS NULL` = 0. With the `decorrelate` rule disabled (or `NO_DECORRELATE()`), both
queries are correct.

## 3b. Same bug without HAVING: LEFT JOIN LATERAL

```sql
CREATE TABLE o(g INT); CREATE TABLE i(j INT, v INT); INSERT INTO o VALUES (1);
SELECT l.c1, l.c1 IS NULL
FROM o LEFT JOIN LATERAL (SELECT count(*) + 0 AS c1 FROM i WHERE i.j = o.g GROUP BY i.j) l ON TRUE;
-- master: NULL 0   expected (and with decorrelate disabled): NULL 1
SELECT o.g FROM o LEFT JOIN LATERAL (SELECT count(*) + 0 AS c1 FROM i WHERE i.j = o.g GROUP BY i.j) l ON TRUE
WHERE l.c1 IS NULL;
-- master: empty    expected: 1
```

Also with `bit_and(i.v) + 0`. A bare `count(*) AS c1` is correct. So the common cause looks like: after decorrelation,
an expression over an aggregate that ends up on the null-extended side of an outer join (or behind #66809's
NULL-ifying projection) keeps a NOT NULL type, and `IS NULL` on it is folded to false.

## 4. Observations

* Deterministic. Needs an expression over COUNT in the subquery's select list: `count(*) + 0` and `count(v) - count(*)`
  fail; a bare `count(*)` or `count(v)` is correct. Column types, indexes, DISTINCT in the outer query do not matter.
* Plan of the first query's `s IS NULL`: a constant projection, i.e. the predicate is folded at plan time, presumably
  because the decorrelated expression keeps a NOT NULL type although the HAVING branch of #66809's projection can make
  it NULL.
* Wrong in aggregates too: `SELECT sum(s IS NULL), count(s) FROM (...) q` returns (0, 0) — no row is NULL and no row is
  non-NULL.

## 5. TiDB version

```
Release Version: v9.0.0-beta.2.pre-2737-g51945ff0b9
Git Commit Hash: 51945ff0b9258a71222e092f8c665bcb8f8d5cd3
UTC Build Time: 2026-11-30 14:21:15
Store: unistore
```

## Before filing (checklist)

- [ ] Re-run on the newest nightly (`src/harness/tidb_nightly.py ensure`).
- [ ] Search open and closed issues and PRs again by hand (decorrelate, COUNT, HAVING, IS NULL, nullable flag).
- [ ] Reference #66619 / #66809 in the report.
- [ ] The person filing decides; nothing is filed automatically.
