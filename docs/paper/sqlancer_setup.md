# SQLancer Baseline Setup & Smoke Test Report

Setup performed on branch `niket/sqlancer` following `docs/paper/TODAY_2026-12-09.md` and `docs/paper/PINNED.md`.

## 1. Host Machine & Scope
* **OS / Arch:** `macOS 15.7.3` (`arm64`)
* **CPU / RAM:** **10 CPU cores**, **16 GB RAM** (`17,179,869,184` bytes)
* **Java / Maven / Tools:** OpenJDK `17.0.20.1`, Apache Maven `3.10.0`, Go `1.27.5`, `socat 1.8.1.3`
* **Scope note:** Per `TODAY_2026-12-09.md`, this Mac is used only for setup, the PostgreSQL 19 SQLancer patch, 10-minute smoke tests, and log reduction/deduplication. The final 12-hour equal-budget comparison runs will run on the same Linux PC as our tool so hardware matches.

---

## 2. Versions & Checksums

| Component | Version / Commit | Checksum / Verification |
|---|---|---|
| **SQLancer** | git `a513c87781ed879e5aae6bc78f8b6c6056bd7a99` + `docs/paper/patches/sqlancer_pg19.patch` | `target/sqlancer-2.0.0.jar` |
| **TiDB** | `v9.0.0-beta.2.pre-2755-g5d20b5fc6c` (`unistore`), built natively from `pingcap/tidb` commit `5d20b5fc6c415749b33f266cb935800c7bae2d77` | `SELECT version()` $\rightarrow$ `8.0.11-TiDB-v9.0.0-beta.2.pre-2755-g5d20b5fc6c`; hash pinned in `$FUZZ_WORK/engines/tidb-nightly/PINNED` |
| **MySQL** | `26.10.0.1` (`mysql-26.10.0.1-macos15-arm64.tar.gz`) | tarball sha256 `52c7a38fb80c6c21d265ba3b957380dc8a9ed8e45577a60cd5f6e4cbeb34e247` (macOS package; `mysqld --version` = `Ver 26.10.0 for macos15 on arm64`); `SELECT version()` $\rightarrow$ `26.10.0` |
| **PostgreSQL** | `19.0` (`postgresql-19.0.tar.bz2`, `--enable-cassert --enable-debug`) | tarball sha256 `a89fd70efbad6a08c7dbed8d4872e3af30170d9e5ca9dc7906523be95b4e692d` (**matches `PINNED.md`**); `SELECT version()` $\rightarrow$ `PostgreSQL 19.0 on aarch64-apple-darwin24.6.0` |

---

## 3. Exact Setup & Run Commands

```bash
export FUZZ_WORK=~/fuzzwork
export SLDF_PG_HOME=$FUZZ_WORK/pg
export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home
export PATH="$JAVA_HOME/bin:/opt/homebrew/bin:$PATH"

# 1. PostgreSQL 19.0 (build, init, create `test` DB, and TCP->unix bridge for SQLancer)
bash src/harness/engines/pg_server.sh build
bash src/harness/engines/pg_server.sh init
$SLDF_PG_HOME/inst/bin/createdb -h $SLDF_PG_HOME/run -p 5499 test
socat TCP-LISTEN:5498,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:$SLDF_PG_HOME/run/.s.PGSQL.5499 &

# 2. MySQL 26.10.0.1 (port 3307, user fuzz/fuzz)
bash src/harness/engines/mysql_server.sh init

# 3. TiDB (native arm64 build at 5d20b5fc6c415749b33f266cb935800c7bae2d77, port 4000)
python3 src/harness/engines/tidb_nightly.py start

# 4. Build patched SQLancer
git -C $FUZZ_WORK/sqlancer apply docs/paper/patches/sqlancer_pg19.patch
mvn -f $FUZZ_WORK/sqlancer/pom.xml package -DskipTests -Dcheckstyle.skip -Dspotbugs.skip

# 5. Smoke tests (10 min each, --log-each-select true --num-threads 1)
python3 src/harness/sqlancer_bench.py run --jar $FUZZ_WORK/sqlancer/target/sqlancer-2.0.0.jar --engine tidb --oracle WHERE --timeout-seconds 600
python3 src/harness/sqlancer_bench.py run --jar $FUZZ_WORK/sqlancer/target/sqlancer-2.0.0.jar --engine tidb --oracle DQP --timeout-seconds 600
python3 src/harness/sqlancer_bench.py run --jar $FUZZ_WORK/sqlancer/target/sqlancer-2.0.0.jar --engine mysql --oracle TLP_WHERE --num-queries 5000 --timeout-seconds 600
python3 src/harness/sqlancer_bench.py run --jar $FUZZ_WORK/sqlancer/target/sqlancer-2.0.0.jar --engine mysql --oracle DQP --num-queries 5000 --timeout-seconds 600
python3 src/harness/sqlancer_bench.py run --jar $FUZZ_WORK/sqlancer/target/sqlancer-2.0.0.jar --engine postgres --oracle QUERY_PARTITIONING --num-queries 5000 --port 5498 --timeout-seconds 600
python3 src/harness/sqlancer_bench.py run --jar $FUZZ_WORK/sqlancer/target/sqlancer-2.0.0.jar --engine postgres --oracle NOREC --port 5498 --timeout-seconds 600
```

