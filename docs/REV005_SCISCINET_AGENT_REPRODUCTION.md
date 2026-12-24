# REV-005 — Project 2: Agent-driven reproduction with the shared Harness (real LLM)

Status: **PASS (agent verification, Final Delivery rerun)** — after generic harness fixes, the final real-LLM run `7a184de3-2126-4995-965d-b978c7f94790` is `PASS` with evaluator `pass`; its report numbers match an independent pandas/scipy recomputation, its visualization artifact's inline data is traceable to referenced query artifacts (104 numbers / 2 arrays verified), and the chart renders and responds in real WebKit (`interaction_pass=true`, tooltip captured). Earlier honest `PARTIAL`/rejected runs are retained below and in evidence. Human review: `HUMAN_REVIEW_PENDING` (agent PASS is not human approval).

## Explicit distinction: fixed script vs Agent-driven run

| | Deterministic secondary analysis (existing) | Agent-driven reproduction (this REV) |
|---|---|---|
| Entry point | `projects/reproduction/cli/reproduce.py` (fixed SQL, pandas/scipy, matplotlib figures, DOCX report) | `scripts/rev005_agent_reproduction.py` → shared `Harness` with real DeepSeek `deepseek-flash` |
| Planning | none (hard-coded queries) | Planner LLM generates the DAG, research methods and validation per step (final run plan `planner-v6`, 6 steps) |
| Execution | fixed SQL run through the shared `ToolRunner` and labelled as deterministic | role agents choose schema inspection, write SQL, revise after real SQL/role failures, publish a visualization, evaluator judges, reporter writes the report |
| Outputs | `projects/reproduction/output/report.docx`, figures, `artifacts/evidence/p08_reproduction_manifest.json` | artifacts under `.sciflow/runtime/artifacts/<run>/` + `artifacts/evidence/rev005_agent_reproduction_evidence.json` |
| Shared input | same real SciSciNet byte-range sample (`datasets/derived/sciscinet_p2_subset.parquet`), same dataset scope notes (`datasets/metadata/sciscinet.json`) | same |
| Reuse | — | the Agent run does not call `reproduce.py` or copy cached numbers; its plan/SQL/report are generated live (verified from the run's LLM response artifacts and events) |

## Final Agent-driven run (PASS)

- **Run ID:** `7a184de3-2126-4995-965d-b978c7f94790`; session `rev005-6aa173b7`; dataset scope `sciscinet`; provider `deepseek_openai_compatible`, model `deepseek-flash`; templates `planner-v6` / `roles-v9`; result **PASS**, evaluator **pass**.
- **Request sent to the Planner:** target Nature 2019 paper (Wu, Wang & Evans, https://www.nature.com/articles/s41586-019-0941-9), the research question and the method notes in `projects/reproduction/prompts/research_question.md`; stored verbatim in the evidence (`request_sent_to_planner`).
- **Generated plan (6 steps):**
  1. `s1_inspect` (dataset_inspect) — confirm columns/row count; no aggregates.
  2. `s2_coverage` (dataset_query) — coverage, team-size buckets, document types.
  3. `s3_main_analysis` (dataset_query) — team-size buckets, small-vs-large differences, observation-level percentile ranks, standard Spearman correlations.
  4. `s4_robustness` (dataset_query) — observation windows, publication-year strata, C5/C10 sensitivity.
  5. `s5_viz` (viz_publish) — four-panel interactive HTML (d3@7.9.0) built from the three query artifacts.
  6. `s6_report` (report) — executed by the Reporter after evaluation (post-evaluation capability, not an evaluation-time artifact).
- **Execution:** 9 real LLM calls (planner 1, data 5, visualization 1, evaluator 1, reporter 1) with completed tool calls `dataset.inspect_schema` ×2, `dataset.query_sql` ×4 (s4 needed attempt 2 after a real SQL failure and revision), `viz.publish` ×1. Completed steps `s1–s5`; no failed/blocked steps; 7 artifacts (request, schema, plan, 3 query results, visualization).
- **Artifacts:** queries `944df7a3…` (20 rows: window/year-stratum/C5-C10/spearman), `e63b6494…` (28 rows: coverage/buckets/small-vs-large/spearman), `033dfd47…` (16 rows: buckets/small-vs-large/spearman); visualization `c046cc25-ea4a-4797-8526-8a56c9f4494f` (300,429 B, parents = all 3 query artifacts).
- **Report:** states the byte-range sample caveat, precomputed `Disruption` (not recomputed), correlational only (causal-language scan: 0 hits; explicit no-causal disclaimer), and reports:
  - n = 70,303 papers (1876–2022); small (m ≤ 3) n = 39,317 vs large (m > 3) n = 30,986;
  - mean disruption 0.00407 (small) vs −0.00075 (large), gap +0.00482; mean citations 26.51 vs 30.73, gap −4.22;
  - mean observation-level disruption percentile 0.521 vs 0.469; citation percentile 0.450 vs 0.518;
  - **standard tie-corrected Spearman** ρ(Team_Size, Disruption) = −0.120, ρ(Team_Size, Citation_Count) = +0.144 (n = 70,303); ρ vs C5 +0.327, vs C10 +0.305;
  - window robustness (Spearman disruption/citation): W=5 (n=59,590) −0.136/+0.202; W=10 (n=43,828) −0.138/+0.213; W=20 (n=22,353) −0.111/+0.199; W=40 (n=6,038) −0.078/+0.134;
  - publication-year small-minus-large disruption gaps: 1950–1979 +0.00310, 1980–1999 +0.00859, 2000–2009 +0.00346, 2010–2022 +0.00248.
- **Evaluator:** `pass` with honest residual uncertainty: the report step is post-evaluation; the visualization's inline arrays matched its referenced query artifacts (104 numbers checked, 2 arrays); Spearman tie-handling details are not in artifact metadata, but the reported ρ values are consistent with rank-based computation (independently confirmed below with `scipy.stats.spearmanr`).

### Independent verification (not the Agent's self-report)

1. `scripts/rev005_report_consistency.py` recomputes the statistics directly from the Parquet with pandas/scipy (independent of the run's SQL) and checks three layers:
   - **Query artifacts vs independent recomputation:** frame n 70,303; small/large n 39,317/30,986; missing C5 14,064 / C10 29,332 / Institution_Count 16,136 (or non-null complements 56,239 / 40,971 / 54,167); means/citations; standard Spearman −0.12001253 / +0.14383347; bin m=1 mean percentile 0.57044.
   - **Visualization provenance and core values:** `validate_html_data_provenance` passed (2 inline arrays, 104 numeric literals all traceable to the 3 parent query artifacts); the embedded core values (39317, 30986, mean disruptions/citations, m=1 mean percentile) are present and match. WebKit probe (`viz.render_checked` PASS) and `scripts/verify_visual_interaction.swift` (`rev005_repro_viz_v4_interaction.json/.png`): `interaction_pass=true`, 3 dispatched events, tooltip shows `Team size m = 1, n = 11,493, Mean Disruption percentile: 0.5704, mean Disruption: 0.01418, mean Citation_Count: 25.76`.
   - **Report claims vs independent recomputation:** all 9 required numeric claims match (n, small/large n, 4 means, 2 standard Spearman ρ); no causal-language hits.
   - Evidence: `artifacts/evidence/rev005_report_query_consistency.json` → `overall_pass=true` (run_status_PASS, evaluator_pass, query match, viz provenance/core values, report claims all true).
2. **Independent data-quality audit** (`scripts/rev005_agent_reproduction.py::audit_data`, read-only DuckDB over the parquet; full output in evidence):

| Check | Result |
|---|---|
| Sampling scope | 24 × 1 MiB byte ranges from the 17.6 GB `SciSciNet_Papers.tsv`; only complete lines with `Disruption`, `Team_Size>0`, `Year`, `Citation_Count` present; **70,303 rows**, years **1876–2022** (49,303 in 1954–2014; 21,000 outside the paper's window). Deterministic but **not** a uniform random sample — no population inference. |
| Duplicate records | `PaperID` unique (0 duplicates). `DOI`: 4 duplicate rows — 5 rows share the malformed placeholder-looking DOI `10.3324/%X`. No dedup applied (analyses keyed by PaperID; source kept as provided). |
| Missing values | `Disruption`, `Team_Size`, `Year`, `Citation_Count`, `Reference_Count`, `Date`: 0 missing (by sample construction). `DOI` missing 2,776; `DocType` empty 4,614; `Institution_Count` missing 16,136; `C5` missing 14,064; `C10` missing 29,332. |
| Team classification | `Team_Size` ∈ [1, 2935], median 3, no fractional or non-positive values. m ≤ 3: 39,317 rows; m > 3: 30,986 (all years). 1954–2014 subset: 30,201 vs 19,102; bins 1: 9,254; 2: 11,501; 3: 9,446; 4–5: 11,046; 6–10: 7,072; >10: 984. Definition matches Wu et al. (2019) (small m ≤ 3, large m > 3; SciSciNet author count). |
| Document types | Journal 59,258; empty 4,614; Conference 4,484; Repository 1,136; BookChapter 480; Thesis 184; Book 146; Dataset 1 — heterogeneous corpus, not WoS articles only. |
| Metric definitions | `Disruption` = precomputed SciSciNet v1 Wu et al. score (full citation graph); NOT recomputed here (no n_i/n_j/n_k). `Citation_Count` = cumulative, not field/year/doc-type normalized. `C5`/`C10` = precomputed 5/10-year citation counts (used for availability/sensitivity strata). 4,186 rows have Disruption exactly 0. |
| Statistical limits | Independent full-subset statistics (1954–2014, n=49,303): Spearman ρ(log2 team size, disruption) = **−0.1299**; ρ(log2 team size, citations) = **+0.2058**; median disruption small/large = −0.000164 / −0.000511; median citations 10 vs 17. Small-magnitude rank associations — descriptive only, no causal inference, no topic/author/journal controls, byte-range sampling bias, precomputed metric scope mismatch. |
| Deterministic comparison | `p08_reproduction_manifest.json` (fixed script, 10,000-row deterministic sample) reports ρ_D = −0.1296, ρ_cit = +0.2183, same direction — both labelled partial independent replications, not exact reproductions. |

## Generic fixes implemented after retained failures (no case-specific workflow)

All fixes are generic Harness/tool rules; none encodes the paper's numbers, SQL or chart type.

1. **Preview completeness + truncation contract** (`core/harness/engine.py::_artifact_context`): query results with ≤400 rows and ≤45k compact chars are delivered to roles complete (`preview_complete=true`); larger ones keep 30 head rows with `preview_complete=false` and an explicit “never invent omitted rows” note. Previously 240-row robustness tables were truncated to 30 rows, causing fabricated series.
2. **Inline data provenance guard** (`core/tools/catalog.py::validate_html_data_provenance`, error `VIZ_DATA_UNVERIFIED`): every numeric literal in agent inline data arrays **and nested data objects** (e.g. `var DATA = {...}`) must be traceable to a referenced `query_result`/`graph_data`/`schema` artifact (verbatim or rounded from the same source value); strings are stripped, code-bearing blocks skipped, small config objects ignored. Derived values must be computed in SQL or at runtime in JS from copied values. Unit tests cover arrays, nested objects, rounded-source acceptance and fabricated literal rejection.
3. **Role prompts `roles-v9`**: standard tie-corrected Spearman must use average ranks inside `CORR`: `RANK() OVER (ORDER BY x) + (COUNT(*) OVER (PARTITION BY x) - 1) / 2.0` (earlier prompts allowed plain `RANK()`/`PERCENT_RANK()`, a min-rank variant giving −0.118/+0.142 here instead of the standard −0.120/+0.144); visualization roles must copy numeric literals verbatim, derive runtime values in JS/SQL instead of hardcoding them; evaluator/reporter receive `preview_complete` semantics and must flag fabricated or mislabeled series.
4. **Planner `planner-v6`**: never plan `analysis_compute` steps that rely on arbitrary code or inline whole-table computation; `code.execute_untrusted` is fail-closed unavailable, and all differences/shares/ranks/correlations/CIs must be produced by `dataset_query` SQL on the real dataset.
5. **Harness resilience** (`core/harness/engine.py`): a non-JSON/truncated role response now consumes a retry as `BAD_ROLE_OUTPUT` with revision feedback instead of aborting the whole run (unit test included).
6. **Existing guards retained:** browser render check (`VIZ_RUNTIME_ERROR`/`VIZ_EMPTY_RENDER`), graph provenance check, read-only SQL guard + DuckDB connection lockdown, fail-closed `code.execute_untrusted` (`SANDBOX_UNAVAILABLE`).

## Retained failure / rejection history (all evidence kept)

| Stage / run | What happened | Evidence |
|---|---|---|
| Initial `d1b3a5cd…` | 5-step plan, real SQL with `ParserException`→revision, evaluator `revise` (rank stats only inline; viz 308 KB not inspectable); viz `8d7d32dc…` did not render in WebKit (`svgs=0`, `interaction_pass=false`, panel height ~19 px) | `rev005_agent_reproduction_evidence_run1.json` (initial doc history), `rev005_repro_viz_interaction.json/.png` |
| `233ab764…`, `6230a9f0…` | PARTIAL: evaluator revise on percentile mislabel / missing tables / viz first attempt without graph data (correctly rejected then revised) | `…_run2.json`, `…_run3.json` |
| `12f31119…` | FAIL: plan used `analysis_compute` requiring unavailable code/graph tools; SQL BinderException cascaded → blocked | `…_run4_failed.json` |
| `73cf16f1…` | Harness PASS but report mislabeled Pearson `CORR()` (−0.0037/0.0075) as Spearman → rejected by audit; prompts strengthened | `…_run5_pearson_mislabel.json` |
| `3c93b226…` | Harness PASS but 30-row preview truncation led the visualization to embed **fabricated R3/R4 series** (e.g. `article` small_n 30000/25000, R3 values 0.006777/0.003106/0.002787) and M3 min-rank Spearman −0.118/+0.142 → rejected by new provenance/consistency checks | `…_run6_fabricated_viz.json`, `rev005_consistency_run6_fabricated.json` |
| `b9fe2e5f…` | Harness PASS but nested `var DATA` object hardcoded derived `n_gt` literals (3191, 4573, 6636, 9696, 21187) not in artifacts, and Spearman still min-rank −0.118/+0.142 → rejected; provenance extended to objects, Spearman prompt switched to average ranks | `…_run7_v8_rejected.json`, `rev005_consistency_run_v8_rejected.json` |
| `b1647f95…` | FAIL: planner asked for inline-code analysis; `analysis_agent` returned a 4000-token truncated non-JSON `code.execute_untrusted` payload; harness aborted with `model response does not contain a JSON object` and script crashed on missing evaluator → fixed by `planner-v6` + in-loop `BAD_ROLE_OUTPUT` revision | `rev005_failed_run_b1647f95_bad_json.json`, `core/harness/engine.py` |
| Final `7a184de3…` | PASS; standard Spearman −0.120/+0.144; visualization data 104/104 traceable; render + interaction PASS; report/query recomputation PASS | `rev005_agent_reproduction_evidence.json`, `rev005_report_query_consistency.json`, `rev005_repro_viz_v4_interaction.json/.png` |

Earlier non-rendering artifact `8d7d32dc…` is retained unchanged as a real Agent artifact failure; later runs (`3c93b226…` etc.) are retained as rejected evidence, never deleted or silently patched.

## Known limits (not hidden)

- SciSciNet sample is deterministic byte-range, not a uniform random sample; `Disruption` is the precomputed SciSciNet score, not recomputed from citation neighborhoods; figures are a partial independent replication, not a reproduction of the >65M-paper study.
- The consistency script verifies headline claims and provenance (numeric traceability of inline data); it is not a formal proof engine — unusual derived statistics must still be justified in the report, and the optional C5/C10/Institution non-null/missing claims are not repeated in this run's report (query tables still contain the coverage/percentile/Spearman values).
- `report` capability is executed post-evaluation and is not an evaluation-time artifact (explicitly recorded by the evaluator).
- `BLOCKER-SANDBOX` remains: no verified isolated container, `code.execute_untrusted` is fail-closed `SANDBOX_UNAVAILABLE`; local backend has no auth/CSRF; human review remains `HUMAN_REVIEW_PENDING`.

## Commands

```bash
.venv/bin/python scripts/rev005_agent_reproduction.py
.venv/bin/python scripts/rev005_report_consistency.py --out artifacts/evidence/rev005_report_query_consistency.json
swift scripts/verify_visual_interaction.swift .sciflow/runtime/artifacts/<run>/viz_*.html artifacts/evidence/rev005_repro_viz_v4_interaction.png artifacts/evidence/rev005_repro_viz_v4_interaction.json <run>
.venv/bin/python projects/reproduction/cli/reproduce.py   # fixed deterministic report (separate, unchanged role)
.venv/bin/python -m pytest tests -q
```
