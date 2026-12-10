# ISSTA 2027 plan (written 8 Dec 2026; supersedes the timeline in OUTLINE.md)

## 1. Venue calibration (CFP, read 8 Dec)
- **Deadlines (AoE):**
  - abstract (mandatory): Fri 8 Jan
  - paper: Mon 11 Jan
  - author response: 22–25 Mar
  - first notification, which can be an early reject: 20 Apr
- **Two-phase review:** two reviewers read the paper first. If both are negative, it is rejected early, so the intro and the
  headline numbers must convince on their own.
- **Length and format:** 18 pages including any appendix. References and the Data Availability section don't count. Going
  over the limit means desk rejection. Template: `\documentclass[acmsmall,screen,review,anonymous]{acmart}`.
- **Double-anonymous:**
  - no names
  - our own work cited in the third person
  - links to bug reports filed from our accounts reveal who we are: cite them as "anonymized for review" or through an
    anonymized list in the artifact
- **Data Availability** is a required section before the references. Artifacts are "not mandatory" but inform the
  decision. Use anonymous.4open.science.
- **Review criteria:** importance, originality, soundness, verifiability and transparency, presentation.
- **AI policy:** ACM authorship rules. Fabricated or hallucinated citations mean desk rejection, and unattributed
  AI-generated content is banned. This matches the professor's rule:
  - **people write all the prose**
  - **every reference must be checked by a person against DBLP**, including the papers Claude suggested earlier and the
    venue tags in TEAM_TASKS.md
