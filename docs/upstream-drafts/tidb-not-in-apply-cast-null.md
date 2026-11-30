# DRAFT (not filed): `x NOT IN (subquery)` returns 1 instead of NULL when evaluated by Apply and the comparison needs a cast

Target: pingcap/tidb. Found by the rule-targeted hunt `tidb1` (target rule `decorrelate`, round 1) on 2026-11-30, verified
by hand the same day on an isolated server. Upstream search (2026-11-30): no matching issue; closest are #70672 (NULL
probe key vs binary empty string, closed) and #39211 (null-aware anti join, closed 2022).

## 1. Minimal reproduce step

```sql
CREATE TABLE o(k INT, a INT);
CREATE TABLE i(k VARCHAR(20), v INT);
INSERT INTO o VALUES (-1, 1);
INSERT INTO i VALUES ('5', 1), (NULL, 1);

SELECT o.k NOT IN (SELECT i.k FROM i WHERE i.v = o.a LIMIT 10) FROM o;
SELECT o.k NOT IN (SELECT /*+ NO_DECORRELATE() */ i.k FROM i WHERE i.v = o.a) FROM o;
SELECT o.k FROM o WHERE o.k NOT IN (SELECT /*+ NO_DECORRELATE() */ i.k FROM i WHERE i.v = o.a);
```

## 2. What did you expect to see?

The subquery returns `'5'` and `NULL`. `-1` matches neither, and one value is NULL, so `-1 NOT IN ('5', NULL)` is NULL
(as `SELECT -1 NOT IN ('5', NULL)` correctly returns in TiDB):

```
NULL
NULL
(empty set)
```

The same query without `LIMIT` / the hint returns NULL (it is planned as a null-aware anti semi HashJoin).

## 3. What did you see instead?

```
1
1
-1
```

The third query keeps a row that `NOT IN` must remove.

## 4. Observations

* Deterministic (25/25 runs per variant).
* Needs a comparison with a cast: INT vs VARCHAR (both sides are cast to double) or DECIMAL vs VARCHAR. INT vs INT returns
  NULL correctly.
* The wrong plan is `Projection -> Apply(null-aware anti left outer semi join) -> Projection(Build) [cast(o.k, double)]`.
  With every logical rule in `mysql.opt_rule_blacklist`, the plan is an Apply without the build-side cast projection and
  the result is correct (NULL).
* Reached without hints by `LIMIT` in the subquery; also by `NO_DECORRELATE()` or with the `decorrelate` rule blacklisted.

## 5. TiDB version

```
Release Version: v9.0.0-beta.2.pre-2737-g51945ff0b9
Git Commit Hash: 51945ff0b9258a71222e092f8c665bcb8f8d5cd3
UTC Build Time: 2026-11-30 14:21:15
Store: unistore (tidb-server -store unistore)
```

## Before filing (checklist)

- [ ] Re-run on the newest nightly (`src/harness/tidb_nightly.py ensure`).
- [ ] Search open and closed issues and PRs again by hand (Apply, null-aware, NOT IN, cast).
- [ ] Optional: check MySQL 8.4 returns NULL for the three queries.
- [ ] The person filing decides; nothing is filed automatically.
