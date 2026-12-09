# Multi-engine work: status and how to continue (2026-11-29)

> **Status note (9 Dec 2026):** engine setup details here are still useful; bug counts and next steps are superseded by
> `docs/paper/PLAN.md`. PostgreSQL #19974 turned out to be a duplicate. Always set `FUZZ_WORK=~/fuzzwork` (or your work dir).

Branch `multi-engine`. The core (judge, oracles, triage) is engine-independent; PostgreSQL 19.0 is the second engine.
Select it with `SLDF_ENGINE=postgres` (default: duckdb).

## What exists

* `src/harness/engines/` - `postgres.py` (executor child, METHOD prompt, switches), `pg_server.sh` (build/init/start a
  cassert build of 19.0), `pg_cards.py` (per-file rule cards), `pg_feature_cards.py` (one card per PostgreSQL 19 release-note
  feature + its follow-up fixes; use with `SLDF_PG_CARDS=features`), `pg_triage.py`, `pg_edges.py`, `pg_known_issues.json`.
* `src/harness/oracles.py` - TLP (`tlp_wrap`, `tlp_where`, `tlp_where_own`) and NoREC via sqlglot, plus `roundtrip` (a
  re-rendering guard). `oracle_benign.py` - rules that mark legally ambiguous differences low_priority (order-dependent
  queries, equal values that print differently, char(n) padding). DuckDB uses the oracles with `SLDF_ORACLES=1`.
* Harness audit (2026-11-22): limits reject, never trim (200 setup statements, 40 queries, 20000 chars, 20000 rows);
  streaming row cap in every executor / triage child; hit dedup by query shape; triage of every distinct shape (max 40,
  ranked, `not_triaged` summary); automatic greedy setup reduction; candidates grouped by the schema features the reduced
  reproducer needs (`same_cause`); memory-capped systemd scopes for the server and the hunt (`hunt_start.sh`, `pg_server.sh`).
* Controls: `src/harness/controls/pg/` (pos_oracle_liar, pos_null_equals, neg_hashjoin), `controls/check_controls.py` (DuckDB;
  run it with the project venv python, not the system python).

## Findings (PostgreSQL) - nothing reported upstream yet; the user decides

| folder (`docs/postgres/findings/`) | what | status |
|---|---|---|
| `vgen_exists/` | correlated EXISTS -> exists_to_any drops `virtual_col IS NOT NULL` (NOT NULL virtual column on a partitioned parent, partition with another expression); default settings, 1 partition level; reproduces on 19.0 and master incl. 9b5d4e3331; mechanism traced (NOTNULL_SOURCE_HASHTABLE has no virtual-column guard) | best candidate: reply on the pgsql-hackers thread "Re: pgsql: Don't trust NOT NULL on virtual generated columns of partitioned tables" |
| `vgen_nested/` | same family, nested partitions: `WHERE b IS NULL` folded to false at the DEFAULT constraint_exclusion (the thread shows it only with `on`) | could go in the same reply |
| `bug19924_dangling_gather/` | `unrecognized node type: <garbage>`: Gather keeps a pfree'd partial path | same root cause as bug #19924, FIXED by 9b5d4e3331 (Tom Lane, 2026-11-21); our repro is deterministic (the commit says none exists) - optional: offer as a regression test |

DuckDB re-finds with the oracles (not new): #27811 (fixed by #28217), #28566 (still open; also happens with plain DOUBLE and
STRUCT keys - worth a comment on #28566), the hunt1 preimage family (fixed on main).

## Hunt runs (ledgers in `docs/postgres/runs/`)

* `pg3` (per-file cards, oracles on): done except target `predtest`.
* `pg4` (feature cards): done = row deformation, earlier IS NULL folding (r1; deferred after LLM failures), window
  IGNORE NULLS, NOT IN -> anti-join. Stopped 2026-11-22 on the weekly usage limit at `f_aggregate_processing_performed_before`.
* `rejudge2_SUMMARY.txt`: all 23 accepted pg3/pg4 generators re-judged on the audited harness (zero LLM calls).
* LLM-written generators: `generators/pg/` (36 accepted ones from pg1-pg4).

## Set up on a new machine (Ubuntu)

```bash
sudo apt install -y build-essential bison flex libssl-dev zlib1g-dev pkg-config python3-venv
export FUZZ_WORK=$HOME/cs5187 SLDF_PG_HOME=$HOME/cs5187/pg      # defaults; work dir outside the repo
mkdir -p $SLDF_PG_HOME/src-19 && cd $SLDF_PG_HOME/src-19
curl -LO https://ftp.postgresql.org/pub/source/v19.0/postgresql-19.0.tar.bz2   # verify the .sha256 next to it
tar xjf postgresql-19.0.tar.bz2
python3 -m venv $SLDF_PG_HOME/.venv
$SLDF_PG_HOME/.venv/bin/pip install --only-binary :all: "psycopg[binary]==3.3.9" sqlglot==30.33.0
cd <repo>/src && bash harness/engines/pg_server.sh build && bash harness/engines/pg_server.sh init   # init also starts it
# DuckDB side: $FUZZ_WORK/.venv and $FUZZ_WORK/.venv-dev with duckdb==2.0.0 (--only-binary), sqlglot for SLDF_ORACLES=1
# rule / feature cards need the git history: git clone --filter=blob:none https://github.com/postgres/postgres $SLDF_PG_HOME/postgres
```

