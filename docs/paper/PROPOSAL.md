# Rule-Targeted LLM Fuzzing of Query Optimizers: progress and plan for ISSTA 2027

Deadlines: abstract **8 Jan 2027**, paper **11 Jan 2027** (AoE). Limit: 18 pages, acmsmall, double-anonymous.

## 1. Summary

Query optimizers apply hundreds of rewrite rules, and a bug in any one of them silently returns wrong results. Existing
logic-bug fuzzers (SQLancer's TLP, NoREC and PQS; DQP) generate random queries and rely on chance to trigger a
particular rule together with the conditions it needs.

**Our method targets one rule at a time.**
- **Rule card:** built automatically from the engine's source and history: the code that implements the rule, its
  preconditions, and past fix commits with their tests.
- **Generator:** an LLM (Claude Opus) reads the card and writes a generator *program* that produces thousands of queries
  and datasets aimed at that rule.
- **Oracle:** each query runs with the rule enabled and disabled (TiDB's rule blacklist, MySQL's `optimizer_switch` and
  hints, PostgreSQL's planner settings); any difference in results is a candidate bug.
- **Feedback:** the engine measures each generator's reach and diversity, and that goes back to the LLM for another
  round.
- **Triage:** candidates are shrunk to minimal repros and known bugs are filtered out. A cheaper model (Sonnet) then groups
  them by root cause, e.g. 46 raw hits become 1 bug.

## 2. Results so far

**DuckDB 2.0 (course project):** 16 confirmed issues, 5 fixed.

**New, 10 bugs (since 30 Nov; PostgreSQL #19974 later found to be a duplicate):**

| Engine | Bug | Setting |
|---|---|---|
| TiDB | #74093 join-key cast rewrite drops rows ('.5e1') | default |
| TiDB | #74145 expression-index substitution above LEFT JOIN: `IS NULL` gives NULL on null-extended rows | default |
| TiDB | #74082 outer-join elimination under LIMIT gives a wrong DISTINCT aggregate (triaged major) | default |
| TiDB | #74083 join reorder loses rows a RIGHT JOIN must keep (triaged major) | opt-in |
| TiDB | #74137 skew distinct-agg rewrite dedups '1' vs '1.0' as different | opt-in |
| TiDB | #74094 panic; #74095 and #74096 wrong results after decorrelation (#74096 severity/critical) | |
| MySQL 26.10 | #122042 semijoin LooseScan loses rows when types or collations differ | default optimizer |
| MySQL 26.10 | #122041 subquery_to_derived: BIT_OR over no rows gives NULL instead of 0 | opt-in |
| PostgreSQL 19.0 | (duplicate of a pgsql-hackers thread, CF 7494) #19974 whole-row `IS NOT NULL` folded to false (virtual generated column + dropped column, new in 19) | default |

- **Rediscoveries:** the hunts also re-found known bugs (e.g. TiDB #73029, #72850; MySQL #121020), which serves as a
  sanity check.
- **Cost:** about $8 per hunt (10 LLM calls, 1–2 h); repair rounds were cut from about $1.40 to $0.25 per call.

## 3. Evaluation plan

- **RQ1, effectiveness:** new bugs per engine (confirmed and fixed), the rules involved, default vs opt-in settings.
- **RQ2, SQLancer comparison:** same fixed time, same machine, same builds (e.g. 12–24 h × 2–3 runs per engine).
  - Detectability check: can SQLancer's generator and oracles even express our bugs?
  - Reach: rule reach of SQLancer's queries vs ours, using the same firing signal. This is likely the most persuasive
    figure.
- **RQ3, ablations:** without rule cards, without engine feedback, Sonnet instead of Opus.
- **RQ4, cost:** dollars per bug, and how much triage and clustering reduce manual work.
- **Time-travel benchmark (proposed):** check engines out at the commit before 15–20 historical bugs were fixed, and build
  rule cards only from history up to that date, so no fix test can leak in. Report how many are found blind and the
  median time to find them. TiDB rebuilds quickly at old commits; DuckDB uses old releases.

## 4. Problem formulation (draft for Section 3)

**Model.** A rule is r = (M_r, T_r): a match predicate over plans and a rewrite. Opt_R(q) chooses some plan from the plans
reachable using the rules in R (a fixed sequence for logical rewrites, a cost-based search otherwise).
r is **sound** iff ∀t: M_r(t) ⇒ ⟦T_r(t)⟧ = ⟦t⟧.

**Oracle proposition.** If every rule in R is sound and the executor is correct, then for every deterministic q and
database D, ⟦Opt_R(q)⟧_D = ⟦Opt_{R∖{r}}(q)⟧_D.
- A difference implies a bug *somewhere*, not necessarily in r: in a rule that fires in only one of the runs, or in an
  executor path that only one plan uses.
- Attribution: toggle rules one at a time to find the smallest set whose toggling changes the result.

**Exclusions** (each maps to an existing triage class):
- error vs result: SQL leaves evaluation order unspecified, so one plan erroring where the other returns rows is not a
  bug (triage marks these low priority);
- non-determinism: LIMIT without a total ORDER BY, floating-point SUM/AVG order, non-aggregated GROUP BY columns,
  time and random functions (triage marks these artifacts).

**Why random generation misses rules (motivation).** If r needs k independent conditions, each met with probability
p_i, then Pr[reach] = ∏ p_i (e.g. k = 4 with p_i = 0.1 gives 10⁻⁴). Independence is a simplification; back it with
measured reach.

**Metrics.**
- reach ρ_r = |{q : r fires on q}| / N, with "fires" meaning the plan changes when r is disabled;
- diversity: distinct plan trees;
- yield per hunt and per dollar.

**Precondition gap (unifying view).**
- P_impl is what the code checks; P_sem is the condition under which the rewrite is actually correct.
- P_impl ∖ P_sem is the **unsound** region: wrong results (this paper).
- P_sem ∖ P_impl is the **missed-optimization** region: performance (follow-up).

## 5. Ideas, with a priority for each

### For ISSTA 2027 (proposal: pick 1–2)

1. **Assumption checking (candidate core contribution).** The LLM states each rule's *semantic assumption*, e.g.
   "`t2.a IS NULL` equals the index's hidden column" or "deduplicating raw strings equals deduplicating numbers". The
   engine then evaluates both sides on thousands of edge values (NULL, '1.0', ' 1', 2-digit years, collation pairs,
   extremes). This has exact semantics and needs no SMT encoding. Any violation seeds a targeted hunt.
   Most of our bugs are violations of this kind:

   | Bug | Assumption | Counterexample |
   |---|---|---|
   | #74137 | raw-string dedup = numeric dedup | '1' vs '1.0' |
   | #74145 | hidden column = f(a) | f(NULL) on a null-extended row |
   | #74093 | CAST(CAST(s AS SIGNED) AS REAL) = CAST(s AS REAL) | '.5e1' |
   | #73029 | index-range value = compared value | 5 vs YEAR 2005 |
   | #122042 | index-order dedup = comparison dedup | 'A' vs 'a' |

   - A SQL prover (VeriEQL, SQLSolver, QED) can be added for the subset of rules it can express (join elimination,
     decorrelation, pushdown). Provers don't handle casts, collations, YEAR or JSON, which are where most of our bugs are.
   - About 1.5–2 weeks to build.
2. **Firing-condition falsification.** The LLM states when the rule fires; generated boundary cases test this against
   the actual firing signal.
   - "Predicted no, fired yes" means the rule fires outside its stated condition: a bug lead.
   - "Predicted yes, fired no" means the description is wrong: feed it back to the LLM.
   - This gives a measurable "description accuracy". It is falsification, not proof: proving firing conditions for
     C++/Go code would need symbolic execution with many stubs. A firing condition only affects targeting efficiency;
     the on/off oracle already prevents false reports.
3. **Precondition-boundary generation.** Generators produce queries that only just satisfy, and only just violate, each
   precondition. This is a small change, and it gives an easy ablation (with vs without).
4. **Cross-engine transplant.** For each bug, find the corresponding rule in the other engines, write a card for it and
   hunt there; e.g. #74145 and #19974 on MySQL and PostgreSQL. Even 1–2 hits would support the "engine-agnostic" claim.
5. **Time-travel benchmark:** see section 3.

### Maybe (if time)

- **Bandit budget over rules:** spend hunts according to bug history, code churn and reach. Easy, but low novelty.
- **Automatic fix PRs:** have the LLM patch the rule; the repro and the engine's tests must pass; send it as a PR. Good
  for the "fixed" count and a strong story, but CLA signing and reviews take time. Try 1–2 on TiDB.
- **Fix-completeness:** re-hunt rules after developers fix our bugs. Opportunistic.

### Follow-up paper

- **Missed optimizations, white-box.** Prior work is black-box: SCor (11 DBMSs), AMOEBA (equivalent query pairs) and
  APOLLO; compiler work includes Barany, Theodoridis et al. and Lampo. We have the rule's code and firing traces.
  Three oracles:
  1. P_sem ∖ P_impl with a soundness check, so each report says "safe to apply here, and N× faster when forced";
  2. the rule fires on q but not on an equivalent rewording q';
  3. the same rewrite fires in one engine but not in another.

  Developers often treat these as expected behaviour, so every report needs a measured speedup.
- **CockroachDB, and possibly Calcite.** Their rules are declarative (Optgen, operand patterns), so firing conditions can
  be checked fully formally.
- **Mutation-guided generator search:** plant bugs in a rule, and score generators by how many planted bugs they catch.
- **Failed proofs as generators:** the prover's counterexample becomes the test case.
- **Rule-pair hunting:** bugs that need two rules to interact.
- **More engines:** MariaDB (the MySQL adapter mostly reuses) and CockroachDB.

## 6. Points to discuss

1. **Positioning vs WhiteFox (OOPSLA'24) and DQP (SIGMOD'24):** an empirical, results-driven paper, or one core idea
   (assumption checking or time-travel)?
2. Which of the ISSTA ideas to prioritize, given 5 weeks?
3. **Team:** Niket and Janhvi want to join. How should authorship and roles work? Proposed:
   - Niket: the SQLancer comparison, and old builds for time-travel;
   - Janhvi: related work, the bug tracker, figures, and the background sections.
4. **Compute:** all hunts run on my personal Claude plan, and my teammates have no access. Could the lab support a month
   of plans, or apply for Anthropic research credits?
5. More engines (MariaDB) or deeper evaluation?
6. How often to meet; full draft by 1 Jan?

## 7. Timeline

| Dates | Work |
|---|---|
| 4–14 Dec | build assumption checking and/or time-travel; more hunts; SQLancer setup and detectability check |
| 14–21 Dec | SQLancer timed runs, ablations, time-travel runs |
| 22 Dec | experiments frozen |
| 22 Dec–1 Jan | writing; full draft on 1 Jan |
| 1–8 Jan | revisions; abstract on 8 Jan, paper on 11 Jan |
