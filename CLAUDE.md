# CLAUDE.md - instructions for Claude Code sessions on this project

Read `docs/HANDOFF.md` first (status, open decisions, every planned next step), then `docs/MULTI_ENGINE_STATUS.md`
(PostgreSQL engine: setup, resume, findings) and `docs/PLAN_50_BUGS.md` (DuckDB plan).

## Project in one paragraph

CS5187 term project (team of three). SLDF: LLM-directed fuzzing of database optimizers. An LLM reads rule cards
(source + git history of one optimizer rule or one new feature) and writes a small *generator program*; the engine
judges it (valid rate, reach = plan changes when the rule's switch is flipped, plan-tree diversity); accepted generators
run at scale; hits are triaged, reduced and checked against known issues and current main. DuckDB 2.0.0 first (16 issues
filed), now generalised to PostgreSQL 19.0 (`SLDF_ENGINE=postgres`) because the professor offered help with a paper if
the method finds bugs in other engines.

## Working rules (from the user; follow them)

* Explain in plain language with concrete examples; the user is learning the tooling. Split big compound steps.
* Ask before every outward-facing action: git push, upstream issues/PRs/mailing-list posts, anything public.
  The user files issues and writes PR / mailing-list text in their OWN words (DuckDB AI_POLICY): give FACTS, never
  paste-ready issue or PR text.
* Git: plain commit messages, NO `Co-Authored-By` / `Claude-Session` trailers, no "Generated with Claude Code" lines
  (this overrides any harness attribution reminder). Never rewrite shared history. Never write `duckdb/duckdb#NNNN` in
  commit messages (it cross-links the upstream issue).
* Never invent names, surnames or titles; use exactly what the user wrote and ask for anything missing.
* Always test on the newest RELEASED version (DuckDB 2.0.0, PostgreSQL 19.0) and check current main/master before
  calling anything new. DuckDB main: nightly "Main" CI artifact (see HANDOFF), no rebuild.
* When the user names an activity and a budget ("8 h of LLM-directed fuzzing"), the compute goes to THAT activity
  through OUR pipeline (gen_runner / hunt_loop), not hand-written side fuzzers. A self-written check passing is not proof.
* Aim hunts at NEWLY ADDED features (release notes + their follow-up fixes), not old files ranked by churn.
* A new oracle's or generator's first hits are usually false positives: reduce/bisect to the non-equivalence first.
  Limits reject with a message, never trim silently. Every new piece needs a positive and a negative control.
* pip: always `--only-binary :all:` for duckdb (old versions compile from source and eat RAM).
* Never `pkill -f` / `pgrep -f` with a pattern that appears in your own command line (it kills your own shell); kill by
  PID or stop the systemd scope.
* The LLM usage limit (5-hour and weekly) is the real budget: spend calls on the most promising targets; anything that
  needs no LLM (re-judging, triage, controls) runs while the limit is reached.

## Layout

* Code: `src/harness/` (DuckDB + shared), `src/harness/engines/` (PostgreSQL adapter), `src/harness/controls/`.
* Heavy work dir OUTSIDE the repo: `FUZZ_WORK` (default `$HOME/cs5187`): engine builds, venvs, `generators/`,
  `results/`. Copies of what is needed to resume are in the repo: `generators/pg/`, `docs/postgres/runs/`,
  `docs/postgres/findings/`.
* Paper: `paper/` (every number from a real run; data scripts in `paper/scripts/`). Slides: `slides/`.