---

## 4. Smoke Test Results (Queries/s & Findings)

Only this summary table is tracked in git; the raw bug logs (`120` `database<k>.log` files from the smoke runs) were archived outside git in `sqlancer_smoke_logs.zip`.

| Engine | Oracle | Run Duration | Queries Executed (SQLancer stdout) | Active Throughput (queries/s) | Logged `-cur.log` Statements | Crashes / Aborts | Notes |
|---|---|---|---|---|---|---|---|
| **TiDB** | `WHERE` | 600s active (4,078.6s wall across Mac sleep) | 1,097,758 | 1,000–3,174 q/s | 171,772 | 4 (`database0..3.log`) | All 4 are `ZEROFILL` + `UNION ALL` false positives (`"00000000000"` / `"0168..."` vs `"0"` / `"168..."`); see MySQL 26.10 comparison below |
| **TiDB** | `DQP` | 600.4s | 184,832+ | 322–422 q/s (716.7 stmt/s in `-cur.log`) | 430,320 | 0 | Clean exit (`rc=0`), 0 errors |
| **MySQL** | `TLP_WHERE` | 105.2s (run 1) / 419.4s (run 2) | 489,789 / 346,872 | 1,313–7,574 q/s | 2,139 / 2,170 | 100 | Stopped at SQLancer's 100-abort cap due to macOS APFS `Punch hole not supported` on InnoDB `COMPRESSION` |
| **MySQL** | `DQP` | 600s active (4,078.9s wall across Mac sleep) | 70,764+ | 131–151 q/s | 315,114 | 14 | All 14 aborts were the same macOS APFS `Punch hole not supported` error |
| **PostgreSQL** | `QUERY_PARTITIONING` (no `--num-queries`) | 600.8s | 416,429 | ~693 q/s mean (up to 1,551 q/s) | 103,437 | 2 | Both were `OutOfMemoryError: Java heap space` after >100k queries in one DB |
| **PostgreSQL** | `QUERY_PARTITIONING` (`--num-queries 5000`) | 600.5s | 160,701 | ~268 q/s mean | 1,335 | 0 | Clean exit (`rc=0`), 0 OOMs |
| **PostgreSQL** | `NOREC` | 600s active (1,575.7s wall across Mac sleep) | 234,879 | 5–2,792 q/s | 12,595 | 0 | Clean exit (`rc=0`), 0 errors |

### TiDB `ZEROFILL + UNION ALL` Check (vs MySQL 26.10.0.1)
Replaying the 4 TiDB `WHERE` mismatch patterns (`CREATE TABLE t0(c0 NUMERIC UNSIGNED ZEROFILL); INSERT INTO t0 VALUES (0), (1), (298042743), (1683906051);` with both `SELECT t0.c0 FROM t0` and `SELECT t0.c0 FROM t0 WHERE ... UNION ALL ...`, as well as the `STRAIGHT_JOIN` + `UNION ALL` pattern from `database3.log`) on both **TiDB `5d20b5fc`** and **MySQL `26.10.0.1`** shows that **both** engines drop the `ZEROFILL` metadata flag under `UNION ALL`:
* Using `mysql --column-type-info`, plain `SELECT` returns `Flags: UNSIGNED ZEROFILL NUM` (`Length: 11` on TiDB, `Length: 10` on MySQL for `decimal(10,0) unsigned zerofill`), whereas `UNION ALL` drops `ZEROFILL` (`Flags: UNSIGNED BINARY NUM` on TiDB, `Flags: NUM` on MySQL).
* Using SQLancer's JDBC driver (`ResultSet.getString(1)`), plain `SELECT` returns `00000000000`, `00000000001`, `00298042743`, `01683906051` on TiDB and `0000000000`, `0000000001`, `0298042743`, `1683906051` on MySQL, while `UNION ALL` returns unpadded `0`, `1`, `298042743`, `1683906051` on **both** engines.
* In SQLancer itself, `MySQLTableGenerator.java` explicitly suppresses `ZEROFILL` under `TLP_WHERE`, `PQS`, `DQP`, `EET`, and `EET_DML`, whereas `TiDBTableGenerator.java` still emits `ZEROFILL` unconditionally. Thus all 4 reports are SQLancer false positives rather than a TiDB incompatibility bug.

