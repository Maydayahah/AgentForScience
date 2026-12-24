# Paper Reproduction Notes — Nature 2019

- **Target paper:** Wu, L., Wang, D. & Evans, J. A., "Large teams develop and small teams disrupt science and technology", Nature 566, 378–382 (2019), https://www.nature.com/articles/s41586-019-0941-9
- **Research question:** How does team size influence the balance between disruptive innovation and developmental research in science and technology?
- **Original method (public Nature page / Extended Data):**
  - Disruption defined on the focal paper's citation network via three subsequent-work counts: `n_i` (cites focal only), `n_j` (cites focal and its references), `n_k` (cites references only); main-text D0 (standard form `(n_i - n_j)/(n_i + n_j + n_k)`), Extended Data Fig. 5g variants D1–D4 including `D3 = n_i/(n_i + n_j)`.
  - Team size `m` = team member count; small teams `m <= 3`, large teams `m > 3`; main figures m=1..10, extended to 100.
  - >65M papers/patents/software, 1954–2014; 24,174,022 WOS research articles; robustness across 5–40 year windows and controls for year, topics, author and journal.
  - Main finding (Fig. 2; Ext. Data Fig. 3a): average disruption percentile decreases and median citations increase as team size grows.
- **Independent reference (validation only, never copied as project result):** SciSciNet data paper https://pmc.ncbi.nlm.nih.gov/articles/PMC10235093/ (Fig. 7(a)(b)).

## This project's reproduction

### Data

SciSciNet v1 `SciSciNet_Papers.tsv` deterministic 24 × 1 MiB byte-range sample: **70,303 real papers**, 1876–2022; 49,303 in 1954–2014. Precomputed `Disruption`, `Team_Size`, `Citation_Count`, `Year`. Source/URL/hash in `docs/DATA_PROVENANCE.md` and `artifacts/evidence/p01_sciscinet_manifest.json`. `Disruption` is **precomputed** in SciSciNet v1 (full MAG-derived citation neighborhoods; commonly a 10-year window) and is **not** recomputed from the byte-range sample.

### Primary: Agent-driven reproduction (shared Harness, final run PASS)

- Entry point: `scripts/rev005_agent_reproduction.py` → shared `Harness` with real DeepSeek `deepseek-flash` (plans/SQL/report generated live; no cached final numbers). Input question/method notes: `projects/reproduction/prompts/research_question.md`.
- **Final run `7a184de3-2126-4995-965d-b978c7f94790` — PASS, evaluator `pass`** (`planner-v6`/`roles-v9`): 6-step LLM plan (`s1_inspect`, `s2_coverage`, `s3_main_analysis`, `s4_robustness`, `s5_viz`, `s6_report`), 9 LLM calls, 3 query artifacts (`944df7a3…` 20 rows, `e63b6494…` 28 rows, `033dfd47…` 16 rows), visualization `c046cc25-ea4a-4797-8526-8a56c9f4494f` (300,429 B, parents = all 3 query artifacts); full report in `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`.
- **Final Agent results (independently recomputed with pandas/scipy from the Parquet; `artifacts/evidence/rev005_report_query_consistency.json` → `overall_pass=true`):**
  - n = 70,303; small m≤3 n = 39,317 vs large m>3 n = 30,986
  - Mean Disruption 0.00407 vs −0.00075 (gap +0.00482); mean Citation_Count 26.51 vs 30.73 (gap −4.22)
  - Mean observation-level Disruption percentile 0.521 vs 0.469; Citation percentile 0.450 vs 0.518
  - Standard tie-corrected Spearman ρ(Team_Size, Disruption) = **−0.120**; ρ(Team_Size, Citation_Count) = **+0.144** (n=70,303)
  - Sensitivity ranks: C5 +0.327, C10 +0.305; window robustness (disruption/citations): W=5 −0.136/+0.202, W=10 −0.138/+0.213, W=20 −0.111/+0.199, W=40 −0.078/+0.134; year-stratified small-minus-large disruption gaps: 1950–1979 +0.00310, 1980–1999 +0.00859, 2000–2009 +0.00346, 2010–2022 +0.00248
  - Verification: 104/104 inline viz numbers traceable to query artifacts (2 arrays); WebKit `interaction_pass=true`; 9/9 required report claims match independent recomputation; 0 causal-language hits.
- **Honest history retained:** earlier runs were PARTIAL/FAIL/rejected — non-rendering viz (`d1b3a5cd…`), evaluator revise runs (`233ab764…`, `6230a9f0…`), code-dependency Binder FAIL (`12f31119…`), Pearson mislabel (`73cf16f1…`), fabricated R3/R4 arrays (`3c93b226…`), nested derived literals + min-rank Spearman (`b9fe2e5f…`), truncated non-JSON abort (`b1647f95…`). Evidence files `artifacts/evidence/rev005_*`; full table in `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`.

### Baseline: deterministic secondary analysis (fixed script, separately labeled)

- Entry point: `projects/reproduction/cli/reproduce.py` (fixed SQL through shared read-only `ToolRunner`, pandas/scipy/matplotlib, Word report). It is **not** the Agent-driven run and is labelled as deterministic in `projects/reproduction/output/report.docx` and `artifacts/evidence/p08_reproduction_manifest.json`. Its recorded LLM harness status reflects the 2026-12-23 P08 run (`ed3f6cc3…` PARTIAL/revise; see `docs/REAL_LLM_EVIDENCE.md`), not the later final Agent run above.
- Deterministic baseline results: median disruption decreases monotonically 0 → −0.00114, median citations increase 7 → 32; Spearman(log2 m, D) = −0.1296 (p≈1.02e-38), Spearman(log2 m, citations) = +0.2183 (p≈3.29e-108) on a deterministic 10,000-row sample; Welch t = 2.740 (p=0.00615), Kruskal–Wallis H = 184.85.

### Definitions

- **Matched definitions:** team size = author count (`Team_Size`); disruption = precomputed SciSciNet v1 score; small-team threshold m≤3; team-size bins 1, 2, 3, 4–5, 6–10, >10; citation count.
- **Different definitions / restrictions:** precomputed D instead of recomputation from complete citation neighborhoods; byte-range sample instead of full WOS >65M corpus; sample spans 1876–2022 (49,303 in 1954–2014) and is not a uniform random sample; no author/topic/journal fixed effects; median disruption used alongside mean where heavy-tailed outliers affect means; no causal claims.

### Verdict

**PARTIAL independent replication** — directional agreement with the original finding (small teams more disruptive, large teams more cited; median disruption decreasing, citations increasing with team size), not exact numerical reproduction of the >65M-paper study and no causal claim. Agent-driven final run is PASS (agent verification); human review remains `HUMAN_REVIEW_PENDING`.
