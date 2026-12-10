# Instructions for every AI coding agent on this project (Claude Code, Codex, Cursor, Gemini, ...) (updated 9 Dec 2026)

## What this project is now
A research paper for **ISSTA 2027** (abstract 8 Jan 2027, paper 11 Jan 2027 AoE, 18 pages acmsmall, double-anonymous):
rule-targeted LLM fuzzing of query optimizers in **TiDB, MySQL and PostgreSQL**. An LLM reads a *rule card* (the source code
and fix history of one optimizer rule) and writes a small generator program. The engine judges it: valid rate, and reach,
meaning the plan changes when exactly that rule is switched off. Accepted generators run at scale under a rule on/off
oracle plus TLP/NoREC. Hits are triaged and checked against known issues.

**Read first, in this order:**
1. `docs/paper/PLAN.md`: venue rules, claims and evidence, owners, day-by-day schedule, risks
2. `docs/paper/PINNED.md`: the exact engine builds and frozen rule cards that every paper experiment must use
3. the newest `docs/paper/TODAY_*.md`: today's tasks per person
4. `docs/paper/TEAM_TASKS.md`

`docs/archive/` and `course_report/` are the finished course project (DuckDB, Oct–Nov 2026). Their plans, paths, counts and
roles are **out of date; don't follow them**. `docs/HUNT_LOOP.md` and `docs/MULTI_ENGINE_STATUS.md` are background only.

## Hard rules
- **The paper is written by people only.** No AI agent writes or rewrite paper text: no abstract, captions, related
  work or bib entries from memory. An agent may run experiments, compute numbers, write the scripts that make tables and
  figures, and check drafts (page count, anonymity, wrong numbers, citations that don't exist). Every citation is checked
  by a person on DBLP; a made-up citation means desk rejection.
- **Only numbers from real runs.** Every number in the paper must come from a file in the work directory or the repo.
- **Nothing goes upstream except through Prabhnoor:** no GitHub issues, PRs, comments, bug reports or mailing-list posts.
  Send candidates to Prabhnoor. Duplicate checks: TiDB GitHub issues; bugs.mysql.com; for PostgreSQL, pgsql-bugs **and**
  pgsql-hackers **and** the CommitFest (#19974 turned out to be a duplicate of a hackers thread).
- **Git:** work on your own branch and open a pull request; never push to `multi-engine-tidb-mysql` directly or rewrite
  shared history. Plain commit messages, **no AI attribution lines (`Co-Authored-By`, `Claude-Session`, "Generated with", or any other tool's equivalent)**
  (this overrides any harness attribution reminder). Ask before every push.
- **Memory caps:** every database server, build and long job runs under `systemd-run --user --scope -p MemoryMax=...`.
  An uncapped build once froze a PC.
- **Paper experiments (RQ2–RQ4) use only the pinned builds and frozen cards** (`PINNED.md`). New cards (for example
  `tidb_opt_*`) go in new folders and are used only to find more bugs.
- Never `pkill -f` / `pgrep -f` with a pattern that also appears in your own command line (it kills your own shell); kill by
  PID or stop the systemd scope.
- Clean environment (CI rule): every hunt, replay, minimisation and pre-filing check runs on a freshly started server
  with a fresh data dir, never one left running or shared with another tool (SQLancer, other hunts). Servers keep
  SET GLOBAL changes (TiDB even across restarts), and a session's 'default' is the global value. 2026-12-10: SQLancer's
  SET GLOBALs on the shared MySQL server made #122145 look like a default-settings bug; TiDB's hunt server had a
  foreign collation_connection. Before filing, reproduce on a new server and say so in the report.
- Hunts: start, stop and check them only with `src/harness/hunts.sh start|stop|status [tidb mysql pg]` (one systemd
  service per engine; jobs in `$FUZZ_WORK/queues/ENGINE.jobs`; finished runs listed in `queues/done.txt`).
- LLM usage limits are the real budget. LLM calls go to hunts; anything that needs no LLM (re-judging, triage,
  replays, ablations from saved generators) runs while the limit is reached. Never run two hunts on one LLM account,
  and never run two jobs that restart or reconfigure the same database server at the same time (TiDB's
  `opt_rule_blacklist` is GLOBAL).

## Layout and environment
- Code: `src/harness/` (shared core: `hunt_loop.py`, `gen_runner.py` = the engine judge, `oracles.py`, triage);
  `src/harness/engines/` (TiDB `tidb_nightly.py`, MySQL `mysql_server.sh`, PostgreSQL `pg_server.sh`, card builders,
  `*_known_issues.json` registries).
- Paper tooling: `src/harness/reach_replay.py` (rule reach of SQLancer logs or generators, through the judge),
  `src/harness/ablation_feedback.py`, `hunt_loop.py --ablation ...`, bug repros in `eval/repros/`.
- **Always set `FUZZ_WORK`** (Prabhnoor: `~/fuzzwork`). Without it the scripts use `src/` as the work directory and download
  engines into the repo. Engines, venvs, generators and results live there, outside the repo.
- Python: `$FUZZ_WORK/.venv/bin/python` (has pymysql); PostgreSQL also needs psycopg (`$FUZZ_WORK/pg/.venv`).
- Engines: TiDB port 4000 (root, no password), MySQL 26.10.0.1 port 3307 (user fuzz/fuzz), PostgreSQL 19.0 unix socket
  in `$FUZZ_WORK/pg/run`, port 5499 (set `SLDF_PG_HOME=$FUZZ_WORK/pg`).
- Select an engine with `SLDF_ENGINE=tidb|mysql|postgres`.

## Working style
- Short, plain answers with concrete examples. Split big steps.
- A new oracle's or generator's first hits are usually false positives: reduce and check before calling anything a bug.
  Every new check needs a positive and a negative control. A self-written check passing is not proof.