### `reach_replay.py` Verification
* **TiDB (`predicate_push_down`, 3 cases, max 50 queries):** `reached = 4 / 10` valid queries (`rate = 0.4`, `worker_problems = 0`).
* **PostgreSQL (`f_aggregate_processing_performed_before`, `f_append_mergeappend_consider_explicit`, 3 cases, max 50 queries):** `reached = 0 / 6` valid queries (`worker_problems = 0`).
* **MySQL (`derived_merge`, `subquery_to_derived`, `semijoin`, 3 cases, max 50 queries):** `derived_merge` = `5 / 5` valid queries (`rate = 1.0`); `semijoin` = `0 / 5`; `subquery_to_derived` = `0 / 5` (`worker_problems = 0`).

---

## 5. Problems Hit & Patches Applied

1. **PostgreSQL 19.0 SQLancer failure (`0 queries/s` out of the box) $\rightarrow$ `docs/paper/patches/sqlancer_pg19.patch`:**
   * **Root cause 1 (PG 19 changed error text):** `PostgresViewGenerator.java` expected `"materialized views must not use temporary tables or views"`, whereas PG 19 emits `"materialized views must not use temporary objects"`. `PostgresAlterTableGenerator.java` also needed `"cannot be performed on relation"` for `SET WITHOUT CLUSTER` on partitioned/non-clustered tables.
   * **Root cause 2 (Broken function signatures in `PostgresFunctionWithUnknownResult.java`):** SQLancer filters functions only by `pg_proc.proname`, not arity/argument types. Roughly 30 math/string entries omitted argument types or swapped types (e.g., `PG_IS_OTHER_TEMP_SCHEMA` had 0 args instead of `oid`; `REPLACE` and `SPLIT_PART` had 2 args instead of 3; `LEFT`/`RPAD` had `(INT, TEXT)` instead of `(TEXT, INT)`; `CEILING`/`COS`/`SIN`/`EXP`/`LN`/`LOG`/`ACOS`..`ATANH` had 0 args; `POWER`/`ATAN2`/`ATAN2D` had 1 arg instead of 2; `TRUNC2` passed `REAL, INT` instead of `DECIMAL, INT`), causing immediate `ERROR: function ... does not exist` aborts. Fixed the signatures in `PostgresFunctionWithUnknownResult.java` and added `"field position must not be zero"` (for `split_part(..., 0)`) to `PostgresCommon.java`.
   * **Why these errors did not break PostgreSQL $\le$ 18 (verified live against PG 18.7 vs PG 19.0):**
     1. *Wrong function signatures masked on PG $\le$ 18:* `PostgresCommon.getCommonExpressionErrors()` contains `"You might need to add explicit type casts"`. On PostgreSQL 18.7 (and earlier), **every** unresolved function call—both wrong-type (`left(1, 'a')`) and wrong-arity (`pg_is_other_temp_schema()`, `replace('a', 'b')`, `split_part('a', 1)`, 0-arg trig/math functions)—emits `Hint: No function matches the given name and argument types. You might need to add explicit type casts.`, so SQLancer silently swallowed every `ERROR: function ... does not exist` error (an unpatched 15 s run on PG 18.7 executed 26,642 queries at 932–2,229 q/s with 0 crashes while logging thousands of those errors in the server log). In PostgreSQL 19 (`src/backend/parser/parse_func.c:1034`), PG split `FUNCDETAIL_NOTFOUND` so wrong-arity calls emit `Detail: No function of that name accepts the given number of arguments.` **without** the `Hint:` line, exposing every wrong-arity enum entry as an `AssertionError`. Right-arity/wrong-type entries (`left`, `rpad`, `trunc2`) still emit the `Hint:` on PG 19, though fixing them lets SQLancer execute those functions cleanly (which in turn exposed `split_part(..., 0)`'s `"field position must not be zero"`).
     2. *PG 19 DDL error rewordings:* `src/backend/parser/analyze.c:3205` changed `"materialized views must not use temporary tables or views"` to `"materialized views must not use temporary objects"`, and `src/backend/commands/tablecmds.c:6848` changed `ALTER TABLE ... SET WITHOUT CLUSTER` on partitioned tables from `"cannot mark index clustered in partitioned table"` (PG 18.7) to `"ALTER action SET WITHOUT CLUSTER cannot be performed on relation ..."`.
   * **Result:** Throughput jumped from **0 q/s** (instant abort on every DB) to **693–1,551 q/s** (`QUERY_PARTITIONING`) and **up to 2,792 q/s** (`NOREC`) with **0 thread aborts**.
2. **Oracle names at commit `a513c877`:** `NoREC` does not exist in SQLancer's `tidb` or `mysql` providers (`TiDBOracleFactory` provides `WHERE`, `HAVING`, `QUERY_PARTITIONING`, `CERT`, `DQP`; `MySQLOracleFactory` provides `TLP_WHERE`, `PQS`, `CERT`, `FUZZER`, `DQP`, `DQE`, `EET`, `EET_DML`). Used `WHERE` + `DQP` on TiDB, `TLP_WHERE` + `DQP` on MySQL, and `QUERY_PARTITIONING` + `NOREC` on PostgreSQL.
3. **macOS Bash 3.2 `SCOPE[@]: unbound variable`:** Fixed `"${SCOPE[@]}"` $\rightarrow$ `"${SCOPE[@]+"${SCOPE[@]}"}"` in `src/harness/engines/pg_server.sh` and `mysql_server.sh`.
4. **macOS APFS InnoDB `Punch hole not supported`:** MySQL `COMPRESSION='ZLIB'/'LZ4'` fails on macOS APFS (`Compression failed with the following error : Punch hole not supported by the filesystem`), hitting SQLancer's 100-abort stop limit on `TLP_WHERE`. Linux ext4 does not have this limitation.
5. **PostgreSQL `OutOfMemoryError: Java heap space`:** Without `--num-queries 5000`, `QUERY_PARTITIONING` keeps >100k queries in one database state and hits JVM heap OOM; adding `--num-queries 5000` fixed it cleanly.
6. **Mac sleep during unattended runs:** Long runs stretched wall-clock duration when the laptop slept; on Linux (or with `caffeinate -i` on macOS) this does not occur.

---

## 6. Can `3 runs × 12 h` per Engine and Oracle Fit?
* **Confirmed 12 h RQ2 oracle configuration (per Prabhnoor, 10 Dec):** `DQP` on TiDB, `DQP` on MySQL, and `NOREC` on PostgreSQL (1 oracle per engine; optional extras if time remains: `TLP_WHERE` on MySQL and `QUERY_PARTITIONING` on PostgreSQL).
* **On this Mac (16 GB RAM, 10 cores):** Technically, running 1 engine + SQLancer uses ~3–4 GB RAM (2 GB server cap + ~1.5 GB JVM), so **1–3 single-threaded `(engine, oracle)` jobs** fit comfortably in 16 GB RAM and 10 cores (~10–12 GB peak). However, **3 reps × 12 h × 3 engines × 1 oracle = 108 engine-hours** (4.5 days sequentially, or ~36 hours if all 3 run in parallel), and **per `TODAY_2026-12-09.md`, the final 12-hour runs must NOT run on this Mac**—they will run on Prabhnoor's Linux PC (~16–19 Dec, each tool running alone) so hardware matches.

## Clean-environment rule (added 2026-12-10, Prabhnoor)

SQLancer issues `SET GLOBAL` (optimizer_switch, buffers, autocommit, ...). On 2026-12-10 that left the shared MySQL hunt
server polluted, and a switch-dependent bug (#122145) was reported as a default-settings bug. So `sqlancer_bench.py run` now:
- refuses to start while a hunt queue (`hunt-queue-ENGINE`) uses the same server;
- starts every repetition on a fresh server with a brand-new data dir (`mysql_server.sh fresh`, `pg_server.sh fresh`,
  `tidb_nightly.py restart`), and resets it again after the repetition;
- for PG, listens on 127.0.0.1 (JDBC needs TCP) and creates the `test` database;
- runs Java with `-XX:MaxRAMPercentage=75` (the default heap, 25% of the 2G cap, hit OutOfMemoryError within 30 s on PG).
The jar on the Linux PC is a513c87 + `patches/sqlancer_pg19.patch` (rebuilt 2026-12-10; 60 s PG NoREC smoke: 12.6K queries, no false reports).