Optional master build for "is it fixed on master?" checks: a separate prefix on port 5498 (see the pg/master build used
here: tarball of a master commit, same configure flags).

## Resume

```bash
# copy the run state back into the work dir (the hunt reads generators and ledgers from $FUZZ_WORK)
mkdir -p $FUZZ_WORK/generators $FUZZ_WORK/results/postgres/hunt/pg4 $FUZZ_WORK/results/postgres/hunt/pg3
cp generators/pg/*.py $FUZZ_WORK/generators/
cp docs/postgres/runs/pg4/ledger.json $FUZZ_WORK/results/postgres/hunt/pg4/
cp docs/postgres/runs/pg3/ledger.json $FUZZ_WORK/results/postgres/hunt/pg3/
export SLDF_ENGINE=postgres SLDF_PG_CARDS=features
python3 harness/engines/pg_feature_cards.py          # rebuilds results/postgres/feature_cards/
T=$(python3 -c "import json;print(','.join(c['name'] for c in json.load(open('$FUZZ_WORK/results/postgres/feature_cards/index.json'))[:12]))")
bash harness/hunt_start.sh --run pg4 --hours 8 --rounds 3 --max-llm-calls 40 --targets "$T"
```

Before any new hunt after harness changes: run the PG controls (`gen_runner.py run harness/controls/pg/<g>.py --n 120`)
and the DuckDB controls (`$FUZZ_WORK/.venv/bin/python harness/controls/check_controls.py`). Never run two judges / triage
passes that use the same case seeds against one server at the same time (schemas are named per case seed).

## Next steps (agreed)

1. Finish pg4, then pg3 `predtest`.
2. Triage: tag hits of known families (`pg_known_issues.json`) and replay each candidate on master.
3. Then: SMT check of rewrite preconditions, Semgrep patterns mined from fix diffs, feature cards from
   REL_19_STABLE..master (unreleased code), DDL-heavier generators, `--enable-coverage` build for no-switch targets.
4. Turso / SQLite as a third engine.

## TiDB and MySQL (2026-12-01, branch multi-engine-tidb-mysql)

* Engines: `SLDF_ENGINE=tidb` (master nightly: `python harness/engines/tidb_nightly.py ensure`, port 4000, capped 2G) and
  `SLDF_ENGINE=mysql` (26.10.0.1 release, the newest public code: `bash harness/engines/mysql_server.sh init`, port 3307,
  user fuzz/fuzz). Code: `engines/myproto.py` (executor), `mysqlfam.py` (engines, prompts, edges), `myproto_triage.py`,
  `tidb_cards.py` / `mysql_cards.py` (rule cards; feature cards still TODO), `controls/tidb/`, `controls/mysql/`.
* Filed from hunt tidb1 (TiDB master): pingcap/tidb 74096 (NOT IN via Apply returns 1 not NULL), 74095 (IS NULL folded
  false after decorrelation), 74094 (panic with column_prune disabled); comments on 73680.
  Refiled 2026-12-03 through the bug template (API-created issues get no type/bug label); 73973/73974/73977 closed as duplicates.
* Filed from hunt tidb3: 74093 (join key cast guard drops '.5e1'; refiled from 74077), 74082 (outer join elimination under LIMIT),
  74083 (join reorder through selection); comments on 73638, 72850, 74077.
* Hunt results (8 Opus calls each, 4 rules, 2 rounds):

  | run | rules | candidates | clusters (1 Sonnet call) | new bugs | known bugs re-found |
  |---|---|---|---|---|---|
  | tidb2 | constant_propagation, outer_join_to_semi_join, topn_push_down, aggregation_eliminate | 69 | 4 | 0 (new trigger commented on 73638) | 71545, 73651, 73914, 73638 |
  | tidb3 | join_key_type_cast, join_reorder, aggregation_push_down, outer_join_eliminate | 202 | 7 | 74093, 74082, 74083 | 72850 (variant commented) |

  Every candidate of tidb2/tidb3 is now explained by a registry entry, except tidb2's leftover near-variants.
  Clustering check (tidb2, registry ignored): 4 clusters, all matched by hand; the one miss merged two DECIMAL bugs
  (71545 and 72848). The prompt now forbids merging different triggers.
* TiDB ops lessons (fixed in code 2026-12-02): unistore with `-path ""` kept its data in /tmp, a RAM disk, and leaked it
  on every OOM kill. It also froze DDL when /tmp filled up. Data is now on disk under engines/tidb-nightly/data, wiped
  at each start, with a DDL health probe; the hunt restarts TiDB at each target.
* Filing TiDB issues: use the prefilled web form (`~/bin/tidb-issue`); `gh issue create` skips the template's type/bug label.
* Running at push time: hunt `mysql2` (MySQL 26.10: subquery_to_derived, semijoin, materialization, index_merge).
  `pg4` paused (resume with its documented command). Work dir on this machine: FUZZ_WORK=~/fuzzwork.
* Never run two judges against one server; TiDB's blacklist is server-global (the executor locks it per server).
* MySQL debug build (assertions) not done: a -j8 build hung the 14 GB PC. If needed: -j4 inside a 6G systemd scope.
