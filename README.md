# Rule-Targeted LLM Fuzzing of Query Optimizers (TiDB, MySQL, PostgreSQL)

Team: Prabhnoor, Niket Garg, Janhvi Mittal (IIT Guwahati). Target venue: ISSTA 2027.

An LLM reads a rule card (source code and fix history of one optimizer rule) and writes a generator program; the engine
judges it (reach: the plan changes when exactly that rule is switched off) and runs it at scale under a rule on/off oracle.

* Start here: [`CLAUDE.md`](CLAUDE.md) and [`docs/paper/PLAN.md`](docs/paper/PLAN.md)
* Pinned engine builds for the experiments: [`docs/paper/PINNED.md`](docs/paper/PINNED.md)
* Code: `src/harness/` (core), `src/harness/engines/` (per-engine adapters)
* The finished CS-5187 course project (DuckDB, 16 issues, course report): [`course_report/`](course_report/), [`docs/archive/`](docs/archive/)
