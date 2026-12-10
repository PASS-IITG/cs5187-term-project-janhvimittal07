# Generalising the method across engines: outline for review (not paper prose)

## 1. Model
- Engine E, rule set R, query Q, configuration c. P(Q,c) = plan, ⟦Q⟧ = result multiset.
- **Plan signature** σ_r: a predicate over EXPLAIN output that holds iff rule r fired
  (e.g. PG: absence of `Subquery Scan` = subquery pulled up).
- **Disabler** D for r: a transform of the config, the query, or both, with
  1. Semantics: ⟦D(Q)⟧ = ⟦Q⟧ (argued per disabler, by construction)
  2. Effect: σ_r(P(Q)) ∧ ¬σ_r(P(D(Q)))
- Oracle: ⟦Q⟧ ≠ ⟦D(Q)⟧ ⇒ bug. Reach(r,D,G) = fraction of generated Q satisfying (2).
- D usually disables a set S(D) ⊇ {r}. Coarse D = weaker attribution; report |S(D)|.

## 2. Prior oracles as instances of D (positioning)
| Work | D acts on | Targeted at a rule? |
|---|---|---|
| Elmongui et al., SIGMOD'09 (MS SQL Server) | rule off inside optimizer | yes: rule-exercising query generation + rule-off result compare. **Closest prior work** |
| DQP, SIGMOD'24 | hints + system vars | no (random plans); our RQ2 baseline |
| Mozi, ICSE'24 | configuration | no |
| EET, OSDI'24; JoinEquiv (arXiv 2606.23294) | query (equivalent rewrite) | no / joins only |
| TLP, NoREC | query (partition / unoptimisable form) | no |
| CODDTest, SIGMOD'25 | query (constant folding/propagation) | one optimisation family |
| TQS, SIGMOD'23 | query + schema split | joins |
| ShQveL (arXiv 2505.02012) | LLM extends generators with features | no |

**Contribution claim (suggested):** the oracle is not new. What's new is the *generator side*: for (r, D), an LLM
synthesises a generator maximising Reach(r,D) from rule source + preconditions + fix history, with engine feedback,
on black-box engines (no rule-firing instrumentation, unlike Elmongui'09 which needs optimizer internals).

## 3. Applicability condition ("most databases")
Rule r on engine E is testable iff:
1. Observable: some σ_r computable from EXPLAIN
2. Controllable: some D with a semantics argument and Effect on σ_r
3. Deterministic results (or made so: ORDER BY / multiset compare, no volatile functions)

Deliverable: table rules × {switch, hint, fence, none} for TiDB / MySQL / PG. "none" cells = stated limits.

## 4. Verified facts on our PG19 build (19.0, 2026-12-10)
- `enable_*` (25): mostly physical operators. **Logical ones exist:** `enable_self_join_elimination`,
  `enable_eager_aggregate`, `enable_distinct_reordering`, `enable_group_by_reordering`,
  `enable_presorted_aggregate`, `enable_partition_pruning`, `enable_partitionwise_{join,aggregate}`.
- pg5 targeted 16 PG19 release-note feature cards; **none of the logical switches above were hunted**.
- Fence `OFFSET 0` in FROM-subquery: blocks pull-up AND qual pushdown (plan keeps `Subquery Scan` + Filter above). Coarse: |S(D)| ≥ 2.
- Fence `OFFSET 0` inside `IN (subquery)`: does **not** block semijoin conversion (plan unchanged). Each fence needs this check.
- `WITH c AS MATERIALIZED` vs plain CTE: blocks inlining + pushdown (`CTE Scan` + Filter). Semantics caveats: volatile functions, data-modifying and recursive CTEs (excluded).
- Volatile-function fence: dropped (changes semantics).

## 5. Options (user decides)
- A. Formalism + table only (paper section, no new runs). ~0.5 day for table.
- B. A + PG hunt on the 8 logical `enable_*` switches (existing pipeline, no code change). ~1 hunt.
- C. B + fence disablers as an extra arm (card field `disabler`, judge diffs P(Q) vs P(D(Q)) via σ_r). ~1–2 days; competes with Δ (go/no-go 17 Dec).

## Sources
- Elmongui, Narasayya, Ramamurthy. A Framework for Testing Query Transformation Rules. SIGMOD 2009. https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/ruletesting-sig09.pdf
- Ba, Rigger. Keep It Simple: Testing Databases via Differential Query Plans. SIGMOD 2024. https://bajinsheng.github.io/assets/pdf/dqp_sigmod24.pdf
- Mozi, ICSE 2024. http://www.wingtecher.cn/themes/WingTecherResearch/assets/papers/paper_from_24/MOZI_ICSE24.pdf
- Jiang et al. EET. OSDI 2024. https://www.usenix.org/system/files/osdi24-jiang.pdf
- JoinEquiv. https://arxiv.org/abs/2606.23294
- Zhang, Rigger. CODDTest. SIGMOD 2025. https://arxiv.org/abs/2501.11252
- Tang et al. TQS. SIGMOD 2023. https://arxiv.org/abs/2602.21955
- ShQveL. https://arxiv.org/abs/2505.02012
- Ba, Rigger. QPG. ICSE 2023. https://arxiv.org/abs/2312.17510
- OFFSET 0 as standard pull-up fence (PG commit msg): https://www.postgresql.org/message-id/E1pK7WB-0059ny-O7%40gemulon.postgresql.org
