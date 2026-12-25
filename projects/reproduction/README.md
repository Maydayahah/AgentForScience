# Project 2 — SciFlow Scientific Reproduction (Nature 2019)

**Standalone repository:** <https://github.com/Maydayahah/AgentForReproduction> (independent runnable repo for Project 2, with the shared `core/` vendored from monorepo commit `05eea80`; includes this folder, SciSciNet fetch script/metadata, rev005 scripts, tests, P2 evidence/docs and design figure). This monorepo copy remains at `projects/reproduction/` under <https://github.com/Maydayahah/AgentForScience>. Demo video: <https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/demo/project2_demo.mp4> (also `../../docs/demo/project2_demo.mp4` in the monorepo; synthetic TTS narration + burned-in captions, 3:00.4).

Agent-driven partial independent replication of a documented subset of Wu, Wang & Evans (2019), *"Large teams develop and small teams disrupt science and technology"* (Nature 566, 378–382; https://www.nature.com/articles/s41586-019-0941-9), using the **same shared core** as Project 1 (`core/agent`, `core/harness`, `core/tools`, `core/observability`).

## Architecture

See `../../docs/design/project2_reproduction.png` / `.pdf` / editable `.svg` (Design Test Option A). Standalone legend: `../../docs/design/FIGURE_LEGENDS.md` (Figure 2).

## Two explicitly separated paths

| | Agent-driven reproduction (primary) | Deterministic secondary analysis (baseline) |
|---|---|---|
| Entry point | `scripts/rev005_agent_reproduction.py` → shared `Harness` with real DeepSeek `deepseek-flash` | `projects/reproduction/cli/reproduce.py` (fixed SQL + pandas/scipy + matplotlib) |
| Planning | LLM Planner builds the DAG / steps / validation per run (`planner-v6`, `roles-v9`) | none (fixed scripted queries) |
| Execution | Data/Analysis/Visualization role LLM calls choose schema inspection, SQL, graph/viz publication; evaluator judges; Reporter writes the report | read-only SQL through the shared `ToolRunner`, labeled as deterministic |
| Report / outputs | run `7a184de3-2126-4995-965d-b978c7f94790` evidence, interactive viz `c046cc25…`, `../../docs/REV005_SCISCINET_AGENT_REPRODUCTION.md` | `output/report.docx`, `output/figures/fig1…png`, `fig2…png`, `artifacts/evidence/p08_reproduction_manifest.json` |

Both use the same real SciSciNet v1 byte-range sample (`datasets/derived/sciscinet_p2_subset.parquet`, 70,303 rows, 1876–2022) and the same `papers` DuckDB table; the Agent run does not call `reproduce.py` or copy cached numbers.

## Setup and reproduction

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Real SciSciNet v1 byte-range sample (70,303 real papers, 24 x 1 MiB HTTP ranges)
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576

# Configure a real LLM (required for Agent-driven reproduction)
cp .env.example .env   # fill SCIFLOW_LLM_API_KEY

# Primary: Agent-driven run through shared Harness + independent verification
.venv/bin/python scripts/rev005_agent_reproduction.py
.venv/bin/python scripts/rev005_report_consistency.py --out artifacts/evidence/rev005_report_query_consistency.json

# Baseline: deterministic secondary analysis report + figures
.venv/bin/python projects/reproduction/cli/reproduce.py
```

Without `SCIFLOW_LLM_API_KEY`, the Agent script/reproduce CLI report `BLOCKED_LLM_CREDENTIALS` / skip the dynamic plan and never fabricate an LLM result; the deterministic baseline still runs.

## Outputs and evidence

- `../../docs/REV005_SCISCINET_AGENT_REPRODUCTION.md` — final Agent-driven report (plan, data, methods, results, independent verification, rejected-run history, limits)
- `artifacts/evidence/rev005_agent_reproduction_evidence.json` — full sanitized evidence for run `7a184de3…`
- `artifacts/evidence/rev005_report_query_consistency.json` — independent pandas/scipy recomputation (`overall_pass=true`)
- `artifacts/evidence/rev005_repro_viz_v4_interaction.json/.png` — WebKit interaction evidence for the Agent visualization
- `projects/reproduction/output/report.docx` — deterministic secondary-analysis Word report with methods, tables, figures, comparison and limits
- `projects/reproduction/output/figures/fig1_team_size_disruption_citations.png`, `fig2_window_sensitivity.png`
- `artifacts/evidence/p08_reproduction_manifest.json` — deterministic run ID, hashes, binned numbers, statistics
- Earlier Agent runs that were `PARTIAL` / `FAIL` / rejected by independent consistency checks are retained under `artifacts/evidence/rev005_*` and listed in the REV-005 doc.

## Final Agent-driven results (real SciSciNet v1 precomputed metrics, run `7a184de3…`, PASS / evaluator pass)

Independent recomputation (`scripts/rev005_report_consistency.py`, pandas/scipy from the Parquet, independent of the run's SQL):

| Metric | Small teams (m ≤ 3) | Large teams (m > 3) | Difference |
|---|---:|---:|---:|
| n papers (all 70,303) | 39,317 | 30,986 | — |
| Mean Disruption | 0.00407 | −0.00075 | +0.00482 |
| Mean Citation_Count | 26.51 | 30.73 | −4.22 |
| Mean observation-level Disruption percentile | 0.521 | 0.469 | — |
| Mean observation-level Citation percentile | 0.450 | 0.518 | — |

- Standard tie-corrected **Spearman** ρ(Team_Size, Disruption) = **−0.120**; ρ(Team_Size, Citation_Count) = **+0.144** (n = 70,303)
- Sensitivity ranks: C5 ρ = +0.327, C10 ρ = +0.305
- Window robustness (Spearman disruption / citations): W=5 −0.136/+0.202; W=10 −0.138/+0.213; W=20 −0.111/+0.199; W=40 −0.078/+0.134
- Publication-year small-minus-large disruption gaps: 1950–1979 +0.00310; 1980–1999 +0.00859; 2000–2009 +0.00346; 2010–2022 +0.00248
- Verification: 3 query artifacts (`944df7a3…` 20 rows, `e63b6494…` 28 rows, `033dfd47…` 16 rows) + viz `c046cc25…` (300,429 B, hash verified); inline viz data 104/104 numbers traceable to query artifacts; WebKit `interaction_pass=true`; report 9/9 required numeric claims matched; causal-language hits 0.

Deterministic baseline results (separate fixed-SQL script, 10,000-row deterministic sample): Spearman(log2 team size, disruption) = −0.1296, Spearman(log2 team size, citations) = +0.2183; median disruption decreases 0 → −0.00114 and median citations increase 7 → 32 across team-size bins; binned counts 9,254 / 11,501 / 9,446 / 11,046 / 7,072 / 984.

Direction agrees with the original paper (small teams more disruptive, large teams more cited), with nuance: mean disruption is noisy for m>10 (n=984, heavy-tailed outliers), while median disruption decreases monotonically. This is a **partial independent replication**, not an exact reproduction.

## Scope and limitations (read before citing)

- **Partial independent replication / secondary analysis of precomputed metrics**, NOT a full reproduction of the 65M-paper WOS study and NOT a recomputation of D from complete forward/backward citation neighborhoods.
- SciSciNet v1 `Disruption` is precomputed on the full MAG-derived citation graph (commonly 10-year window); the byte-range sample cannot supply complete neighborhoods.
- Deterministic uniform byte-range sample is not a uniform random sample of papers; the sample spans 1876–2022 (49,303 rows in 1954–2014); no author/topic/journal fixed effects are available; no causal claim is made.
- Data-quality audit (see REV-005 doc): `PaperID` unique; 4 duplicate DOI rows share malformed `10.3324/%X`; missing values: DOI 2,776, DocType 4,614, Institution_Count 16,136, C5 14,064, C10 29,332.
- The evaluator runs before the Reporter (the report is a post-evaluation product, recorded explicitly in evidence); inline provenance verification is heuristic numeric traceability, not a formal proof engine.
- `BLOCKER-SANDBOX` remains: no verified isolated runtime, `code.execute_untrusted` is fail-closed `SANDBOX_UNAVAILABLE`; local backend has no auth/CSRF; human review gates remain `HUMAN_REVIEW_PENDING`.
