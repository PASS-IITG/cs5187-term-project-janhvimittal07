# Paper outline (ISSTA 2027: abstract 8 Jan, paper 11 Jan, 18 pp, double-anonymous)

**Working title:** Rule-Targeted LLM Fuzzing of Query Optimizers

## Problem
Logic bugs in query optimizers return wrong results silently. Existing oracles (SQLancer's TLP, NoREC and PQS; DQP; CERT)
generate queries at random and only rarely exercise a specific optimizer rule along with the preconditions it needs.
Optimizers have hundreds of rewrite rules, and most bugs sit in rare rule-data combinations.

## Key idea
1. **Rule cards:** for each optimizer rule (or switch), build a card from the engine's source and history: the code that
   implements it, its preconditions, and past fix commits with their tests.
2. **LLM-written generators:** an LLM writes a small program that generates many queries and data aimed at that rule, not
   individual queries. The generators are cheap to run thousands of times.
3. **Rule on/off oracle:** each query runs with the rule enabled and disabled (TiDB opt_rule_blacklist, MySQL
   optimizer_switch and hints, PostgreSQL enable_* settings); any difference in results is a candidate bug.
   Self-check queries with equivalent forms add coverage.
4. **Engine judge and automatic triage:** the engine measures each generator's reach and diversity and feeds that back to
   the LLM. Triage reduces each candidate, removes known bugs, and a cheaper model clusters candidates by root cause
   (180 raw hits became 7 clusters in one call).

## Contributions
- C1: the method (rule cards, generator synthesis, on/off oracle, judge feedback loop).
- C2: an engine-agnostic implementation for DuckDB, TiDB, MySQL and PostgreSQL.
- C3: **N new bugs** (so far 16 in DuckDB from the course project, plus 10 new: TiDB 8, MySQL 2 (PostgreSQL #19974 turned out to duplicate a pgsql-hackers thread); only 6 of the 16 DuckDB issues came from the current pipeline).
- C4: evaluation against SQLancer under equal budget, plus ablations.

## Evaluation (research questions)
- RQ1, effectiveness: new bugs per engine (confirmed and fixed), and the rules involved.
- RQ2, comparison: SQLancer (TLP, NoREC) vs ours, same wall-clock time per engine with repeated runs. Report unique bugs,
  rule/branch coverage, time to first bug, and cost in dollars.
- RQ3, ablations: without rule cards (generic prompt), without judge feedback, and Sonnet instead of Opus.
- RQ4, cost and automation: dollars per bug; how much triage and clustering reduce manual work.

## Results so far
| Engine | New bugs | Examples |
|---|---|---|
| DuckDB 2.0 | 16 (5 fixed) | course project |
| TiDB nightly | 8 | #74093 join-key cast drops rows; #74082/#74083 triaged major |
| MySQL 26.10 | 2 | #122042 LooseScan loses rows (default optimizer); #122041 BIT_OR |
| PostgreSQL 19.0 | 0 (1 duplicate) | #19974 whole-row IS NOT NULL folded to false (virtual generated columns, new in 19) |

## Timeline (superseded by PLAN.md)
| Dates | Work |
|---|---|
| 3–20 Dec | more hunts (target: about 25 new bugs); SQLancer baseline and ablations |
| 22 Dec | experiments frozen |
| 22 Dec–1 Jan | writing; full draft to Prof. Nongpoh on 1 Jan |
| 8 / 11 Jan | abstract, then paper |

## Risks and questions for the meeting
- **Novelty:** LLM-based database fuzzing is getting crowded. Our angle is per-rule targeting and generators instead of
  queries. Which related work should we position against most carefully?
- **Confirmations:** many reports are still awaiting developer confirmation.
- **Compute:** usage limits currently cap the number of hunts we can run.
- **Authorship and roles:** whether teammates from the course project are included.
