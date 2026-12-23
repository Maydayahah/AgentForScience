# Project 1 — SciFlow Interactive Scientific Explorer

A runnable interactive web application driven by a generalizable LLM multi-agent harness. Natural-language questions are dynamically planned into a capability DAG and executed through bounded, versioned tools; every result is linked to real data, executed SQL/specs, structured events and SHA256 artifact manifests.

## Architecture

See `../../docs/design/project1_architecture.png` / `.pdf` / editable `.svg` (Design Test Option A).

- `core/harness/` — typed state, dynamic LLM planner, distinct role adapters (Planner/Data/Analysis/Visualization/Evaluator/Reporter), topological scheduler, bounded revision, deterministic validators, evidence replay.
- `core/tools/` — versioned generic catalog: schema inspect, read-only validated SQL, generic `graph.build`, `viz.publish`, artifact inspect, algorithm/library discovery, fail-closed untrusted code tool; inline `d3@7.9.0`.
- `core/observability/` — append-only redacted JSONL event ledger + atomic SHA256 artifact store.
- `backend/app.py` — single FastAPI process serving API + static frontend.
- `frontend/` — minimal HTML/JS/CSS with real event trace, artifact manifest, report, follow-up lineage, and sandboxed iframe renderer (`sandbox="allow-scripts"`, no `allow-same-origin`, CSP header).

## Setup (clean checkout)

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Real public data (OpenAlex ECNU stratified subset, 960 works, 2015–2022)
.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120
.venv/bin/python datasets/scripts/build_graph_views.py

# Optional for Project 2 dataset
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576

# Configure real LLM credentials (required for actual LLM runs)
cp .env.example .env    # fill SCIFLOW_LLM_API_KEY (+ base URL/model if not OpenAI default)

.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
# open http://127.0.0.1:8765
```

If `SCIFLOW_LLM_API_KEY` is absent, the app honestly reports `BLOCKED_LLM_CREDENTIALS` and does not fabricate an LLM result.

## Example demo questions (agents plan dynamically; no hardcoded chart flows)

1. `Show annual publication counts for East China Normal University from 2015 to 2022 and let me inspect the count for each year.`
2. `Show the co-authorship network for this dataset, arrange authors using a force-directed algorithm, encode research fields and let me click authors.`
3. `Reduce visual edge clutter by organizing the same collaboration relationships into a hierarchical edge-bundled view. Explain the hierarchy and compare with the ordinary graph.`
4. Follow-up: `Keep the same network, restrict it to the three most active research fields and highlight collaborations between different fields.`
5. Held-out: `Create a topic-by-year heatmap of the most active research fields.`

## Trace, replay and tests

```bash
.venv/bin/python -m pytest tests
.venv/bin/python scripts/replay_evidence.py <viz_artifact_id>
curl http://127.0.0.1:8765/health
curl http://127.0.0.1:8765/runs/<run_id>/events
curl http://127.0.0.1:8765/replay/<viz_artifact_id>
```

- Event ledger: `.sciflow/runtime/build-events.jsonl` (ignored by Git)
- Artifact manifests: `.sciflow/runtime/artifacts/manifest.jsonl` (ignored by Git)
- Curated evidence: `artifacts/evidence/p01_*_manifest.json`, `docs/TEST_MATRIX.md`

## Known limitations

- **Real LLM credentials are missing in the current environment**: real dynamic LLM runs are `BLOCKED`; tests use a clearly labeled deterministic mock provider and cannot prove real LLM behavior.
- **No verified isolated container runtime** (Docker/podman/bubblewrap absent; macOS `sandbox-exec` denied): arbitrary generated Python execution is fail-closed disabled (ADR-002). Analysis uses read-only SQL + generic graph specs; visualizations render in CSP-hardened sandboxed iframe with inline versioned D3.
- OpenAlex ECNU sample is stratified by year with `publication_date:desc` within each year (date-biased slice, not uniform random); concept hierarchy uses a documented deterministic primary-assignment rule.
