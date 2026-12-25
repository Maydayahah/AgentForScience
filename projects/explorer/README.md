# Project 1 — SciFlow Interactive Scientific Explorer

A runnable conversational visual-analytics workspace driven by a generalizable multi-agent LLM harness. A natural-language question is dynamically planned into a capability DAG and executed through bounded, versioned tools; every result is linked to real data, executed SQL/specs, structured events and SHA256 artifact manifests, and can be inspected, reopened from history, or followed up with lineage.

## Architecture

See `../../docs/design/project1_architecture.png` / `.pdf` / editable `.svg` (Design Test Option A). Standalone legend: `../../docs/design/FIGURE_LEGENDS.md` (Figure 1).

- `core/harness/` — typed state, dynamic LLM planner (`planner-v6`), distinct role adapters (Planner/Data/Analysis/Visualization/Evaluator/Reporter, `roles-v9`), topological scheduler, bounded revision, deterministic validators, evidence replay.
- `core/tools/` — versioned generic catalog: schema inspect, read-only validated SQL (`dataset.query_sql`), generic `graph.build` (exact source-graph reuse, truncation guard), `viz.publish` (HTML provenance checks, WebKit render check), artifact inspect, algorithm/library discovery, fail-closed untrusted code tool; inline versioned `d3@7.9.0`.
- `core/observability/` — append-only redacted JSONL event ledger + atomic SHA256 artifact store.
- `backend/app.py` — single FastAPI process serving the API, persisted sessions, visualization gallery, artifact viewer and static frontend. Key routes: `POST /sessions`, `GET /sessions`, `GET /sessions/{id}`, `POST /sessions/{id}/runs`, `GET /runs/{id}`, `GET /runs/{id}/events`, `GET /runs/{id}/artifacts`, `GET /artifacts/{id}?view=fit`, `GET /visualizations`, `GET /replay/{id}`, `GET /health`.
- `frontend/` — minimal HTML/JS/CSS (`index.html`, `app.js`, `style.css`): chat stream with live run progress, unified composer, session switcher, report, visualization stage, **Visualization history** gallery, explicit `Continue from this result` follow-up mode, and collapsible Evidence/Trace tabs (Events, Artifacts, Generated code, Report, Lineage). Visualizations render in a sandboxed iframe (`sandbox="allow-scripts"`, no `allow-same-origin`) with CSP header.

## Setup (clean checkout)

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Real public data (OpenAlex ECNU stratified subset, 960 works, 2015–2022 + complete annual totals)
.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120
.venv/bin/python datasets/scripts/fetch_openalex_annual_totals.py
.venv/bin/python datasets/scripts/build_graph_views.py

# Optional for Project 2 dataset
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576

# Configure real LLM credentials (required for actual LLM runs; never commit .env)
cp .env.example .env    # fill SCIFLOW_LLM_API_KEY (+ optional base URL/model)

