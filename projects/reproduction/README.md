# Project 2 — SciFlow Scientific Reproduction (Nature 2019)

Backend-only reproduction of a documented subset of Wu, Wang & Evans (2019), *"Large teams develop and small teams disrupt science and technology"* (Nature 566, 378–382; https://www.nature.com/articles/s41586-019-0941-9), using the **same shared core** as Project 1 (`core/agent`, `core/harness`, `core/tools`, `core/observability`).

## Architecture

See `../../docs/design/project2_reproduction.png` / `.pdf` / editable `.svg` (Design Test Option A).

## Setup and reproduction

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Real SciSciNet v1 byte-range sample (70,303 real papers, 24 x 1 MiB HTTP ranges)
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576

# Optional: real LLM plan through shared Harness
cp .env.example .env   # fill SCIFLOW_LLM_API_KEY

.venv/bin/python projects/reproduction/cli/reproduce.py
```

Outputs:
- `projects/reproduction/output/report.docx` — Word report with methods, tables, figures, comparison and limitations
- `projects/reproduction/output/figures/fig1_team_size_disruption_citations.png`
- `projects/reproduction/output/figures/fig2_window_sensitivity.png`
- `artifacts/evidence/p08_reproduction_manifest.json` — run ID, hashes, binned numbers, statistics

## Actual results (real SciSciNet v1 precomputed metrics)

| Team bin | n | Mean D | Median D | Median citations |
|---|---:|---:|---:|---:|
| 1 | 9,254 | 0.01293 | 0.00000 | 7 |
| 2 | 11,501 | -0.00061 | -0.00025 | 11 |
| 3 | 9,446 | -0.00311 | -0.00031 | 12 |
| 4–5 | 11,046 | -0.00203 | -0.00038 | 15 |
| 6–10 | 7,072 | -0.00078 | -0.00061 | 20 |
| >10 | 984 | 0.00059 | -0.00114 | 32 |

- Spearman(log2 team size, disruption) = **-0.1296** (p ≈ 1.02e-38, n=10,000)
- Spearman(log2 team size, citations) = **+0.2183** (p ≈ 3.29e-108, n=10,000)
- Welch t-test small (m≤3) vs large (m>3) disruption: t = 2.740, p = 0.00615
- Kruskal–Wallis across bins: H = 184.85, p = 4.92e-38

Direction agrees with the original paper (small teams more disruptive, large teams more cited), with nuance: mean disruption is noisy for m>10 (n=984, heavy-tailed outliers), while median disruption decreases monotonically.

## Scope and limitations (read before citing)

- **Partial independent replication / secondary analysis of precomputed metrics**, NOT a full reproduction of the 65M-paper WOS study and NOT a recomputation of D from complete forward/backward citation neighborhoods.
- SciSciNet v1 `Disruption` is precomputed on the full MAG-derived citation graph (commonly 10-year window); the byte-range sample cannot supply complete neighborhoods.
- Deterministic uniform byte-range sample is not a uniform random sample of papers; no author/topic/journal fixed effects are available in this subset; no causal claim is made.
- **LLM planner status (with DeepSeek configured): `PARTIAL`** — dynamic `deepseek-flash` run `ed3f6cc3…` completed 4/4 steps without unrecovered error, but the strict evaluator returned `revise`. The report is produced by a separately labeled deterministic secondary analysis executed through the shared read-only SQL ToolRunner; it does not claim unverified LLM agency. See `docs/REAL_LLM_EVIDENCE.md`.
