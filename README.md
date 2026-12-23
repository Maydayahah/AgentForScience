# SciFlow

Generalizable scientific multi-agent harness implementing WHALES Lab Round 1 Coding/Design Test:

- **Project 1** — interactive web application where a natural-language analytical question is dynamically planned by role-specific LLM agents and executed through bounded tools on real OpenAlex data, producing interactive visualizations with full traceability.
- **Project 2** — partial independent replication of Wu, Wang & Evans (Nature 2019) on real SciSciNet v1 precomputed metrics using the same shared core, producing a Word report, figures and reproducible scripts.
- **Design Option A** — one paper-style architecture/workflow figure per project (`docs/design/`).

> **Current verified status:** R3 dual-project candidate + R4 real-LLM/WebKit evidence available locally. Real DeepSeek (`deepseek-flash`) end-to-end runs and real WebKit chart interaction evidence are now verified (`docs/REAL_LLM_EVIDENCE.md`). An isolated code-execution runtime is still **missing in this environment**, so arbitrary generated Python execution remains `BLOCKED` (fail-closed), never silently run on the host. Human review gates R0–R4 remain `HUMAN_REVIEW_PENDING`, and no external submission/publishing has been performed. See `docs/DELIVERY_CHECKLIST.md`.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Real data (small, documented subsets; raw/derived files are gitignored)
.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120
.venv/bin/python datasets/scripts/build_graph_views.py
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576

# Configure a real OpenAI-compatible LLM (required for real LLM plans)
cp .env.example .env    # set SCIFLOW_LLM_API_KEY

# Project 1 web app
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765

# Project 2 reproduction report
.venv/bin/python projects/reproduction/cli/reproduce.py
```

## Tests and evidence replay

```bash
.venv/bin/python -m pytest tests
.venv/bin/python scripts/replay_evidence.py <viz_artifact_id>
```

## Repository layout

```text
core/agent/          LLM provider abstraction (OpenAI-compatible, fail-closed blocked, mock for tests)
core/harness/        typed state, dynamic DAG planner, role agents, scheduler, revision, replay
core/tools/          generic versioned tool catalog, SQL/graph/viz guards, local d3@7.9.0
core/observability/  redacted append-only JSONL events + atomic SHA256 artifact manifests
projects/explorer/   FastAPI backend and minimal static interactive frontend (Project 1)
projects/reproduction/ paper question, CLI, DOCX report and figures (Project 2)
datasets/scripts/    reproducible real-data fetch/normalize/graph-view scripts
docs/                PROGRESS, REVIEW, DECISIONS, TEST_MATRIX, DATA_PROVENANCE,
                     PAPER_REPRODUCTION, DEMO, DELIVERY_CHECKLIST, design/
artifacts/evidence/  small curated sanitized manifests
.sciflow/runtime/    ignored full logs, raw data, artifacts
```

## Documentation index

- `docs/PROGRESS.md` — T0/deadline, stage results, elapsed/remaining
- `docs/REVIEW.md` — R0–R3 immutable commits and human review state
- `docs/DECISIONS.md` — ADR-001..005 (architecture, fail-closed sandbox, LLM blocker, safe computation)
- `docs/TEST_MATRIX.md` — PASS/FAIL/PARTIAL/BLOCKED/NOT_RUN with exact commands
- `docs/DATA_PROVENANCE.md` — real sources, filters, sampling, hashes, bias
- `docs/PAPER_REPRODUCTION.md` — methods, matched/different definitions, results, limits
- `docs/DEMO.md` — ≤5-minute walkthrough scripts (videos pending user recording)
- `docs/DELIVERY_CHECKLIST.md` — actual delivery state and remaining manual actions

Governance: `AGENTS.md` and `SCIFLOW_DEVELOPMENT_PLAN.md`.