.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
# open http://127.0.0.1:8765
```

If `SCIFLOW_LLM_API_KEY` is absent, the app honestly reports `BLOCKED_LLM_CREDENTIALS` and does not fabricate an LLM result.

## Demo questions (agents plan dynamically; no hardcoded chart flows)

1. `Show annual publication counts for East China Normal University from 2015 to 2022 and let me inspect the count for each year.`
2. `Show the co-authorship network for this dataset, arrange authors using a force-directed algorithm, encode research fields and let me click authors.`
3. `Reduce visual edge clutter by organizing the same collaboration relationships into a hierarchical edge-bundled view. Explain the hierarchy and compare with the ordinary graph.`
4. Follow-up: `Keep the same network, restrict it to the three most active research fields and highlight collaborations between different fields.`
5. Held-out: `Create a topic-by-year heatmap of the most active research fields.`
6. Project 2 dataset (`SciSciNet v1` scope in the dataset selector): `Use the shared SciFlow harness to reproduce the target Nature 2019 paper with the available SciSciNet data and report honestly.`

## Verified behavior (agent verification — human review pending)

| Capability | Real evidence |
|---|---|
| Three required chart classes: statistical bar/line chart, force-directed network, hierarchical edge bundling | `../../docs/REV003_THREE_VIZ.md`; runs `59f5200a…` (PASS, viz `1600dbe7…`), `e34daa9b…` (PASS, 150 nodes/449 edges, viz `0bb1d412…`), `3b669759…` (PASS, exact graph reuse 150/449 + 158 hierarchy links, viz `324a72da…`); real WebKit `interaction_pass=true` for all three |
| Held-out fourth question + follow-up | `../../docs/REV004_GENERALITY_FOLLOWUP.md`: heatmap run `8c4e853a…` PASS; follow-up `8119958e…` PASS with `parent_run_id` / prior artifact lineage |
| Conversational workspace, saved history, multi-turn, refresh recovery | `../../docs/UX_WORKSPACE_REFACTOR.md` §6 + `../../artifacts/evidence/ux/final/final_ui_verification_evidence.json` (real WebKit, final code): URL/refresh restore, saved-history artifact open with zero LLM calls, visualization follow-up `9b8b03f9…` PASS (new viz `ae20e1d7…`), refresh after multi-turn restores 3 runs |
| Project 2 reproduction in the same UI | session `rev005-6aa173b7`, run `7a184de3…` PASS, viz `c046cc25…` rendered + interactive |
| Security/code audit | `../../docs/REV006_CODE_SECURITY_AUDIT.md` (13/13 checks: no case-specific workflows, SQL guard + DuckDB lockdown, CSP/sandbox, fail-closed untrusted code) |
| Unit/integration tests | `.venv/bin/python -m pytest tests` → `34 passed` |

## Trace, replay and tests

```bash
.venv/bin/python -m pytest tests
.venv/bin/python scripts/replay_evidence.py <viz_artifact_id>
curl http://127.0.0.1:8765/health
curl http://127.0.0.1:8765/runs/<run_id>/events
curl http://127.0.0.1:8765/replay/<viz_artifact_id>
```

- Event ledger: `.sciflow/runtime/build-events.jsonl` (ignored by Git)
- Artifact store: `.sciflow/runtime/artifacts/<run_id>/` + manifests (ignored by Git)
- Curated evidence: `artifacts/evidence/` (runs, audits, WebKit screenshots/interaction JSONs) and `docs/TEST_MATRIX.md`

## Known limitations

- **Text-only follow-ups are PARTIAL:** visualization follow-ups PASS, but a text-only follow-up (`e81c7f66…`) is marked `PARTIAL` because the evaluator runs before the Reporter and plan `report` steps are skipped; the UI labels this honestly and preserves history.
- **No verified isolated container runtime** (Docker/podman/bubblewrap absent; macOS `sandbox-exec` denied): arbitrary generated Python execution is fail-closed disabled (`SANDBOX_UNAVAILABLE`, ADR-002). Analysis uses validated read-only SQL + generic graph/viz specs; visualizations render in a CSP-hardened sandboxed iframe with inline versioned D3. These are defense-in-depth, not a formal sandbox.
- **Local backend security:** loopback-only, no authentication/CSRF; artifact manifests are local SHA256 records, not signatures.
- **Data bias:** OpenAlex ECNU sample is stratified by year with `publication_date:desc` within each year (date-biased slice, not uniform random); concept hierarchy uses a documented deterministic primary-assignment rule. `publication_year_totals` provides complete annual counts for trend questions.
- **Delivery:** public GitHub repository <https://github.com/Maydayahah/AgentForScience> (branch `main`) contains this project under `projects/explorer/`; demo video committed at <https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project1_demo.mp4> (synthetic TTS narration + burned-in captions, 3:37.7); submission email drafted in `../../docs/SUBMISSION_EMAIL_DRAFT.md` but not sent (requires explicit authorization). See `../../docs/DELIVERY_CHECKLIST.md`.
