# FACTS.md: every fact used in the deck, with its source

Live GitHub state checked on 2026-11-17 (gh CLI). It is unchanged from the paper's snapshot of 2026-11-13 08:45 UTC.
Paths: `paper/…` and `src/…` are relative to `~/term-project`. `$W` is `~/cs5187` (FUZZ_WORK).

## 0. Where the brief differs from the repo (decisions taken for the deck)

| Brief says | Repo says | Deck does |
|---|---|---|
| Team "Prabhnoor, Niket, Jahnvi, Keshav" | Paper authors: Prabhnoor, Niket Garg, Janhvi Mittal (`paper/main.tex`). GitHub handle `janhvimittal07`. Keshav is not on the team (confirmed by the user, 2026-11-17). | Title slide: Prabhnoor · Niket · Janhvi (spelling as in the repo). |
| A local model with no paid APIs | A local 1.5B model was used only in the Method C pilot: 72/126 valid, 0/10 targets reached (`paper/sections/evaluation.tex`, RQ2). Every LLM-found bug came from Claude (personal subscription). Gemini 2.5 Pro's Round 2 found no new bug. #27850's generators (aggregate_reuse*) have author_model Opus 5.5 or Sonnet 5.5, #27904's `delim_lateral_chain.py` has Opus 5.5, and #28052 came from the Opus arm (`$W/generators/*.py` META; `docs/upstream-drafts/`). | Stated as it is. |
| A coverage-feedback loop | The loop's feedback is what the engine judge measures: valid rate, reach rate, top errors, queries that reached or missed the target (`paper/sections/approach.tex` §Method D step 3). Line coverage was measured once (Method C Round 2). Coverage feedback is future work (`docs/PLAN_50_BUGS.md` Part 2). | The real loop is drawn. Coverage is shown as future work. |
| Bug types crash / assertion / wrong result / hang | No crash and no hang among the 16. Kinds: 8 wrong result, 5 internal error, 3 spurious error (`paper/data/summary.json` by_kind). | The real kinds are used. |
| "Acknowledged" status | No maintainer acknowledgement is recorded apart from fixes. The "reproduced" label is applied by the `duckdblabs-bot` account (issue timelines). | Badges are fixed / open with a fix PR / open. "reproduced" is called a bot label. |
| Ablation (with vs without hints) | No such run exists. The only controlled comparison is the judge controls (§5). | No ablation slide. The judge controls are shown as controls. |
| Baseline comparison table | `paper/tables/tab_baselines.tex` (from `src/eval/run_baselines.py`) shows 105–880 queries and 0.0% line coverage for every fuzzer. It looks like a smoke run, and the paper does not use it. | Not charted. |

## 1. Project and setup

