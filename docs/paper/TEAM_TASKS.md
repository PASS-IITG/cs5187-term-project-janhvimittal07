# Team tasks (ISSTA 2027; experiments freeze 22 Dec, paper due 11 Jan)

> Roles and dates updated in PLAN.md (8 Dec): Janhvi also extracts tidb_opt_* rule cards; Niket also logs SQLancer queries for the reach replay.

Work on your own branch off `multi-engine-tidb-mysql` and merge through pull requests. Do not file anything upstream:
send candidate bugs to Prabhnoor, who files everything (this avoids duplicate reports).

## Niket: SQLancer baseline (RQ2)
Goal: a fair, equal-budget comparison against SQLancer on the same engine builds we fuzz.
1. Build SQLancer (https://github.com/sqlancer/sqlancer, Java 11+, `mvn package -DskipTests`). Record the commit hash.
2. Engines and versions, which must match ours exactly:
   - TiDB nightly at commit 5d20b5fc (unistore, port 4000); exact versions and hashes in PINNED.md
   - MySQL 26.10.0.1 (port 3307)
   - PostgreSQL 19.0 (port 5499)
   - DuckDB 2.0.0
   Ask Prabhnoor for the server scripts in `src/harness/engines/`.
3. Oracles: TLP (WHERE, HAVING, aggregates) and NoREC on each engine, plus SQLancer's query-plan-guided mode if available.
4. Budget: 3 runs × 24 h per engine per oracle. Use the same memory cap as our hunts (systemd-run MemoryMax).
5. Every reported mismatch: reduce it (SQLancer has a reducer), then deduplicate by root cause. Check each against the
   known-issues files (`src/harness/engines/*_known_issues.json`) and our filed bugs. Fill one row per unique bug in a
   sheet: engine, oracle, time found, SQL, root cause, and whether it is already known or one of ours.
6. Also note crashes and false positives separately; reviewers ask about both.
Deliverable: `docs/paper/sqlancer_results.csv` plus a short note on setup problems. Target date: 18 Dec.

## Janhvi: related work, bug tracking, writing
1. Related-work table (`docs/paper/related_work.md`). Columns: tool, venue/year, engines, oracle, test generation
   (random, grammar, LLM, ...), does it target specific optimizer rules?, bugs found.
   Must cover:
   - SQLancer (PQS, NoREC, TLP)
   - DQP (SIGMOD'24)
   - CERT
   - EET
   - Radar
   - TQS
   - Reaper, "Fix One, Miss Another: Leveraging Historical Bug Fixes to Uncover Residual Bugs in Database Systems" (arXiv 2611.07739, Nov 2026, venue not stated yet): mines fix commits, LLM agents write SQL for sibling constructs; 61 bugs in MySQL, MariaDB, OceanBase, CockroachDB. The closest recent competitor: read it fully
   - (authors and venue to verify on DBLP; PDF: microsoft.com/en-us/research/wp-content/uploads/2016/02/ruletesting-sig09.pdf) "A framework for testing query transformation rules" (SIGMOD'09, Microsoft): generates queries per rule and measures rule coverage; the closest prior idea to ours, so we must state the difference precisely
   - WhiteFox (OOPSLA'24, LLM tests for compiler optimizations: our closest analogue)
   - Fuzz4All
   - recent LLM-based DBMS fuzzers (2024–2026)
   Read them properly; the novelty argument depends on this. Target date: 12 Dec.
2. Bug tracker (`docs/paper/bugs.csv`): every bug we found, with its link, engine, status (filed, confirmed, fixed),
   severity, the rule involved, and whether it appears on default settings. Check status every 2–3 days and post a polite
   ping on reports with no response after a week (draft the ping for Prabhnoor on MySQL and PostgreSQL).
3. Draft the Background and Related Work sections (LaTeX, acmart acmsmall). Target date: 20 Dec.
4. Figures: the overview diagram of the pipeline (rule card → LLM generator → on/off oracle → judge → triage).

## Prabhnoor
Hunts, ablations (no rule cards, no judge feedback, Sonnet only), triage, filing, method and evaluation sections,
and contact with Prof. Nongpoh.
