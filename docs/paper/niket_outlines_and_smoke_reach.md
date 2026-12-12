# SQLancer Reach Dry Run, QPG Notes & Bullet Outlines

Working notes for Niket's weekend tasks (`Sat 12 – Sun 13 Dec`), branch `niket/sqlancer`. Bullet outlines only (no paper prose).

---

## 1. Smoke-Test Per-Rule Reach Replay (`src/harness/reach_replay.py`)

Dry-run measurement of SQLancer's query sets (`--cases 200 --max-queries 100 --seed 0`) replayed through `gen_runner.execute` against our frozen rule/feature cards and PG `enable_*` planner switches. Raw JSONs saved locally under `$FUZZ_WORK/results/reach_smoke_{tidb_dqp,mysql_dqp,pg_norec}.json` (not in git).

### Bug caught and fixed during PG replay
* SQLancer's PostgreSQL `-cur.log` emits `psql` metacommands (`\c test;`, `\c database0;`) and session resets (`DISCARD ALL;`, `RESET ALL;`).
* Replaying `DISCARD ALL;` inside `psycopg3` destroys server-side prepared statement `_pg3_0` and resets `search_path`, causing `InvalidSqlStatementName[26000]: prepared statement "_pg3_0" does not exist` (`0/0` valid queries).
* Fixed in `src/harness/reach_replay.py` (`DBSTMT`) to skip `\c`, `DISCARD ...`, and `RESET ALL`.

### Dry-run reach summary (RQ2 baseline oracles, Mac smoke logs)

| Engine (Smoke Run) | Targets Evaluated | Valid Queries (`ok`) | Rules with Reach > 0 | Non-Zero Reach Breakdown (`reached / valid`) | `worker_problems` |
|---|---|---|---|---|---|
| **TiDB (`DQP`)** | 23 rules | `100` (1 DB) | **2 / 23** | `column_prune`: `100/100` (`100.0%`); `predicate_push_down`: `31/100` (`31.0%`) | 0 |
| **MySQL (`DQP`)** | 23 rules | `118` (15 DBs) | **2 / 23** | `derived_merge`: `18/118` (`15.25%`); `subquery_to_derived`: `4/118` (`3.39%`) | 0 |
| **PostgreSQL (`NOREC`)** | 25 settings/cards | `34` (1 DB) | **4 / 25** | `enable_seqscan`: `27/34` (`79.41%`); `enable_nestloop`: `18/34` (`52.94%`); `enable_material`: `16/34` (`47.06%`); `enable_mergejoin`: `2/34` (`5.88%`) | 0 |

* Observation for the RQ2 figure: on these smoke slices, **21/23** TiDB rule targets, **21/23** MySQL rule targets, and **21/25** PostgreSQL targets (including both `feature_cards` targets and `enable_eager_aggregate`, `enable_distinct_reordering`, `enable_self_join_elimination`, `enable_partition_pruning`, `enable_memoize`) recorded **`0` reach** under random SQLancer generation.

---

## 2. QPG (ICSE'23) Baseline Setup & Reporting Notes

Paper: Ba & Rigger, *"Testing Database Engines via Query Plan Guidance"* (ICSE 2023).

* **Target engines & baselines:** Evaluated across mature DBMSs (`SQLite`, `TiDB`, `CockroachDB`), comparing `SQLancer+QPG` against naive random generation (default SQLancer with `TLP`/`NoREC`) and code-coverage-guided fuzzing (`SQLRight`).
* **Duration & timeout adaptation:** Standard **24-hour** campaigns; **TiDB and CockroachDB capped at 6 hours** in stress comparisons because accumulated database-state mutations triggered frequent engine crash bugs.
* **Repetitions:** **10 repeated runs** per configuration to control fuzzer randomness.
* **Statistical reporting:**
  * Non-parametric **Wilcoxon rank-sum test** (Mann–Whitney U) at significance threshold $p < 0.05$ on per-run distributions (unique plans / bug counts).
  * **Vargha–Delaney $\hat{A}_{12}$** effect size to quantify the magnitude of improvement ($\hat{A}_{12} > 0.5$ indicates stochastic dominance over the baseline).
  * Note for our paper (`docs/paper/PLAN.md`): with 3 repetitions on shared/equal-budget hardware we report **every individual run and the median** without claiming $p < 0.05$ significance (reserve Wilcoxon + $\hat{A}_{12}$ only if $\ge 5$ repetitions are added on TiDB).
* **Evaluation RQs & metrics:**
  * Unique physical query plans explored (`RQ1` in QPG, after normalizing/filtering transient `EXPLAIN` fields such as estimated costs or random IDs) — reporting multipliers vs random generation (`4.85x–408.48x`) and vs code-coverage guidance (`7.46x`).
  * Bug-finding efficacy (`53` previously unknown bugs) with a categorized **bug table** (target DBMS, oracle/bug type, confirmed / fixed / duplicate status counts).
  * Database-state mutation effectiveness (`RQ3`) and plan-guidance vs code-coverage comparison (`RQ4`).
* **Artifact:** Public repository + Data Availability archival link (Zenodo / anonymized equivalent during double-anonymous review).