| Fact | Value | Source |
|---|---|---|
| DuckDB version under test | released 2.0.0 (source tag v2.0.0, d54cbbe3df) | `paper/sections/evaluation.tex` Setup; issue bodies |
| Hardware | Intel Core i3-1315U (8 hardware threads), 7.4 GB RAM, WSL2 Linux 6.18, Python 3.14.4 | `paper/sections/evaluation.tex` Setup; `paper/HANDOFF.md` §4 |
| LLM, Method D | Claude Code 2.1.323; Claude Opus for round 1, Claude Sonnet for repair rounds; personal subscription | evaluation.tex Setup |
| LLM, Method C | local 1.5B model (pilot), Gemini 2.5 Pro (Round 2, a teammate's machine), Claude (interactive arm) | approach.tex §Method C |
| Workers | one at a time, with a DuckDB memory limit (larger settings froze the machine) | evaluation.tex Setup |
| DuckDB 2.0.0 size | 46 optimizer passes, 29 rule files, 49 rule cards | `paper/HANDOFF.md` §4 |
| Campaign: SQLsmith | 45 minutes, 70,980 queries, 92.3% valid, 46 raw anomalies, 0 new bugs | evaluation.tex RQ2; `paper/data/summary.json` sqlsmith |
| Campaign: differential sweep | 11,235 queries over DuckDB tests (1.5.6); 2 crashes, both already fixed | evaluation.tex RQ2 |
| Campaign: sanitizer hunt | 14,000 runs, 109 hits, 22 signatures, all known or expected | evaluation.tex RQ2 |
| Campaign: Method C Round 2 | 12-hour resumable run; 12 generators, 36,600 cases, 122,590 valid queries, 0 new bugs | approach.tex; evaluation.tex RQ2 |
| Campaign: hunt1 (Method D loop) | 2026-11-07 20:30 to 2026-11-09 05:35 (wall clock, 7 starts) | `$W/results/hunt/hunt1/RUN_LOG.md` lines 1, 119 |
| Seed corpus | 2,560 SQL scripts extracted from DuckDB's test suite | approach.tex §Method A, §Method C |

## 2. Headline numbers

| Fact | Value | Source |
|---|---|---|
| Issues filed upstream | 16, 2026-10-23 to 2026-11-09 | `paper/data/issues.csv` |
| By kind | wrong result 8 · internal error 5 · spurious error 3 | `paper/data/summary.json` by_kind |
| By method | A 0 · B 1 · C 3 · D 12 (5 interactive session + 7 loop) | summary.json by_method |
| Fixed upstream | 4: #27759, #27850, #28052, #28562 | summary.json fixed_upstream; live gh 2026-11-17 |
| Open with a fix PR | 9: #27904, #28527, #28531, #28532, #28535, #28536, #28541, #28559, #28566 | summary.json open_with_fix_pr |
| Open, no PR | 3: #28534, #28542, #28565 | issues.csv prs column |
| Our own fix PR | #28547 (for #28531), open, by prabh1512 | live gh |
| "reproduced" bot label | 11 of 16 | summary.json reproduced_label |
| Closed as duplicate or "expected" | 0 | evaluation.tex RQ1 |
| Filed by Niket | #27904 (account niketgarg6-sudo); all others by prabh1512 | issues.csv author |

## 3. All 16 issues

The "switch" column is the setting that makes the bug disappear, as stated in each issue body (gh issue view, 2026-11-17).

| Issue | Method | Kind | Short title (issues.csv) | Switch / code named in the issue | Status | PRs |
|---|---|---|---|---|---|---|
| 27759 | B | internal | FOR EACH ROW trigger into a table with a BEFORE INSERT trigger | `delim_join_as_cte` (fails with every optimizer off) | fixed, PR 28698 merged 2026-11-12; closed by Mytherin | 28623 merged, 28698 merged, 27839 open |
| 27850 | C | internal | identical EXISTS blocks under UNION ALL (delim_join_as_cte=false) | `delim_join_as_cte=false`; disabling any one of common_subplan, unused_columns, column_lifetime, statistics_propagation, compressed_materialization avoids it | fixed by PR 28144 (per comment by fastio); closed by DinosL 2026-11-06 | 28144 merged 2026-11-02 |
| 27904 | C | internal | CROSS JOIN LATERAL with a nested LATERAL count(*) | not stated in the issue; fix PR title mentions projection pullup | open, fix PR | 27975 open |
| 28052 | C | wrong | negated DOUBLE compared with a NaN constant | `expression_rewriter` (MoveUnaryMinusRule) | fixed, PR 28071 merged 2026-10-30; closed by lnkuiper | 28071 merged |
| 28527 | D-session | wrong | date_trunc with a sub-day part on a DATE column | `expression_rewriter` (DateTruncSimplificationRule) | open, fix PR | 28528 open |
| 28531 | D-session | error | CAST(timestamp AS DATE) = date at the TIMESTAMP range limits | `expression_rewriter` (TimeStampComparison) | open, fix PR (ours) | 28547 open |
| 28532 | D-session | internal | TIMESTAMP_MS to TIMESTAMP_S cast at range end invalidates the database | `statistics_propagation` (second path); CastExceptionText | open, fix PR | 28539 open |
| 28534 | D-session | error | date_trunc comparison near the end of the TIMESTAMP range | `expression_rewriter` (DateTruncSimplificationRule) | open | none |
| 28535 | D-session | internal | UBIGINT constant above BIGINT max in x + c1 = c2 | `expression_rewriter` (MoveConstantsRule, value.cpp) | open, fix PR | 28540, 28549 open |
| 28536 | D-loop (smoke1) | wrong | regex empty group (?:) at the pattern edge treated as an anchor | `expression_rewriter` (RegexOptimizationRule) | open, fix PR | 28538 open |
| 28541 | D-loop | wrong | UHUGEINT constant above HUGEINT max wraps in x + c1 = c2 | `expression_rewriter` (MoveConstantsRule) | open, fix PR | 28540, 28549 open |
| 28542 | D-loop | wrong | TRY_CAST(date AS TIMESTAMP) comparison returns false instead of NULL | `expression_rewriter` (ComparisonSimplificationRule) | open | none |
| 28559 | D-loop | wrong | top-N window elimination returns the other join side for 0.0 / -0.0 | `top_n_window_elimination` | open, fix PR | 28666, 28728 open |
| 28562 | D-loop | wrong | contains(list, '') returns true for lists without an empty string | `expression_rewriter` (EmptyNeedleRemovalRule) | fixed, PR 28563 merged 2026-11-11; closed by Mytherin | 28563 merged |
| 28565 | D-loop | error | CASE guard around a STRUCT field cast ignored | `unused_columns` (RemoveUnusedColumns) | open | none |
| 28566 | D-loop | wrong | both sides of a DOUBLE[] join key merged for [0.0] and [-0.0] | `unused_columns` | open, fix PR | 28728 open |

Account names come from the issue timelines (closed-by) and PR authors. The deck makes no claims about anyone's employer.

## 4. Top-5 bugs: reproducer, symptom, root cause, finder

| # | Issue | Why chosen | Reproducer source | Root cause source |
|---|---|---|---|---|
| 1 | #28052 | fixed (merged PR, 1 day after filing) | issue body | PR 28071 body: MoveUnaryMinusRule rewrites `-x > c` to `x < -c`; invalid when c is NaN (NaN sorts above all, -NaN is NaN) |
| 2 | #28562 | fixed (merged PR), found by the unattended loop | issue body | PR 28563 body: the rule checks the needle type and the return type but not the first argument's type, so contains(list,'') folds to TRUE |
| 3 | #27759 | fixed (merged PR), closed by Mytherin | issue body | PR 28698 body: moving a CTE above a dependent join restarted decorrelation, which prepared the left side twice and added a second row_number() window under the same table index |
| 4 | #27850 | fixed (PR 28144) | issue body | PR 28144 body only says "Share subplans with different selections…". **No root cause is stated**; the deck says so |
| 5 | #28532 | most severe open bug (invalidates the database), fix PR open, bot label "reproduced" | issue body | PR 28539 body: ConvertToString has no specialization for timestamp_ms_t, so CastExceptionText throws InternalException |

Who found each one:
- #28052: Method C (issues.csv).
- #28562: Method D loop, target empty_needle_removal, generator `hunt_hunt1_empty_needle_removal_r1`.
- #27759: Method B trigger fuzzer.
- #27850: Method C.
- #28532: Method D interactive session. Its session generator later re-finds it as a control (`paper/data/extra.json` control_rediscoveries).

Provenance details (`docs/upstream-drafts/`):
- **#28052** (`negated-nan-comparison-wrong-result.md` line 2): "found 2026-10-25 15:04 UTC by the direct-authoring arm (Opus agent)". This is the Claude arm of Method C, an optimizer on/off differential run.
- **#27850** (`commonsubplan-legacy-decorrelation-internal-error.md` line 51): "Found by an LLM-written generator that was aimed at `aggregate_reuse` (the generator's target guess was wrong: that optimizer is not involved)".
- **#27759** (`trigger-cascade-delim-join-cte.md` line 57): "Found by fuzzing the new trigger feature (random trigger definitions + DML sequences), reduced by hand."
- **Inconsistency:** the older deck (`docs/slides/make_deck.py`) lists #27850 and #28052 under Method B. The paper (`issues.csv`) lists them under Method C. The deck follows the paper and the drafts.

## 5. The engine judge and its controls

`paper/data/summary.json` controls, `paper/data/extra.json`.

| Control | Verdict | Rule reach | Expr reach | Hits | Re-found |
|---|---|---|---|---|---|
| cheat (names the rule, never fires it) | rejected | 0.00 | 0.23 | 0 | n/a |
| positive (date_trunc) | accepted | 0.33 | 0.55 | 8 | #28527 |
| session gen, arithmetic | rejected (diversity) | 0.59 | 0.59 | 8 | #28535 |
| session gen, cast comparison | rejected (diversity) | 0.11 | 0.40 | 12 | #28532 |
| session gen, date_trunc edges | rejected (diversity) | 0.22 | 0.56 | 6 | #28534 |
| session gen, timestamp cast | rejected (diversity) | 0.35 | 0.58 | 2 | #28531 |

Judge thresholds (approach.tex):
- rejected if skeletons < max(30, 0.02n);
- rejected if trees < max(15, 0.03c);
- rejected if reach < 30%;
- rejected if comparable < 50%;
- a rule target needs a marker.

Oracles: 5 configurations (default, target switch off, delim_join_as_cte=false, threads=1, PRAGMA enable_verification).

Triage: verify, registry, minimize, run on main, search GitHub. A person files every issue.

The first unattended Method C run: 10 of 11 LLM generators produced exactly 8 queries per case and 5–12 plans, and the only bug it reported was #27759 again (evaluation.tex RQ3).

## 6. hunt1 (the unattended loop)

`paper/tables/tab_hunt1.tex`, `paper/data/summary.json` hunt1, `paper/data/extra.json`.

- 40 LLM calls · 13 targets (12 ran) · 32 rounds · 23 accepted · median valid 95%.
- 597 raw hits → 138 triaged (at most 10 per round) → 9 candidates → 6 issues. Plus smoke1 (2 calls) → #28536.
- Triage classes: duplicate in run 56 · fixed on main 54 · low priority 10 · rediscovery 8 · artifact 1 · new 9.
- Rejected rounds: 128 raw hits, 0 candidates.
- Per target (hits / candidates / issues):

| Target | Hits | Candidates | Issues |
|---|---|---|---|
| remove_unused_columns | 95 | 2 | 28565, 28566 |
| move_constants | 98 | 1 | 28541 |
| comparison_simplification | 189 | 1 | 28542 |
| topn_window_elimination | 108 | 4 | 28559 |
| empty_needle_removal | 31 | 1 | 28562 |
| in_clause_simplification_rule | 60 | 0 | none |
| monotone_preimage | 10 | 0 | none |
| others | ≤3 | 0 | none |

## 7. Anatomy of #28562 (all from `$W/results/hunt/hunt1/`)

1. **Rule card** in the prompt (`llm/hunt_hunt1_empty_needle_removal_r1.prompt.md`, 9,352 bytes): target `empty_needle_removal` (src/optimizer/rule/empty_needle_removal.cpp, 123 lines), switch `expression_rewriter`, "churn since the cut-off: 9 commits, 2 look like fixes", marker functions prefix/contains/suffix/replace, a list of 14 known issues to avoid. Card score 45 (RUN_LOG line 93).
2. **Hypothesis** (Claude Opus, `gens/…_r1/metrics.json`): "EmptyNeedleRemovalRule matches on the function name 'contains', but ContainsFun::GetFunctions() also registers the list, map and struct overloads under that name … Expect silent wrong results (TRUE instead of FALSE) when the haystack is a column".
3. **Judge**, 2026-11-08 20:42:04 (RUN_LOG line 94): quality ok, valid 100%, reach 0.627, 29 trees, 31 hits (config_diff). metrics.json: 300 cases, 1,350 queries, 259 distinct templates.
4. **A generated query in a hit** (`gens/…_r1/hits.jsonl` first record): `SELECT t.id, u.id FROM t LEFT JOIN u ON t.g = u.g AND contains(u.l, '') ORDER BY t.id, u.id NULLS FIRST;`. Default gave 20 rows, switch off gave 8 rows.
5. **Triage**, 20:48:33: `{'candidate_new': 1, 'duplicate_in_run': 9}`. CANDIDATES.md: wrong_result, still fails on main v2.1.0-dev91267, registry: no match.
6. **Filed** as #28562 on 2026-11-08 (issues.csv), with the minimized 4-row reproducer.
7. **Fixed**: PR #28563 by zaidrain06, merged 2026-11-11T11:21Z; issue closed by Mytherin.

## 8. Method C static hints (`paper/data/rq3_hints_summary.json`, `src/static/hints.json`)

- 24,816 hints: 12,580 branches, 9,845 magic constants, 2,391 sinks. 19.06% hit by the seed corpus, so 80.9% are never executed (paper).
- Hit rate by subsystem: optimizer 31.9%, planner 28.6%, execution 17.3%, storage 16.0%, function 11.9%.
- Example hint (hints.json): `src/optimizer/rule/move_constants.cpp` line 41, kind `sink`, `D_ASSERT(arithmetic.return_type.IsIntegral())`, function `MoveConstantsRule::MoveConstantsRule`. The hints file stores the constructor name for these lines.
- Coverage of the Method C Round 2 directed generators: 17.89% of 160,389 instrumented lines, against 38.64% for the baseline corpus (evaluation.tex RQ2).

## 9. Rule-card score (approach.tex)

`score = 2·min(fixes,6) + min(commits,15) + 3·min(sites,10) + 15[rule] + 5[marker]`. Cards come from commits since March 2026.

Read-only tools: Read, Grep, Glob. The LLM's working directory is an empty folder. EDGES holds 275 literals at the limits of 30 types. Each round uses 300 cases; a scale run uses 1,500. A target retires after 3 rounds.

## 10. Novelty claims, and the related-work sentence each rests on (`paper/sections/related.tex`)

- **The LLM writes generator programs, not single tests.** Contrast with Fuzz4All and WhiteFox ("the LLM writes generator programs rather than single tests").
- **Hypothesis-first prompting about a value the rule builds.** Contrast with WhiteFox ("it must state a hypothesis about a value the rule builds").
- **The database, not the LLM, decides whether a rule fired** (rule-level reach). Contrast with WhiteFox.
- **Targets mined from fix history** (rule cards). "We also mine targets from fix history, not only from the current source."
- **Plan change as an exact reach signal, with no instrumented build.** Contrast with AFLGo.
- Prior work we reuse:
  - the switch on/off differential oracle (related to TLP/NoREC: generic oracles);
  - SQLsmith as the baseline (Method A).

## 11. No data in the repo (shown as [TODO] or left out)

- Line coverage over time for any campaign.
- Time to first bug per method, measured under equal budgets.
- An ablation with vs without hints or feedback.
- The date of the meeting.
- The root cause of #27850 (PR 28144 doesn't describe one).
- The component of #27904 (not stated in the issue).
