# Pinned builds and cards for the paper experiments (RQ2–RQ5), from 9 Dec 2026

Every comparison run (ours, SQLancer, the ablations, the reach replays) uses exactly these builds. Niket: use the same
versions on your PC, and check the hashes.

| Engine | Build | Identity |
|---|---|---|
| TiDB | nightly v9.0.0-beta.2.pre-2755, unistore, released 2026-12-02T14:52Z | git `5d20b5fc6c415749b33f266cb935800c7bae2d77` |
| MySQL | 26.10.0.1 release, `mysql-26.10.0.1-linux-glibc2.28-x86_64-minimal.tar.xz` | sha256 `3dab03a331ca05f93f9fd09d0bbe965a74ef9c659731e3361eb662c491f5f6f1` |
| PostgreSQL | 19.0 release tarball, assertion-enabled build | tarball sha256 `a89fd70efbad6a08c7dbed8d4872e3af30170d9e5ca9dc7906523be95b4e692d`; git history for cards at `5c839a2a08b9b87a349be97371fac6c5a2873b10` (REL_19_0) |

**TiDB:** `~/fuzzwork/engines/tidb-nightly/PINNED` makes `tidb_nightly.py update` a no-op. Delete that file only after the
paper is submitted. Always set `FUZZ_WORK=~/fuzzwork`; without it, the scripts use `src/` as the work directory.

**Rule cards:** frozen at repo commit `9e89721` (`src/harness/engines/{tidb,mysql,pg}_cards.py`). Don't regenerate cards from
newer engine history for RQ2–RQ4: that history would contain the fixes for our own bugs. New cards (`tidb_opt_*`) are only
for finding more bugs (RQ1), and runs that use them are kept separate from the comparison runs.

**Models:** Opus writes round 1 and Sonnet repairs. Record the exact model IDs from each run's `costs.jsonl`.
