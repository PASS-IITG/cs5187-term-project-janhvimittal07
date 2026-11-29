# HANDOFF (2026-11-29): status, open decisions and every planned next step

Written so the work can continue on another machine in a fresh Claude Code session. Rules for working with the user are
in `/CLAUDE.md`. PostgreSQL setup / resume details: `docs/MULTI_ENGINE_STATUS.md`. DuckDB plan: `docs/PLAN_50_BUGS.md`.

## 1. Where things stand

### DuckDB (2.0.0) - 16 issues filed by the team
Status checked 2026-11-29 with `gh issue view`:

| issue | what (short) | state |
|---|---|---|
| 27759 | trigger cascade, delim_join_as_cte INTERNAL | closed (fixed) |
| 27850 | common_subplan + delim_join_as_cte=false | closed |
| 27904 | LATERAL nested count(*) + filter_pushdown (teammate) | open, reproduced |
| 28052 | negated DOUBLE vs NaN constant | closed (fixed by #28071) |
| 28527 | date_trunc sub-day on DATE column | closed (fixed) |
| 28531 | TimeStampComparison out-of-range error | open; our fix PR #28547 open (waiting on maintainers) |
| 28532 | TIMESTAMP_MS->S cast INTERNAL + DB invalidated | open, reproduced (part 2 = all-infinity stats, no PR) |
| 28534 | date_trunc CreateTruncAdd bound error | open; our fix branch exists, PR not yet opened |
| 28535 | UBIGINT IntegralValue::Get INTERNAL | open (fix PR #28540 by another contributor) |
| 28536 | regex empty group treated as anchor | open (fix PR #28538 by another contributor) |
| 28541 | UHUGEINT wrap in MoveConstants | open (fix PR #28549 by another contributor - do NOT open ours) |
| 28542 | TRY_CAST comparison folded to FALSE | open |
| 28559 | top-N window elimination signed zero via join | open, reproduced |
| 28562 | contains(list, '') folded to TRUE | closed (fixed) |
| 28565 | CASE-guarded struct cast pushed into scan | open, reproduced |
| 28566 | LIST join key merged for [0.0] vs [-0.0] | open, reproduced |

Unfiled DuckDB facts worth a short note to the user: #28566 also happens with plain DOUBLE and STRUCT join keys on main
(comment on #28566); `make_date(-2147483648)` produces a date below -infinity that cannot be parsed back (minor).
Fix branches from 2026-11-08 live on the user's fork `prabh1512/duckdb` (fix-28534-date-trunc-bound, fix-28541,
fix-28531); local build dirs were on the old machine.

### PostgreSQL (19.0) - 3 findings, none sent upstream yet (USER DECIDES)
See `docs/postgres/findings/` and the table in `docs/MULTI_ENGINE_STATUS.md`:
1. `vgen_exists/`: correlated EXISTS drops `virtual_col IS NOT NULL` (default settings, 1 partition level; on master
   too; mechanism traced). Best candidate: a reply on the pgsql-hackers thread "Re: pgsql: Don't trust NOT NULL on
   virtual generated columns of partitioned tables".
2. `vgen_nested/`: nested partitions, `WHERE b IS NULL` folded false at DEFAULT constraint_exclusion (same thread).
3. `bug19924_dangling_gather/`: duplicate of bug #19924 (fixed by 9b5d4e3331 on 2026-11-21); our repro is deterministic,
   the fix commit says no reliable test case exists - optionally offer it.

### Hunts
* DuckDB `hunt1` finished (40 calls, 13 targets): 6 issues. Re-judging its generators with TLP/NoREC re-found #27811,
  #28566 and the preimage family (all known) - shows the oracles work.
* PostgreSQL: `pg1` (4 calls), `pg2` (21), `pg3` (per-file cards + oracles; only `predtest` left), `pg4` (feature cards;
  stopped 2026-11-22 on the weekly limit at `f_aggregate_processing_performed_before`). Ledgers: `docs/postgres/runs/`.
  `docs/postgres/runs/rejudge2_SUMMARY.txt` = zero-LLM re-judge of all 23 accepted pg3/pg4 generators.
* Paper submitted 2026-11-13 (`paper/`); final professor meeting 2026-11-18 (slides in `slides/`). The professor offered
  to help publish IF the method generalises to other engines and finds bugs there - that is the goal of all work below.

## 2. Open decisions for the user
* Whether / how to send the PostgreSQL findings (1-3 above) - the user writes the text.
* Open the #28534 PR (inspect its fork CI first); nudge PR #28547.
* Comment on #28566 (DOUBLE / STRUCT keys).

## 3. Plan, in order

### A. Finish the running PostgreSQL work (cheap)
1. Resume `pg4` (commands in MULTI_ENGINE_STATUS.md), then `pg3` target `predtest`.
2. Triage improvements: tag hits of known families (`engines/pg_known_issues.json`) automatically; replay every
   `candidate_new` on a current master build (port 5498 setup) and class fixed-on-master hits as such (DuckDB triage
   already does this with the nightly CLI).
3. Keep `pg_known_issues.json` up to date so the LLM prompt stops re-targeting found bugs.

### B. More PostgreSQL targets (where new bugs are likely)
1. Feature cards for UNRELEASED code: `git log REL_19_STABLE..master` features (20devel) - least tested.
2. Remaining 19 feature cards (`results/postgres/feature_cards/index.json`, 23 total; only the top 12 were queued).
3. DDL-heavy generators: partitions (nested, ATTACH/DETACH), inheritance, generated columns, domains, constraints,
   `ALTER ... SET EXPRESSION` - the only real bugs so far are schema x planner interactions.
4. Pair features with each other (virtual columns x eager aggregation x self-join elimination x NOT NULL folding).
5. `--enable-coverage` build so targets without an off switch get a reach signal (PLAN_50_BUGS 2.2).

### C. Method improvements (were discussed; do after A)
1. SMT check of rewrite preconditions (Lean only if needed): for a rewrite with a stated condition (e.g. IS DISTINCT
   FROM -> `=` when non-nullable, earlier IS NULL folding), ask a solver whether the condition really implies
   equivalence over NULLs / overflow / collations; a counter-model becomes a concrete query for the LLM. A proof must
   never retire a target. Pilot on DuckDB rules with known range bugs: success = re-find >= 2 of 4 in ~10 calls.
2. Semgrep / CodeQL patterns mined from fix diffs: each fix commit -> a pattern for "the same mistake" -> neighbours in
   other files/functions become cards ("the fix covered X; check Y"). Likely higher yield than SMT.
3. Better code views for the LLM (not raw AST): callers/callees + types, backward slices of the rule's guard
   conditions, the diff of the feature, the follow-up fixes (feature cards already do the last two).
4. Reduction: tree-level (sqlglot) reduction of the final query, not only setup statements.

### D. DuckDB plan (docs/PLAN_50_BUGS.md; user wants ~50 bugs)
Part 0 fixes (stale nightly check, call budget logging), cards v2 (statistics propagation, filter/zone-map pruning,
precision casts, late/compressed materialization, fix-dossier neighbours, bug-family transfer, upstream mining),
coverage gate/feedback, more oracles (TLP/NoREC are done; subquery and cross-version oracles open), tree reduction,
localisation. Apply the "new features first" rule to DuckDB too: build feature cards from DuckDB 2.0 release notes /
changelog + follow-up fix PRs, same as `pg_feature_cards.py`.

### E. Third engine
Turso / SQLite (or CockroachDB / TiDB / DataFusion, which have rule-level disable switches). Write an adapter under
`src/harness/engines/` like `postgres.py` (executor child, switch(), prefix(), vocab(), METHOD prompt, triage, edges,
controls) - reuse the judge, oracles, triage; do not write a new fuzzer.

### F. Paper (for the professor's offer)
Numbers per engine: bugs confirmed/fixed, LLM calls per bug, false-positive classes and how each was removed, controls,
re-judge results, baseline (generic campaigns found ~0 new in ~700k queries), ablations (cards vs feature cards,
oracles on/off, model). Related work to position against: Gungnir (agentic evolution of SQLancer++ generators, TLP
oracle; 44 confirmed bugs, PostgreSQL 4); our differences = rule/feature-level targeting from source + git history,
engine-measured reach, config-differential + TLP/NoREC, automatic triage/reduction.

## 4. Lessons that cost time (do not repeat)
* False-positive classes seen and handled (oracle_benign.py / prompts): row-value IS NOT NULL re-rendered by sqlglot's
  generic dialect; DISTINCT/GROUP BY/UNION picking one of equal values that print differently (-0/0, 4/4.00, char(n)
  padding); ties under row_number(); collation applied at different points (lower('ǅ') differs under C vs C.UTF-8);
  column order in `(t.*)::text`; silently trimmed setup; fetching huge results (OOM).
* WSL on the old laptop: `.wslconfig` allowed all RAM, so Windows killed the VM twice; runs now use memory-capped
  systemd scopes (`hunt_start.sh`, `pg_server.sh`). On a strong Ubuntu PC this matters less, but keep the caps.
* `check_controls.py` must run with the project venv python (system python has no duckdb).
* Harness timestamps are UTC; Claude Code shells may be IST - add `SET TimeZone='UTC'` to hand reproducers.
* DuckDB main without building: nightly "Main" workflow artifact `duckdb-cli-linux-amd64.tar.gz`
  (`gh run list --repo duckdb/duckdb --branch main --workflow Main`; fetch via `gh api .../artifacts/<id>/zip`, it is a
  raw tar.gz; run the CLI with `-no-agent`). The newest run may lack the artifact: walk back.
