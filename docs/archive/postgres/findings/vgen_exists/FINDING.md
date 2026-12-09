# PostgreSQL 19.0: correlated EXISTS drops "virtual_col IS NOT NULL" (NOT NULL virtual column, partitioned parent) - default settings

Found by: pg4 feature card f_perform_earlier_constant_folding (release-note item "Perform earlier constant folding of
var IS [NOT] NULL", commit e2debb6438), NoREC oracle; re-judged 2026-11-21 with the audited harness; minimised by hand.
Repro: minimal.sql (this folder). Reproduces on 19.0 and on master 207b5293b8 + 9b5d4e3331 (2026-11-21).

    CREATE TABLE vgx_p (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL) PARTITION BY LIST (a);
    CREATE TABLE vgx_p0 PARTITION OF vgx_p (c GENERATED ALWAYS AS (a + 1) VIRTUAL) FOR VALUES IN (0);
    INSERT INTO vgx_p (a) VALUES (0);
    CREATE TABLE vgx_t (x int); INSERT INTO vgx_t VALUES (0);
    SELECT EXISTS (SELECT 1 FROM vgx_p p WHERE p.a = t.x AND p.c IS NOT NULL),   -- t
           (SELECT count(*) FROM vgx_p p WHERE p.a = t.x AND p.c IS NOT NULL)     -- 0
    FROM vgx_t t;

Plan: SubPlan exists_to_any_1 -> Seq Scan on vgx_p0 with NO filter: "p.c IS NOT NULL" was folded away (parent's NOT NULL)
before the virtual column was expanded with the parent's expression. Uncorrelated EXISTS is correct; constraint_exclusion
plays no part; one partition level suffices.

Relation to known work (pgsql-hackers thread "Re: pgsql: Don't trust NOT NULL on virtual generated columns of partitioned
tables"): same root cause (a partition's different expression satisfies the parent's NOT NULL, the parent's expression
does not). d8444163d2 fixed only the CATALOG NOT NULL source and states the other sources are unaffected; this repro shows
a path that is affected, at default settings (the thread's wrong results need constraint_exclusion = on). The pending patch
that forbids divergent expressions would prevent new cases, not existing data. Suggested action (user's decision): a reply
on that thread with this repro.

## Mechanism (traced in the 19.0 source, 2026-11-22)
1. convert_EXISTS_to_ANY() (optimizer/plan/subselect.c) runs eval_const_expressions() on the sub-select's WHERE clause
   before that sub-select is planned, i.e. before its virtual generated columns are expanded: p.c is still a plain Var.
2. eval_const_expressions() folds a scalar NullTest when expr_is_nonnullable(root, arg, NOTNULL_SOURCE_HASHTABLE)
   (optimizer/util/clauses.c, T_NullTest case), so "p.c IS NOT NULL" becomes true and disappears.
3. var_is_nonnullable(), NOTNULL_SOURCE_HASHTABLE branch, accepts a partitioned parent ("This cannot happen with
   partitioned tables, though") and has no virtual-generated-column check; d8444163d2 added that check only to the
   NOTNULL_SOURCE_CATALOG branch, and its message says the other sources are only used after expansion. Step 1 is a
   counter-example.
Thread check: the four posts read (msg241826, 242949, 244711, 244778) show only plain WHERE / constraint_exclusion / CHECK /
inheritance repros and DDL-acceptance cases; none uses EXISTS or a sub-plan. (Not every message of the thread was read.)