---

## 3. Bullet Outlines (Draft Skeletons — No Prose)

### A. Implementation Section Outline
* **System overview & repository layout:**
  * Closed-loop LLM-guided semantic fuzzing harness (`src/harness/hunt_loop.py`, `src/harness/hunt.py`, `src/harness/targeted_run.py`).
  * Separate host driver (`src/harness/runner.py`, `src/harness/gen_runner.py`, `src/harness/verify_finding.py`) executing sandboxed SQL cases and collecting structured plans/results without coupling to a single engine.
* **Engine abstraction & rule-card targets (`src/harness/engines/`):**
  * Static/commit-derived rule and feature cards (`rule_targets.py`, `engines/{tidb_cards,mysql_cards,pg_cards,pg_feature_cards}.py`).
  * Unified connection & protocol adapters (`myproto.py` / `pymysql` for TiDB and MySQL; `postgres.py` / `psycopg` + `pg_server.sh` `--enable-cassert --enable-debug` for PostgreSQL).
  * Per-engine server lifecycle scripts (`engines/tidb_nightly.py`, `engines/mysql_server.sh`, `engines/pg_server.sh`) with isolated data dirs, fresh restart hooks, and `systemd-run` memory cgroups.
* **Oracle & differential judge (`src/harness/oracles.py`, `src/harness/oracle_benign.py`, `src/harness/gen_triage.py`):**
  * Optimizer on/off differential oracle (disabling a single targeted rule/switch vs default on) checking multiset/ordered result equivalence and backend traps/panics.
  * Benign divergence filters (`oracle_benign.py`, `engines/*_triage.py`) suppressing non-bug float/order/setup variance.
  * Deduplication, clustering, and known-issue matching (`cluster_candidates.py`, `triage.py`, `engines/*_known_issues.json`).
* **Baseline & measurement harness (`src/harness/sqlancer_bench.py`, `src/harness/run_sqlancer_rq2.sh`, `src/harness/reach_replay.py`):**
  * Automated SQLancer orchestrator supporting single-run and parallel multi-engine RQ2 suites (`systemd-inhibit`, `systemd-run MemoryMax=2G`, JVM `-XX:MaxRAMPercentage=75`).
  * Shared rule-reach evaluator (`reach_replay.py`) running both our generated queries and SQLancer `-cur.log` query logs through the exact same `gen_runner.execute` plan-diffing path.
  * Anonymized artifact exporter (`src/harness/export_artifact.py`) stripping git trailers, local paths, and team identifiers.

### B. RQ2 Setup Subsection Outline (Equal-Budget Baseline Comparison)
* **Pinned engine commits & configurations:**
  * Identical unfixed engine builds on the same Linux host (`TiDB` commit `5d20b5fc`, `MySQL 26.10.0.1`, `PostgreSQL 19.0` with `--enable-cassert --enable-debug`) verified against `docs/paper/PINNED.md`.
  * Rule cards frozen prior to fix commits to prevent post-hoc leakage; LLM model IDs and prompts logged with timestamps.
* **SQLancer baseline configuration:**
  * Commit `a513c87` patched via `docs/paper/patches/sqlancer_pg19.patch` (`30` PostgreSQL `pg_proc` signature fixes + PG 19 DDL/view error-string updates) so PostgreSQL 19 executes queries rather than failing at `0 q/s`.
  * One primary oracle per engine: **TiDB `DQP`**, **MySQL `DQP`**, **PostgreSQL `NOREC`**, matching differential-plan / optimizer-logic fuzzing strengths.
  * Fixed SQLancer flags across all runs: `--num-queries 5000` (preventing PostgreSQL JVM OOM observed on uncapped DBs), `--num-threads 1`, `--log-each-select true`, `-XX:MaxRAMPercentage=75`.
* **Isolation, hardware fairness, and resource caps:**
  * Both our tool and SQLancer run **alone** on the same Linux host (no shared DB servers or concurrent lab hunts; enforced via `systemctl --user is-active` guard).
  * Every repetition (`3 reps × 12 h` = `43,200 s` per engine) starts on a **fresh server with a wiped data directory** (`fresh_server`) before and after each rep to eliminate cross-run `SET GLOBAL` pollution (e.g., MySQL global optimizer switch leakage observed during smoke testing).
  * Engine and SQLancer processes wrapped in `systemd-run` memory cgroups (`MemoryMax=2G`, `MemorySwapMax=1G`) under `systemd-inhibit`.
* **Log reduction, deduplication, and metrics collected:**
  * Parse per-rep query counts (`sqlancer.stdout.log` + `*-cur.log`), throughput (QPS), time-to-first-bug (TTFB), and error logs (`database<k>.log`).
  * Filter dialect/environment false positives (`ZEROFILL` + `UNION ALL` metadata drop common to TiDB and MySQL; platform compression aborts) and match remaining reports against `engines/*_known_issues.json` (`rediscovery` vs `sibling` vs `novel_candidate`).
  * Report **per-rep counts and median** bugs/TTFB/throughput, cumulative bugs-over-time curves, and **per-rule plan reach** replayed on the logged SQLancer queries (`reach_replay.py`).
