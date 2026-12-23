# Paper Reproduction Notes — Nature 2019

- **Target paper:** Wu, L., Wang, D. & Evans, J. A., "Large teams develop and small teams disrupt science and technology", Nature 566, 378–382 (2019), https://www.nature.com/articles/s41586-019-0941-9
- **Research question:** How does team size influence the balance between disruptive innovation and developmental research in science and technology?
- **Original method (public Nature page / Extended Data):**
  - Disruption defined on the focal paper's citation network via three subsequent-work counts: `n_i` (cites focal only), `n_j` (cites focal and its references), `n_k` (cites references only); main-text D0 (standard form `(n_i - n_j)/(n_i + n_j + n_k)`), Extended Data Fig. 5g variants D1–D4 including `D3 = n_i/(n_i + n_j)`.
  - Team size `m` = team member count; small teams `m <= 3`, large teams `m > 3`; main figures m=1..10, extended to 100.
  - >65M papers/patents/software, 1954–2014; 24,174,022 WOS research articles; robustness across 5–40 year windows and controls for year, topics, author and journal.
  - Main finding (Fig. 2; Ext. Data Fig. 3a): average disruption percentile decreases and median citations increase as team size grows.
- **Independent reference (validation only, never copied as project result):** SciSciNet data paper https://pmc.ncbi.nlm.nih.gov/articles/PMC10235093/ (Fig. 7(a)(b)).

## This project's reproduction (P08)

- **Data:** SciSciNet v1 `SciSciNet_Papers.tsv` deterministic 24 × 1 MiB byte-range sample: 70,303 real papers, 1876–2022; 49,303 in 1954–2014. Precomputed `Disruption`, `Team_Size`, `Citation_Count`, `Year`. Source/URL/hash in `docs/DATA_PROVENANCE.md` and `artifacts/evidence/p01_sciscinet_manifest.json`.
- **Harness usage:** `projects/reproduction/cli/reproduce.py` calls the shared `Harness` with the paper question and method notes (no cached final numbers). With DeepSeek configured, the dynamic LLM run `ed3f6cc3…` (`deepseek-flash`) completed 4/4 steps with no unrecovered error, while the strict evaluator conservatively returned `revise`; the separately labeled deterministic secondary analysis executes real read-only SQL through the shared `ToolRunner`, with all calls logged, and remains the authoritative report. See `docs/REAL_LLM_EVIDENCE.md`.
- **Matched definitions:** team size = author count; disruption = precomputed SciSciNet v1 score; small-team threshold m≤3; team-size bins 1,2,3,4–5,6–10,>10; citation count.
- **Different definitions / restrictions:** precomputed D instead of recomputation from complete citation neighborhoods; byte-range sample instead of full WOS 65M corpus; no author/topic/journal controls; median disruption used alongside mean where heavy-tailed outliers affect means.
- **Actual results:** see `artifacts/evidence/p08_reproduction_manifest.json` and `projects/reproduction/output/report.docx`. Median disruption decreases monotonically 0 → -0.00114, median citations increase 7 → 32, Spearman(log2 m, D) = -0.1296 (p≈1.02e-38), Spearman(log2 m, citations) = +0.2183 (p≈3.29e-108).
- **Verdict:** **PARTIAL** independent replication — directional agreement with the original finding, not exact numerical reproduction and no causal claim.