- **What QPG (ICSE'23, distinguished paper) did that we must match:**
  - 4 RQs: new bugs, coverage/unique plans versus baselines, efficiency versus baselines, and ablation plus configuration
  - baselines run 24 h × 10 repetitions, reported with Vargha–Delaney Â12 and Wilcoxon
  - bug table by engine and type, with confirmed and fixed counts
  - a Data Availability section with a Zenodo link
- **What we are missing:**
  - baselines and ablations
  - any statistics
  - a coverage or reach metric against the baselines
  - an artifact
  - a threats-to-validity section
  - an anonymized bug list

## 2. Claims, evidence, gaps
RQs: RQ1 new bugs · RQ2 rule reach vs SQLancer · RQ3 equal-budget vs SQLancer · RQ4 ablations · RQ5 cost and automation.

| Claim | Evidence needed | Have | Gap |
|---|---|---|---|
| C1. Finds new optimizer logic bugs in 3 mature engines | a bug table (engine, rule, default settings?, status) | 10 new (TiDB 8, MySQL 2); PG #19974 was a duplicate | confirmation status; more bugs (target 15+) |
| C2. Rule targeting reaches rules that random generation rarely reaches | how often each targeted rule fires per 1K queries, ours vs SQLancer | per-hunt reach logs | **replay SQLancer's query logs with rule tracing** (cheap; this is the core evidence) |
| C3. Beats SQLancer at equal budget | same machine, same wall-clock, 3 reps on TiDB, MySQL and PG | none | SQLancer runs; our RQ2 hunts on pinned builds |
| C3b. The gain comes from the generators, not only the oracle (Mozi already compares results across optimizer settings) | SQLancer's queries run through our on/off oracle | none | replay Niket's SQLancer logs through the oracle (no LLM calls, a few hours) |
| C3c. Generators beat writing queries directly | the LLM writes queries directly at the same dollar budget | none | new ablation hunt on TiDB (more important than Sonnet-only; drop that one first if the budget is short) |
| C4. Each component matters | ablations: no cards, no feedback, Sonnet only | saved r1…rk generators (106 files) | "no feedback" = replay r1 vs final (free); "no cards" and "Sonnet only" need new hunts |
| C5. Cheap and largely automated | API-equivalent cost per hunt and per bug; triage reduction (raw → clusters) | costs.jsonl (≈ $8.5 a hunt, 1–14 h); clustering logs | aggregate into one table |
| DuckDB | — | 16 issues, but **only 6 from hunt1** (the current pipeline); the rest came from course-era fuzzers | **report only the 6 under RQ1**; mention the other 10 as course-project prior work, or re-hunt DuckDB |

**Statistics:** with 3 repetitions, report each run and the median. Don't claim significance, or else get 5 or more
repetitions on TiDB only.

**Pin before RQ2 and RQ3:**
- engine commits, frozen at commits where our bugs are still unfixed, so rediscovery can be measured
- the rule cards, frozen, so newer git history cannot leak the fix commits into them
- the model IDs

**Memorization:** all our bugs are newer than the model's training cutoff, so rediscovery is not memorization. Put this
in the threats section.

### Deliverables
- **Figures and tables:**
  - pipeline overview (figure)
  - a motivating example (#74145, which shows on default settings)
  - bug table
  - reach table (our tool vs SQLancer, per rule)
  - RQ2 table and curve (bugs over time)
  - ablation table
  - cost table
- **Formal model (about 1 page inside Approach):** definitions of a rule r = (M_r, T_r) and the on/off oracle proposition with its exclusions; the reach model Pr[reach] = ∏p_i stated as a prediction that the rule-reach replay tests; one algorithm box for the hunt loop. No theorems for their own sake. The disagreement set Δ is a stretch goal: go/no-go on 17 Dec, judged by whether it rediscovers #74137 and #74145. Evidence for this scope: QPG, TitanFuzz and SQLxDiff (ISSTA'25) have no theorems, only definitions, equations and algorithm boxes, and their weight is in the evaluation (SQLxDiff spends about 45% of its pages there).
- **Sections** (≈ 18 pages): Intro 2, Background 1.5, Approach 4, Implementation 1, Evaluation 7, Discussion and Threats
  0.5–1, Related Work 1.5, Conclusion 0.5.
- **Artifact:** an export without `.git` (commit trailers contain names and session URLs) and without CLAUDE.md or home
  paths. Include the prompts, LLM responses, generators, rule cards, scripts and raw results.

## 3. Owners
- **Prabhnoor:**
  - pinning
  - RQ2 hunts and ablation hunts
  - triage and filing
  - reach instrumentation
  - writing the Intro, Approach and Evaluation
  - contact with the professor
- **Niket (built the driver and baselines in the course project):**
  - SQLancer setup, the PostgreSQL 19 patch and smoke tests on his Mac; the final RQ2 runs (one oracle per engine, 3 × 12 h, engines in parallel, each tool alone on the PC) run on Prabhnoor's Linux PC, about 16–19 Dec
  - query logs for the reach replay
  - writing the Implementation section and the RQ2 subsection
- **Janhvi (built the static hints extractor in the course project, `src/static/`):**
  - extracting rule cards for `tidb_opt_*` from the source with static analysis: her skill, and the next hunt targets
  - related-work table and bug tracker; must also cover SQLxDiff and QTRAN (ISSTA'25) and arXiv 2505.02012 and 2510.06663 (LLMs for DBMS testing); check every venue on DBLP
  - writing the Background, Related Work and Threats sections
  - the pipeline figure
- **Claude:**
  - runs hunts
  - computes numbers and writes table and figure scripts
  - checks page counts, references and anonymity
  - critique passes
  - **writes no paper prose**
- **Claude accounts:**
  - Prabhnoor's Pro: daytime orchestration and checks
  - the lab seat, shared by Niket and Janhvi: overnight hunts (one hunt ≈ one 5-hour window)
  - never two hunts on the same account at once

## 4. Day-by-day (each person 2–4 h; P = Prabhnoor, N = Niket, J = Janhvi; ⏵ = runs unattended)
| Date | P | N | J | Machines / ⏵ |
|---|---|---|---|---|
| Tue 8 Dec | plan; push; pin commits and cards | install SQLancer; pull the engine scripts | read QPG, Mozi and DQP | — |
| Wed 9 | reach instrumentation (per-rule fire counts) | engines on his PC at pinned versions | static card extractor design | — |
| Thu 10 | ablation: "no feedback" replay (no LLM) | 1-hour SQLancer smoke test on all 3 engines; enable query logging | cards: first 10 `tidb_opt_*` | ⏵ lab: tidb6 (new cards) |
| Fri 11 | intro outline (bullets); confirm SQLancer config | SQLancer TiDB TLP rep 1 (12 h) | related-work table | ⏵ N-PC SQLancer; lab: RQ2 ours TiDB rep 1 |
| Sat 12 | triage tidb6; file | TiDB NoREC rep 1 | cards: next 10 | ⏵ SQLancer; lab: RQ2 ours TiDB rep 2 |
| Sun 13 | write the Approach (part 1) | TiDB reps 2–3 (both oracles, run in parallel under memory caps) | Background notes | ⏵ |
| Mon 14 | reach replay of SQLancer's TiDB logs | MySQL reps 1–3 | bug tracker update | ⏵ lab: RQ2 ours TiDB rep 3 |
| Tue 15 | write the Approach (part 2) | MySQL (continued) | write Related Work | ⏵ lab: RQ2 ours MySQL rep 1 |
| Wed 16 | ablation: "no cards" TiDB | PG reps 1–3 | write Related Work | ⏵ Pro: no-cards; lab: MySQL rep 2 |
| Thu 17 | ablation: "Sonnet only" TiDB | PG (continued) | pipeline figure | ⏵ Pro: Sonnet-only; lab: MySQL rep 3 |
| Fri 18 | **send the intro, motivating example and headline numbers to the professor** | dedup SQLancer findings | write Background | ⏵ lab: PG rep 1 |
| Sat 19 | triage; file | dedup against the known-issues files; fill the CSV | — | ⏵ lab: PG rep 2 |
| Sun 20 | reach replay for MySQL and PG | spare slot for failed runs | — | ⏵ lab: PG rep 3 |
| Mon 21 | spare slot (reruns); cost table | spare slot | write Threats | spare slot |
| **Tue 22** | **experiments frozen**; result tables (with Claude's scripts) | write Implementation | revise Background | — |
| Wed 23 | write Evaluation RQ1–RQ2 | write RQ2 setup | revise Related Work | — |
| Thu 24 | write Evaluation RQ3–RQ5 | review the Approach | review the Intro | — |
| Fri 25 | off | off | off | — |
| Sat 26 | write the Intro (full) | figures in LaTeX | bib: verify every reference | — |
| Sun 27 | Discussion, Conclusion, abstract; assemble; Claude checks pages and anonymity | proofread | proofread | — |
| **Mon 28** | **full draft to the professor** | build the anonymized artifact | bug tracker: final status | — |
| Tue 29 – Thu 31 | professor's comments; revise | test that the artifact works from a clean machine | revise her sections | — |
| Fri 1 Jan | revise (half day) | — | — | — |
| Sat 2 – Mon 4 | fix weak spots; Claude critique pass as a reviewer would | Data Availability section; upload to 4open.science | final check of references | — |
| Tue 5 – Wed 6 | second read by the professor; edits | page budget | consistency of figures | — |
| **Thu 7** | **submission-ready; register the abstract** | — | — | — |
| Fri 8 – Sun 10 | buffer (abstract deadline 8 Jan); last bug-status update | buffer | buffer | — |
| **Mon 11** | submit (at the latest; aim for 10 Jan) | | | |

## 5. Risks
| Risk | Fallback |
|---|---|
| Claude limits stall the hunts | ablations on TiDB only; "no feedback" by replay (free); cut RQ2 reps from 3 to 2 |
| SQLancer is unstable on TiDB, MySQL 26.10 or PG 19 | shorter runs (QPG cut TiDB to 6 h); report the crashes; keep at least 2 engines |
| Bugs not confirmed by mid-January | report filed, confirmed and fixed counts separately; status may be updated in the rebuttal |
| Few new bugs (the tidb5 hunt found none) | lean on C2 (reach) and rediscovery on pinned builds; frame bugs as qualitative evidence |
| Different hardware for the two tools | run each tool's RQ2 runs on the same machine, or pair them per machine; report the hardware; reach doesn't depend on time |
| Writing falls behind | the professor gets the sections early (18 Dec); cut the Discussion; move detail to the artifact |
| Not enough novelty (Mozi, DQP, WhiteFox) | per-rule reach evidence plus generators; the disagreement-set formalism is future work unless done by 20 Dec |
| A reference made up by an LLM | each one checked against DBLP by Janhvi; failing to check means desk rejection |
| Anonymity leak (issue links, git trailers, paths) | anonymized bug list; artifact exported without `.git`; Claude runs a grep check |
| Authorship and ordering not settled | ask the professor this week; it is needed before the 8 January registration |
| TiDB memory leak investigation | off the critical path; only after 22 December |
