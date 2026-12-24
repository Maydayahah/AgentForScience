# REV-005 — Project 2: Agent-driven reproduction with the shared Harness (real LLM)

Status: **PARTIAL (honest)** — the Agent-generated plan, methods, SQL execution and report are real, evidence-grounded and avoid causal overclaim; the Agent-chosen visualization artifact does not render in a real browser, and the evaluator returned `revise`. Human review: `HUMAN_REVIEW_PENDING`.

## Explicit distinction: fixed script vs Agent-driven run

| | Deterministic secondary analysis (existing) | Agent-driven reproduction (this REV) |
|---|---|---|
| Entry point | `projects/reproduction/cli/reproduce.py` (fixed SQL, pandas/scipy, matplotlib figures, DOCX report) | `scripts/rev005_agent_reproduction.py` → shared `Harness` with real DeepSeek `deepseek-flash` |
| Planning | none (hard-coded queries) | Planner LLM generates the DAG, research methods and validation per step (`plan` artifact `6e108c5d…`, `planner-v3`) |
| Execution | fixed SQL run through the shared `ToolRunner` and labelled as deterministic | role agents choose schema inspection, write SQL, revise after a real `ParserException`, publish a visualization, evaluator judges, reporter writes the report |
| Outputs | `projects/reproduction/output/report.docx`, figures, `artifacts/evidence/p08_reproduction_manifest.json` | artifacts under `.sciflow/runtime/artifacts/<run>/` + `artifacts/evidence/rev005_agent_reproduction_evidence.json` |
| Shared input | same real SciSciNet byte-range sample (`datasets/derived/sciscinet_p2_subset.parquet`), same dataset scope notes (`datasets/metadata/sciscinet.json`) | same |
| Reuse | — | the Agent run does not call `reproduce.py` or copy cached numbers; its plan/SQL/report are generated live (verified from the run's LLM response artifacts and events) |

## Agent-driven run

- **Run ID:** `d1b3a5cd-e6cc-4ea1-be7e-f4ff74be0812`; session `rev005-…`; dataset scope `sciscinet`; provider `deepseek_openai_compatible`, model `deepseek-flash`; result **PARTIAL** (evaluator `revise`).
- **Request sent to the Planner:** target Nature 2019 paper (Wu, Wang & Evans, DOI via https://www.nature.com/articles/s41586-019-0941-9), the research question ("How does team size influence the balance between disruptive innovation and developmental research in science and technology?") and the method notes in `projects/reproduction/prompts/research_question.md` (D0/D3 variants, m ≤ 3 vs m > 3, 65M corpus scope, data scope declaration). The prompt text is stored verbatim in the evidence (`request_sent_to_planner`).
- **Generated plan (5 steps, 4 executable + report):**
  1. `s1_schema_profile` (dataset_inspect) — read dataset scope notes, profile rows/years/columns.
  2. `s2_core_team_disruption` (dataset_query) — team-size buckets m=1..10 and >10: n, mean/median disruption, disruption percentile, citations, references.
  3. `s3_robustness_controls` (dataset_query, depends s2) — small vs large contrast across citation-window presence (C5/C10), publication eras, document types, within-year percentile adjustment.
  4. `s4_figures` (viz_publish, depends s2+s3) — interactive HTML figure(s).
  5. `s5_report` (report, depends s2+s3+s4) — evidence-grounded report with caveats.
- **Execution:** `dataset.inspect_schema` ×2 PASS; SQL attempt 1 PASS (11 rows, buckets m=1…10/>10); robustness SQL attempt 1 FAIL `ParserException` → genuinely revised SQL attempt 2 PASS (26 rows across window/era/doctype strata); `viz.publish` PASS (artifact `8d7d32dc-2582-4e57-866f-1b482515e530`, 308,259 B). Completed steps: s1–s4; no failed/blocked steps; evaluator `revise` → PARTIAL.
- **Report:** written by the Reporter role; states source/sampling (70,303 rows, 1876–2022, byte-range not random), precomputed Disruption (not recomputed), directional agreement with Fig. 2 (mean percentile ~0.570 for m=1 → ~0.431 for >10; mean citations 25.8 → 49.9), robustness strata with n<30 cells suppressed, and explicit limitations: "Correlational only — no causal claims; no controls for topic, author, or field beyond year-era and DocType stratification", "not a full replication", "Disruption is precomputed". Causal-language scan: patterns `proves/causes/leads to/drives/…` → **0 hits**, explicit no-causal disclaimer present.
- **Evaluator:** `revise` with honest uncertainty — the ~308 KB HTML was not inspected fully, and rank correlations/small-vs-large test statistics claimed in the report exist only inside the visualization's inline data, not as inspectable `query_result` artifacts.

## Independent data-quality audit (done separately from the Agent)

Script `scripts/rev005_agent_reproduction.py::audit_data` runs read-only DuckDB over the parquet; full output in the evidence JSON.

| Check | Result |
|---|---|
| Sampling scope | 24 × 1 MiB byte ranges from the 17.6 GB `SciSciNet_Papers.tsv`; only complete lines with `Disruption`, `Team_Size>0`, `Year`, `Citation_Count` present; **70,303 rows**, years **1876–2022** (49,303 in 1954–2014; 21,000 outside the paper's window). Deterministic but **not** a uniform random sample — no population inference. |
| Duplicate records | `PaperID` unique (0 duplicates). `DOI`: 4 duplicate rows — 5 rows share the malformed placeholder-looking DOI `10.3324/%X`. No dedup applied (analyses keyed by PaperID; source kept as provided). |
| Missing values | `Disruption`, `Team_Size`, `Year`, `Citation_Count`, `Reference_Count`, `Date`: 0 missing (by sample construction). `DOI` missing 2,776; `DocType` empty 4,614; `Institution_Count` missing 16,136; `C5` missing 14,064; `C10` missing 29,332. |
| Team classification | `Team_Size` ∈ [1, 2935], median 3, no fractional or non-positive values. m ≤ 3: 39,317 rows; m > 3: 30,986 (all years). 1954–2014 subset: 30,201 vs 19,102; bins 1: 9,254; 2: 11,501; 3: 9,446; 4–5: 11,046; 6–10: 7,072; >10: 984. Definition matches Wu et al. (2019) (small m ≤ 3, large m > 3; SciSciNet author count). |
| Document types | Journal 59,258; empty 4,614; Conference 4,484; Repository 1,136; BookChapter 480; Thesis 184; Book 146; Dataset 1 — heterogeneous corpus, not WoS articles only. |
| Metric definitions | `Disruption` = precomputed SciSciNet v1 Wu et al. score (full citation graph); NOT recomputed here (no n_i/n_j/n_k). `Citation_Count` = cumulative, not field/year/doc-type normalized. `C5`/`C10` = precomputed 5/10-year citation counts (used only for availability strata). 4,186 rows have Disruption exactly 0. |
| Statistical limits | Independent full-subset statistics (1954–2014, n=49,303): Spearman ρ(log2 team size, disruption) = **−0.1299** (p≈1.9e-184); ρ(log2 team size, citations) = **+0.2058**; median disruption small/large = −0.000164 / −0.000511; median citations 10 vs 17. Statistically detectable but **small-magnitude rank associations** — descriptive only, no causal inference, no topic/author/journal controls, heavy-tailed disruption means for very large teams, byte-range sampling bias, precomputed metric scope mismatch. |
| Deterministic comparison | `p08_reproduction_manifest.json` (fixed script, 10,000-row deterministic sample) reports ρ_D = −0.1296, ρ_cit = +0.2183, same direction — consistent with the audit; both are labelled partial independent replications, not exact reproductions. |

## Real failure kept: Agent visualization does not render

- The Agent published `8d7d32dc-2582-4e57-866f-1b482515e530` (three-panel HTML, d3@7.9.0, 308,259 B) containing the caveat banner and three panel titles.
- In real WebKit (`scripts/wk_scenario.swift` and `verify_visual_interaction.swift`): `svgs=0`, `rects=0`, panel body innerHTML empty; screenshot `artifacts/evidence/rev005_repro_viz_interaction.png` shows only the caveat/titles; `interaction_pass=false`, EVENTS=0.
- Cause: the generated HTML omitted a height/flex layout for `.panel/.pbody` (rendered height ~19 px), so its own guard `if (W<10 || H<10) return;` skipped drawing SVGs. This is a genuine Agent artifact failure, consistent with the evaluator's `revise`; it is not hidden or patched with a question-specific workflow. The report's visual claim is therefore unsupported by rendering — noted in the evidence JSON (`visualization_functional_check`).

## Verdict

REV-005 = **PARTIAL**: Agent-driven planning, method generation, SQL execution with real error recovery, evaluation and an honest evidence-grounded report are all real and verified; the weakness is the non-rendering Agent visualization and the fact that the strongest correlation statistics live in report/viz prose rather than inspectable query artifacts. Deterministic secondary analysis remains separately labelled and is not merged with the Agent run.

## Commands

```bash
.venv/bin/python scripts/rev005_agent_reproduction.py
.venv/bin/python projects/reproduction/cli/reproduce.py   # fixed deterministic report (separate, unchanged role)
.venv/bin/python -m pytest tests -q
```
