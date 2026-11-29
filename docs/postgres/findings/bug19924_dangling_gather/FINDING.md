# PostgreSQL 19.0: "ERROR: unrecognized node type: <garbage>" (dangling Gather sub-path), deterministic repro

Found by: pg3 generator hunt_pg3_subselect_r2 (target subselect.c), re-judged 2026-11-21 with the audited harness, config `parallel`.
Repro: repro_final.sql (3 tables, real data, ANALYZE, 4 parallel-cost SETs, one NOT IN query; EXPLAIN alone fails).

* 19.0 (tarball): ERROR: unrecognized node type: 22006  (createplan.c:541, create_plan_recurse, best_path->pathtype garbage)
* master 207b5293b8 (2026-11-20): same error (node type 23858)
* master 207b5293b8 + 9b5d4e3331 ("Don't pfree a Path that belongs to a different parent relation", Tom Lane,
  2026-11-21, back-patched to 15; discussion = bug #19924): FIXED, normal plan.

=> Same root cause as bug #19924, already fixed upstream. Not a new bug.
Value: the commit message says "We have no test case that reliably exposes the grouping_planner bug across branches";
this repro is deterministic on 19.0 (fails 5/5 in fresh sessions). Needs: parallel_setup_cost = 0, parallel_tuple_cost = 0,
min_parallel_table_scan_size = 0, max_parallel_workers_per_gather = 2, ANALYZE (statistics steer the planner into the
add_path / add_partial_path disagreement), a NOT IN whose sub-select output is cast (u.k::numeric) and an extra join qual.
Possible action (user's decision): offer it on the #19924 thread as a regression test.
