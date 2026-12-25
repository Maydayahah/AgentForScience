# SciFlow Progress Ledger

## Clock & Deadline (persisted at startup, never reset)

- **T0 (actual start):** `2026-12-23T10:14:30Z` (`2026-12-23T18:14:30+08:00`)
- **Absolute hard deadline:** `2026-12-24T16:14:30Z` (`2026-12-25T00:14:30+08:00`, T0 + 30h)
- **User fast-track targets:** ~3h Project 1 MVP, ~6h dual-project initial review candidate
- **Plan stage targets (relative to T0):** P00 H+0:15, P01 H+0:45, P02 H+2:00, P03 H+2:30, P04 H+3:15, P05 H+4:15, P06 H+4:45, P07 H+5:15, P08 H+6:45, P09 H+7:15, P10 H+8:00
- **Feature freeze:** H+24 (`2026-12-24T10:14:30Z`); **protected delivery buffer:** H+26–H+30
- Operating mode: Fast-track Development Mode, review-in-parallel (default). `HUMAN_REVIEW_PENDING` is set at every review gate; Agent self-tests are never human approval.

## Environment baseline (P00 audit, 2026-12-23T10:14:30Z → 10:20Z)

| Item | Actual state |
|---|---|
| OS | macOS 26.5.1 (arm64) |
| Git | 2.50.1; branch `feat/sciflow-harness`; local-only, no remote |
| Python | 3.13.12 (`.venv` with fastapi, uvicorn, httpx, pydantic, pytest, duckdb, pandas, numpy, scipy) |
| Node | v22.23.4, npm 10.9.9 |
| Original PDF | `/Users/zhongyibugu/Downloads/Coding_Design_Test_20261122.pdf` — read in full; matches plan |
| OpenAlex API | reachable (`200`, real works returned) |
| PyPI | reachable |
| GitHub API | `403` (unauthenticated rate limit / proxy) |
| Nature article | `303` redirect (reachable for methods lookup) |
| **Real LLM API** | **RESOLVED (P11)** — user supplied DeepSeek API key in gitignored `.env`; `deepseek-flash` verified live (`/models` 200, JSON mode 200, 13 real calls across 2 PASS runs) |
| **Container/OS sandbox** | **BLOCKED** — no docker/podman/bubblewrap/firejail; `sandbox-exec` fails with `Operation not permitted` |

### Immediate blockers & decisions

1. **BLOCKER-LLM — RESOLVED (P11, 2026-12-23T14:12Z):** user configured DeepSeek `deepseek-flash` via gitignored `.env`; real dynamic multi-agent runs and WebKit chart interaction evidence are recorded in `docs/REAL_LLM_EVIDENCE.md`. No credentials appear in logs, evidence files or Git.
2. **BLOCKER-SANDBOX:** per `AGENTS.md` §7, arbitrary generated Python is **fail-closed disabled** (default `SCIFLOW_SANDBOX_MODE=fail_closed`). A bounded declarative spec interpreter (no `eval`/`exec`) and sandboxed iframe renderer are used instead; this limitation is recorded in `docs/DECISIONS.md` (ADR-002) and `docs/TEST_MATRIX.md`.

## P00 — Repository, audit baseline and environment — PASS (with BLOCKED dependencies)

- Started (UTC): `2026-12-23T10:14:30Z`; Finished (UTC): `2026-12-23T10:22:00Z`
- Deadline / elapsed / remaining: `2026-12-24T16:14:30Z` / ~0.13h / ~29.87h
- Goal: environment audit, minimal skeleton, structured logging and SHA256 manifest, tests, baseline commit
- Checklist:
  - [x] Read AGENTS.md, SCIFLOW_DEVELOPMENT_PLAN.md, and original Coding_Design_Test PDF
  - [x] Persist T0, absolute deadline, stage cutoffs
  - [x] Initialize dedicated Git branch, preserve user files
  - [x] Implement EventLogger (UUID run/event ID, UTC, schema validation, append-only, redaction)
  - [x] Implement ArtifactStore (atomic write, SHA256, safe paths, manifest)
  - [x] Implement config loader with redacted summary
  - [x] Run unit tests (6 passed) + P00 smoke test (verified=true)
  - [x] Secret scan + git diff review + baseline commit
  - [x] Emit P00 milestone notification with verified commit hash
- Tests executed:
  - `.venv/bin/python -m pytest tests/unit` → exit 0, `6 passed in 0.10s` (T-P00-01..04, 06-negatives)
  - `.venv/bin/python scripts/p00_smoke.py` → exit 0, `{"verified": true, "artifact_id": "42d6f1ec-a002-4c7c-b94e-23e6f7ce5c29"}`
  - First pytest run had 1 failure (`llm_configured` false when only API key set); fixed by defaulting `SCIFLOW_LLM_BASE_URL` in ADR-001 config; retest PASS.
- Run / artifact / evidence paths: `.sciflow/runtime/build-events.jsonl`, `.sciflow/runtime/artifacts/p00/environment_summary.json`
- Known limitations: BLOCKER-LLM, BLOCKER-SANDBOX (see above)
- Next step: P01 real OpenAlex data acquisition and R0 review snapshot

## P01 — Genuine scientific data acquisition — PASS (R0 snapshot)

- Started (UTC): `2026-12-23T10:23:00Z`; Finished (UTC): `2026-12-23T10:26:23Z`
- Deadline / elapsed / remaining: `2026-12-24T16:14:30Z` / 0.20h / 29.80h
- Goal: verify real public data, build reproducible fetch/sample/validate scripts, graph views and P2 feasibility
- Actual changes:
  - `datasets/scripts/fetch_openalex_ecnu.py` — stratified 120 works/year × 8 years (2015–2022), ECNU ROR `02n96ep67`, 960 real works, 5,393 authorships, 4,360 authors, 15,081 concepts, 42,674 real references, 7,746 institution links; DuckDB normalized DB.
  - `datasets/scripts/build_graph_views.py` — 18,392 real coauthor edges + documented `author -> primary level-0 concept` hierarchy (18 fields); 0 orphan endpoints.
  - `datasets/scripts/fetch_sciscinet_subset.py` — deterministic 24 × 1 MiB HTTP byte-range sample of SciSciNet v1 `SciSciNet_Papers.tsv` (17.6 GB full file), 70,303 real papers with precomputed `Disruption`, `Team_Size`, `Citation_Count`, `Year`.
  - `docs/DATA_PROVENANCE.md`, `artifacts/evidence/p01_*_manifest.json`, `tests/integration/test_real_data.py`.
- Acceptance criteria: [x] real fetch executed, [x] rows>0 & IDs/edges verified, [x] rebuildable scripts, [x] hierarchy source documented, [x] P2 disruption data available, [x] manifests & hashes
- Tests executed:
  - `.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120` → exit 0, 960 works
  - `.venv/bin/python datasets/scripts/build_graph_views.py` → exit 0, 18,392 edges
  - `.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576` → exit 0, 70,303 rows
  - `.venv/bin/python -m pytest tests` → exit 0, `8 passed in 5.22s`
  - Failures fixed: OpenAlex `sort=id:asc` invalid (400) → removed; cursor paging requires API key (401) → page pagination stratified per year; missing `pyarrow` for parquet → added dependency and reinstalled.
- Run / artifact / evidence paths: `artifacts/evidence/p01_openalex_manifest.json`, `p01_graph_views.json`, `p01_sciscinet_manifest.json`; `.sciflow/runtime/build-events.jsonl`
- Known limitations: date-biased within-year slice (first 120 by publication date); SciSciNet byte-range sample is not a uniform random sample; disruption is precomputed, not recomputed; BLOCKER-LLM and BLOCKER-SANDBOX unchanged.
- Next step: P02 generic multi-agent harness and tool runner

## P02 — Generalizable multi-agent harness — PASS (real LLM calls BLOCKED)

- Started (UTC): `2026-12-23T10:27:00Z`; Finished (UTC): `2026-12-23T10:28:36Z`
- Deadline / elapsed / remaining: `2026-12-24T16:14:30Z` / 0.24h / 29.76h
- Goal: real LLM provider abstraction, role agents, dynamic DAG planner, generic tool catalog, artifacts/trace, revision loop
- Actual changes:
  - `core/agent/provider.py` — OpenAI-compatible provider, `CredentialBlockedProvider` (fail-closed), `MockProvider` (unit tests only), JSON parsing.
  - `core/harness/state.py` — typed `TaskRequest`, `Plan`, `PlanStep`, `RunState`, `ToolResult`, `EvaluationResult`, `VisualizationArtifact`, `validate_plan` (unknown deps, cycles, duplicate IDs).
  - `core/harness/planner.py` — dynamic LLM planner with generic capability vocabulary and one validation retry.
  - `core/harness/roles.py` — distinct generic role prompts for Data, Analysis, Visualization, Evaluation, Reporter.
  - `core/harness/engine.py` — topological scheduler, bounded revision (max 2 by default), deterministic validators, evaluator and reporter roles, full event trace.
  - `core/tools/catalog.py` — 7 generic tools (schema inspect, read-only SQL, graph.build, viz.publish, artifact.inspect, catalog.capabilities, fail-closed code.execute_untrusted), versioned local `d3@7.9.0` catalog.
  - `tests/unit/test_harness.py` (5 tests).
- Acceptance criteria: [x] typed state & DAG validation, [x] tool safety/timeout/budget guards, [x] manifest/redaction, [x] failure→revision evidence, [x] different tasks yield different plans (unit-verified with mock provider), [ ] real LLM smoke run (BLOCKED_LLM_CREDENTIALS)
- Tests executed: `.venv/bin/python -m pytest tests` → exit 0, `13 passed in 1.30s`
- Run / artifact / evidence paths: `.sciflow/runtime/build-events.jsonl`, `.sciflow/runtime/artifacts/`
- Known limitations: real LLM calls BLOCKED until credentials provided; arbitrary Python code execution BLOCKED by ADR-002; grep audit of `core/` confirms no query-to-chart or case-specific branches.
- Next step: P03 FastAPI backend and persisted sessions (R1 snapshot)

## P03 — Minimal API and persisted sessions — PASS (R1 snapshot, real LLM BLOCKED)

- Started (UTC): `2026-12-23T10:28:36Z`; Finished (UTC): `2026-12-23T10:31:00Z`
- Deadline / elapsed / remaining: `2026-12-24T16:14:30Z` / 0.28h / 29.72h
- Goal: expose harness via API with sessions, run state, event trace, controlled artifact serving
- Actual changes: `projects/explorer/backend/app.py` (health, catalog, sessions, runs, events, artifacts, cancel, static), `tests/integration/test_api.py`.
- Bug fix: API `run_id` and harness internal `run_id` initially diverged, so `/runs/{id}/events` returned only 1 event; `Harness.run(..., run_id=)` added and API passes its ID; retest PASS.
- Tests executed:
  - `.venv/bin/python -m pytest tests` → exit 0, `14 passed in 1.30s`
  - live process `.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765` → `/health` 200, `/catalog` 200, datasets `ecnu:true, sciscinet:true`
- Run / artifact / evidence paths: `.sciflow/runtime/build-events.jsonl`, `.sciflow/runtime/artifacts/`
- Known limitations: real LLM runs BLOCKED; frontend not yet installed (GET `/` returns 404 until P04); arbitrary code execution fail-closed.
- Next step: P04 minimal Web UI and interactive statistical visualization

## P04–P07 — Web UI, generic visualizations, follow-up & reliability — PARTIAL (R2 snapshot; real LLM/browser items BLOCKED)

- Started (UTC): `2026-12-23T10:31:30Z`; Finished (UTC): `2026-12-23T13:21:00Z`
- Deadline / elapsed / remaining: `2026-12-24T16:14:30Z` / 3.11h / 26.89h
- Goal: minimal Web UI, generic interactive visualization rendering, follow-up lineage, failure revision and evidence replay
- Actual changes:
  - `projects/explorer/frontend/{index.html,style.css,app.js}` — query UI, dataset selector, real event trace, artifact manifest, report, sandboxed iframe renderer (`sandbox="allow-scripts"`, no `allow-same-origin`), follow-up with `parent_run_id`/`prior_artifact_ids`, explicit `BLOCKED_LLM_CREDENTIALS` state.
  - `core/tools/algorithms.py` — versioned generic algorithm/library discovery catalog (SQL aggregates, force layout, HEB, radial/matrix, mark-based charts; `d3@7.9.0` inline).
  - `core/harness/replay.py`, `scripts/replay_evidence.py`, `GET /replay/{artifact_id}` — provenance chain from displayed figure through parents, plan, run state and events, with SHA256 verification and `llm_rerun: false`.
  - `tests/integration/test_ui_and_replay.py` — UI asset checks, JS syntax, follow-up lineage, distinct dynamic plans, hash-chain tamper detection.
- Acceptance criteria: [x] UI served and JS valid, [x] generic sandboxed renderer, [x] algorithm catalog, [x] session lineage + parent/artifact refs, [x] failure→revision→exhaustion events, [x] replay & tamper detection, [ ] real LLM browser chart/interaction evidence (BLOCKED), [ ] real force/HEB browser evidence (BLOCKED)
- Tests executed:
  - `.venv/bin/python -m pytest tests` → exit 0, `16 passed in 1.25s`
  - real uvicorn process on `127.0.0.1:8765`: `/health`, `/catalog`, `/`, `/static/app.js`, `/static/style.css` all 200
  - Failure evidence during test development: invalid SQL (`publication_year` not in `work_concepts`) → harness emitted `tool.execution_finished FAIL (BinderException)` → `step.revise` → `tool.rejected TOOL_NOT_ALLOWED` → `step.exhausted`; fixed test SQL, not harness logic.
- Run / artifact / evidence paths: `.sciflow/runtime/build-events.jsonl`, `.sciflow/runtime/artifacts/`, `projects/explorer/frontend/`
- Known limitations: no real LLM credentials → no genuine browser chart/interaction screenshots; mock-provider runs are clearly unit/integration tests, not real AI runs. Arbitrary Python code execution fail-closed (ADR-002). No case-specific chart branches in `core/`.
- Next step: P08 Project 2 reproduction pipeline with shared harness + P09 design figures and docs

## P08–P10 — Dual-project candidate, design figures, docs — PARTIAL (R3 snapshot; real LLM/video/remote BLOCKED/NOT_RUN)

- Started (UTC): `2026-12-23T13:22:00Z`; Finished (UTC): `2026-12-23T13:28:00Z`
- Deadline / elapsed / remaining: `2026-12-24T16:14:30Z` / 3.23h / 26.77h
- Goal: Project 2 real-data reproduction report, Option A design figures, clean-start verification and delivery checklist
- Actual changes:
  - `projects/reproduction/prompts/research_question.md`, `cli/reproduce.py`, `output/report.docx`, `output/figures/fig1_*.png`, `fig2_*.png`, `README.md`.
  - Real results on 70,303 SciSciNet v1 rows: median D 0 → -0.00114, median citations 7 → 32; Spearman(log2 m, D) = -0.1296 (p≈1.02e-38), Spearman(log2 m, cit.) = +0.2183 (p≈3.29e-108), Welch small vs large t=2.740 p=0.00615, Kruskal–Wallis H=184.85 p=4.92e-38. All via shared read-only SQL ToolRunner with logged artifacts.
  - `docs/design/project{1,2}_*.{svg,png,pdf}` — Option A paper-style figures with editable SVG source, visually inspected.
  - `docs/PAPER_REPRODUCTION.md`, `docs/DEMO.md`, `docs/DELIVERY_CHECKLIST.md`, `projects/explorer/README.md`, root `README.md`.
- Acceptance criteria: [x] P2 real data + report + figures, [x] shared core used, [x] Option A figures per project, [x] README/install commands, [ ] clean-checkout smoke test (pending below), [ ] real LLM dynamic runs (BLOCKED), [ ] demo videos (NOT_RUN), [ ] remote repos/submission (NOT authorized)
- Acceptance criteria: [x] P2 real data + report + figures, [x] shared core used, [x] Option A figures per project, [x] README/install commands, [x] clean-checkout smoke test, [ ] real LLM dynamic runs (BLOCKED), [ ] demo videos (NOT_RUN), [ ] remote repos/submission (NOT authorized)
- Tests executed:
  - `.venv/bin/python projects/reproduction/cli/reproduce.py` → exit 0, DOCX + 2 PNGs + manifest
  - `.venv/bin/python scripts/make_design_figures.py` → 6 files, visually inspected
  - `.venv/bin/python -m pytest tests` → `16 passed`
  - Clean checkout (`git archive HEAD` → fresh venv → `pip install -e ".[dev]"` → documented fetch scripts → `pytest tests`) → `16 passed`, identical SciSciNet raw SHA256 `e905bdee09b28c5c1d2e95f1c5e8301bc2fe2ec23920ed8e52b3385c8f464f48`. First clean-start attempt exposed setuptools flat-layout discovery failure, fixed in `8f093ab` and retested PASS.
- Known limitations: real LLM credentials missing (BLOCKED); isolated container runtime missing (fail-closed); demo videos not recorded; no remote repos or email sent pending user final review and authorization.
- Next step: final R3 commit, tag and notification; await user review/decisions

## P11 — Real DeepSeek credentials, end-to-end runs & WebKit chart evidence — PASS (R4 snapshot)

- Started (UTC): `2026-12-23T14:06:26Z`; Finished (UTC): `2026-12-23T14:18:00Z`
- Deadline / elapsed / remaining: `2026-12-24T16:14:30Z` / 4.06h / 25.94h
- Goal: resolve BLOCKER-LLM with user-supplied DeepSeek key (simplest model), run genuine end-to-end multi-agent pipeline, capture real browser chart interaction evidence, keep secret hygiene and human review gates intact
- Actual changes:
  - `.env` (gitignored, never committed): `SCIFLOW_LLM_BASE_URL=https://api.deepseek.com/v1`, `SCIFLOW_LLM_MODEL=deepseek-flash`, `SCIFLOW_LLM_REASONING_EFFORT=none`, `SCIFLOW_MAX_RETRIES=3`.
  - `core/config.py`, `core/agent/provider.py`, `core/harness/engine.py`, `.env.example`: optional `reasoning_effort` and `SCIFLOW_MAX_RETRIES`, balanced-brace `parse_json_object`, 16k viz token budget — all generic, no case-specific branches.
  - `scripts/real_llm_e2e.py`, `scripts/verify_visual_interaction.swift` (real macOS WebKit/WKWebView DOM + snapshot verifier), `scripts/make_real_llm_evidence_doc.py`, `docs/REAL_LLM_EVIDENCE.md`; updated `README.md`, `TEST_MATRIX.md`, `PAPER_REPRODUCTION.md`, `projects/reproduction/README.md`.
- Real runs:
  - Project 1 Run 1 `0acad5af-6954-4f15-aaad-4fe81e1caa11` `PASS` (6 real LLM calls, viz `3c11cbc1-4759-4377-b1a2-68ac00a9c855`); Run 2 `82102c89-46b5-4b88-a8ee-b29707095c06` `PASS` (7 real LLM calls, parent lineage, viz `961dd2d0-3202-44c9-89ec-4b91be0fb38a`).
  - WebKit `interaction_pass=true` for both charts: real tooltip text (`2015 Publications: 120`; `2015 Avg citations: 46.28 Median: 20.0 Total citations: 5,554 Works: 120`), click-filter state diff, 0 external URLs, PNG snapshots visually inspected.
  - Project 2 shared Harness `ed3f6cc3-765e-46d0-a657-8bb7a2e203b5` `PARTIAL` (4/4 steps, no unrecovered error, evaluator `revise`); deterministic 70,303-row report remains authoritative.
- Verification: `.venv/bin/python -m pytest tests` → `17 passed` (fresh basetemp); `.venv/bin/python scripts/real_llm_e2e.py` → 2/2 PASS; `swift scripts/verify_visual_interaction.swift` → 2/2 PASS; secret scan of staged files + evidence JSON → no `sk-` secrets.
- Known limitations: BLOCKER-SANDBOX unchanged (fail-closed); real force-directed/HEB chart not generated in these two runs (NOT_RUN); demo videos NOT_RUN; remote repos/submission NOT authorized; R0–R4 HUMAN_REVIEW_PENDING.
- Next step: commit R4 snapshot, emit event, notify user for parallel human review.

## P12 — UI persisted-run history & "no data" diagnosis — PASS

- Started (UTC): `2026-12-23T14:42:00Z`
- User report: UI/chart showed "no data".
- Root cause (two distinct layers, no data loss):
  1. `projects/explorer/frontend/app.js` `init()` unconditionally called `newSession()` on every page load, so persisted real runs in `/sessions` (`_load_persisted_runs()`) were never displayed until a new question was submitted.
  2. One existing real LLM run `984c0604-cbab-4bf1-bf43-1a3b0987066e` (question: "annual publications of Department of Software Engineering at ECNU in 2026") legitimately produced an all-zero chart: the ECNU real subset covers only `2015–2022` (so 2026 is absent → "2026: no data"), and `author_primary_field` has no `Software*` field (only 4 `work_concepts` rows for "Software engineering" in 2019/2022), so the LLM's department-filter SQL matched 0 works → "No data / zero" legend. The harness evaluator honestly marked it `PARTIAL / revise` with that uncertainty; no fabricated data.
- Fix (generic, no case-specific logic): added a saved-run history selector in `index.html`; `app.js` now loads `/sessions` + `/runs/{id}` on init, defaults to the most recent `PASS` run with a visualization artifact (showing status + evaluator decision in `viz-meta`), and `New session` still creates a blank view. Any persisted run can be inspected from the dropdown.
- Verification: `node --check projects/explorer/frontend/app.js` OK; `.venv/bin/python -m pytest tests` → `17 passed`; real WebKit `WKWebView` render of `http://127.0.0.1:8765/` confirmed 8 history options, auto-selected `0acad5af…` (`PASS · evaluator: pass`, artifact `3c11cbc1`, iframe rendered, no empty state).

## P13 — Visualization panel resilience & direct artifact access — PASS

- Started (UTC): `2026-12-23T16:58:00Z`
- User report: `Interactive visualization` panel showed no content despite backend healthy (`/health` ok, artifact `/artifacts/3c11cbc1…` 200 / 302,045 B, real WebKit render showed chart).
- Diagnosis: persisted-run auto-load works in an independent WebKit engine; the WorkBuddy preview panel likely retained a stale pre-P12 DOM / sandboxed nested iframe view. No backend or data fault.
- Fix (generic UI resilience): added `Reload` button (`viz-reload`, re-runs `loadHistory`), `Open artifact ↗` direct link (`viz-open`, bypasses nested iframe restrictions), and `visibilitychange` recovery that reloads saved runs when the panel regains focus without an iframe.
- Verification: `node --check` OK; `.venv/bin/python -m pytest tests` → `17 passed`; WebKit live check → `iframe=true`, `vizMeta=artifact 3c11cbc1 · PASS · evaluator: pass`, 9 history options.

## P14 — Failure-aware revision, dependency blocking & viz data integrity — PASS (rerun #2), historical FAIL retained

- Started (UTC): `2026-12-24T08:30:00Z`
- User instruction: diagnose `s2_crossfield_query` four consecutive BinderExceptions; audit whether `graph.build` / `viz.publish` should run after prerequisite failure; add generic (non-hardcoded) error feedback, duplicate-failure detection, schema-based revision, dependency-aware execution; rerun the same request and report real PASS/PARTIAL/FAIL.
- Evidence & findings: `docs/REV_S2_CROSSFIELD_AUDIT.md`.
  - Old run `94d89f4c…`: first error attempt 1 `08:49:11.525Z`, `SUM(weight)` in `summary` CTE (derived-table scope; `coauthor_edges.weight` exists). Old harness passed only `last_error` (400-char truncated), no prior SQL, no schema hint, no must-change directive, no duplicate detection. s3/s4 still executed after s2 exhausted; old graph 300 nodes/156 edges were valid cross-field but from independent `graph.build` SQL; old viz embedded 30/30 edges vs 156 in graph (126 lost). `inspect_schema` overwrote `schema_ecnu.json` (artifact hash mismatch).
- Generic fixes (`4a4fa1d`): non-overwriting `ArtifactStore.put`, unique schema artifact names, full SQL/LLM-response audit trail (`args_preview`, `llm_response` artifacts, 4,000-char errors), `retry_feedback` + `build_schema_hint` + duplicate-SQL skip (`DUPLICATE_FAILED_QUERY`), `failed_steps`/`blocked_steps` with `step.blocked_by_dependency` and explicit partial report, `__SCIFLOW_DATA__` injection + `validate_html_against_graph` (`VIZ_DATA_MISMATCH`).
- Real reruns of the identical request (`scripts/rev_s2_rerun.py`):
  - Rerun #1 `af72d0f3-79a9-48c4-80f6-f606e1a99c46`: harness PASS; independent audit FAIL (viz embedded 51 nodes/38 edges, 5 altered labels/groups, 1 same-field edge `A5042057503`–`A5070178395`). Retained as historical failure.
  - Rerun #2 `b94c97fe-5a8d-4798-9ea9-df31d019d49b`: **PASS**. s2 SQL returned 1,532 rows (1,492 cross-field edges + 40 field pairs); graph `0661b50b…` 58 nodes/52 edges, 0 same-field violations; viz `bbfe0007…` exact 58/52 via injection, 0 violations; 7/7 artifacts hash-verify; evaluator `pass`.
- Verification: `.venv/bin/python -m pytest tests` → `21 passed`; `scripts/audit_run_integrity.py` independent DB/HTML verification.
- Known limitations: `graph.build` still runs its own SQL (no input-artifact lineage from s2 `query_result`); subgraph is weight-filtered (52/1,492 edges); old run SQL texts unrecoverable (hashes only); `BLOCKER-SANDBOX` unchanged; R0–R4 `HUMAN_REVIEW_PENDING`.

## P15 — Conversational Visual Analytics Workspace (frontend UX refactor) — PASS

- Started (UTC): `2026-12-24T09:20:00Z`
- User instruction: rebuild the test panel into a conversational visual analytics workspace — two-column layout, unified composer, visualization history with persisted index, click-to-restore saved artifacts without LLM calls, explicit `Continue from this result`, collapsible Evidence/Trace per Run ID, real-browser acceptance A–F, no hardcoded three-case workflow.
- Code + evidence commit: `b3ea50611a13c59e119ba2a1019f3cd4c08050c7`.
- Changes: persisted session index (`runtime/sessions/*.json`) + `GET /sessions/{id}` timeline + `GET /visualizations` gallery; follow-up `request`/`plan` artifacts now record `prior_artifact_ids` as parents; `GET /artifacts/{id}?view=fit` viewer-only fit shim (artifact bytes/hashes untouched); `CAPABILITY_TOOL_MISMATCH` validation; frontend rewritten (`index.html`, `style.css`, `app.js`); generic viewport-filling layout rules added to `visualization_agent`.
- Real-browser acceptance (WKWebView + DeepSeek `deepseek-flash` + real ECNU subset), session `b8a302ca-9485-4b60-a67e-1b018573cf66`:
  - A: 3 consecutive visualizations in one chat — bar chart `219aa288` → `f6dcde8d` (PARTIAL/revise, valid chart), force network `2c372e07` → `a960fecf` (PASS, 300 nodes/327 edges), HEB `a028d720` → `abe10d59` (PASS); each opened from its chat card.
  - B: history click → iframe `f6dcde8d?view=fit`; `llm.call_started` 134→134, `run.submitted` 18→18.
  - C: refresh and backend restart restore runs, chat, gallery, selected artifact, hashes verified.
  - D: explicit `Continue from this result` (run `2c372e07`/artifact `a960fecf`) → follow-up `4ade0008` PASS; `parent_run_id=2c372e07…`, `prior_artifact_ids=[a960fecf…]`, `request`/`plan` parents include `a960fecf…`, replay chain `0fdd9d8a → 83c39aa1` hash ok.
  - E: strict funding request `e7adda3e` PARTIAL, no visualization (`s3` failed, `s4_publish_chart` blocked); 19 saved visualizations retained, header/stage report failure, `Continue`/`Open artifact` hidden.
  - F: bar/force/HEB `interaction_pass=true` in WebKit; 1440/1280/960 widths no horizontal overflow; `.venv/bin/python -m pytest tests -q` → **25 passed**.
- Evidence: `docs/UX_WORKSPACE_REFACTOR.md`, `artifacts/evidence/ux/` (25 files: screenshots, interaction JSONs, `acceptance_evidence.json`).
- Notes/limits: run 1 PARTIAL is evaluator `revise` (uncertainty, artifact not fully inspected), run 5 produced an honest proxy chart (PASS), run 6 is the real failure and still records legacy `MISSING_ROWS` (new `CAPABILITY_TOOL_MISMATCH` added after it); fit shim scales very tall charts small; follow-up visualization declares prior graph as data parent while values come from current-run query (`805e696c`); `BLOCKER-SANDBOX` unchanged; all human gates `HUMAN_REVIEW_PENDING`.

## P16 — R3 Review Correction (REV-001..REV-006) — IN PROGRESS

- REV-002 (data semantics) — PASS: `publication_year_totals` complete OpenAlex yearly totals added beside the 120/year sample; tracked dataset notes (`datasets/metadata/`) forwarded to planner/roles/evaluator so sample counts are never reported as population totals. Code commit `21196ac30d8fe45adf87c5ba01cf4aadc89694fd`; doc `docs/REV002_DATA_SEMANTICS.md`; tests 26 passed.
- REV-001 (real LLM verification) — PASS: fresh live `deepseek-flash` run `rev001-29b11fdb…` with independent planner/data/visualization/evaluator/reporter calls (6 calls, 5 roles), dynamic plan, real SQL + viz tools, 6 hash-verified artifacts, evaluator `pass`, zero secret leaks; planner now also persists its redacted response artifact. Code commit `1497efcac08eb2a6a7fc5b94f6c2f6813f11bf50`; doc `docs/REV001_REAL_LLM_VERIFICATION.md`; tests 26 passed.
- REV-003 (three real Web-UI visualizations) — Q1 PASS, Q2 PASS, Q3 PARTIAL: real WKWebView session `7dd707a1…`; Q1 `59f5200a…` PASS plots complete `publication_year_totals` (2,536→5,423; articles 2,046→4,218), Q2 `e34daa9b…` PASS builds 150-node/449-edge force network with exact validated injection; Q3 attempt 1 `0b0de67a…` genuinely failed (300 nodes / only 3 edges after arbitrary `max_nodes` truncation, PARTIAL kept) → added generic `GRAPH_TRUNCATION_DROPPED_EDGES` guard + unit test (27 passed) → Q3 rerun `97a28127…` HEB artifact valid (150 nodes/230 edges/150 hierarchy links, interaction_pass=true, hierarchy root→field→author explained) but run PARTIAL due to conservative evaluator `revise`. Code commit `efb7962f6e1a80f47b74c9d6e73356ca5720a5ee`; docs `docs/REV003_THREE_VIZ.md`.

- REV-004 (generality + multi-turn) — PASS: frozen at `8bdeb13`; new heatmap question run `8c4e853a…` PASS (120-row field×year query, viz `4d5464f4…`, tooltip captured); explicit follow-up from that result run `8119958e…` PASS (`parent_run_id=8c4e853a…`, prior artifact `4d5464f4…` on request/plan, `used_prior_artifacts=true`, new query 80 rows top-8 fields, new viz `c0eea4cf…` replacing the old one — real modification). Code commit `af160baaf25ca73cce5d2d80e769183095b88d13`; docs `docs/REV004_GENERALITY_FOLLOWUP.md`.
- REV-005 (Project 2 Agent-driven reproduction) — initial PARTIAL (`d1b3a5cd…`, non-rendering viz, evaluator revise) → **Final Delivery PASS (agent verification)**: generic fixes (`preview_complete` full small tables, `VIZ_DATA_UNVERIFIED` provenance guard for inline arrays/nested data objects, `roles-v9` standard average-rank Spearman + no fabricated/derived literals, `planner-v6` no code-dependent analysis steps, in-loop `BAD_ROLE_OUTPUT` revision). Final real-LLM run `7a184de3-2126-4995-965d-b978c7f94790` PASS / evaluator pass: 6-step plan, 9 LLM calls, 3 query artifacts, viz `c046cc25…` (300,429 B); report & query & independent pandas/scipy recomputation agree (n=70,303, small/large 39,317/30,986, mean disruption 0.00407/−0.00075, citations 26.51/30.73, obs percentile 0.521/0.469 & 0.450/0.518, standard Spearman −0.120/+0.144); viz provenance 104/104 numbers; WebKit `interaction_pass=true`; `rev005_report_query_consistency.json` overall_pass=true. Retained rejected history: run2/3 revise, run4 Binder FAIL, run5 Pearson mislabel, run6 fabricated R3/R4 arrays, run7 nested DATA derived literals + min-rank Spearman, b1647f95 truncated non-JSON abort. Independent audit unchanged (70,303 rows, 1876–2022, 49,303 in 1954–2014; 4 duplicate DOI rows 5× `10.3324/%X`; precomputed Disruption; audit Spearman ρ_D=−0.1299 / ρ_cit=+0.2058 on 1954–2014 subset). Fixes + evidence committed in `dfe29d2`; doc updated `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`.
- REV-006 (code review & security boundaries) — PASS (agent audit, 13/13 checks; committed `2bd00d1`): audit script `scripts/rev006_code_security_audit.py` + evidence `artifacts/evidence/rev006_code_security_audit.json` + doc `docs/REV006_CODE_SECURITY_AUDIT.md`. Verified: 0 `eval/exec/subprocess/pickle` in agent runtime; 0 request-dependent case branches; 11 keyword hits all generic; analytical SQL/HTML generated by role LLM (`llm_response` artifacts; 8 real runs → 7 distinct plans, 11 distinct SQL, 8 distinct viz hashes); mock probe 5 independent role calls with fresh message lists. Found and fixed a real SQL guard bypass (`read_csv_auto('/etc/passwd')` returned 141 rows; `glob`/`duckdb_settings` passed regex) via extended blocklist + `FROM/JOIN '` rejection + DuckDB `enable_external_access=false` + `lock_configuration=true` + sciscinet parquet materialized before lock; new unit test; 28 passed. HTML guard/CSP/sandboxed iframe/fit-shim/path confinement verified; `code.execute_untrusted` still BLOCKED `SANDBOX_UNAVAILABLE` (`container_verified` refuses without runner). Residual: `BLOCKER-SANDBOX` open, local backend no auth/CSRF.

- Final Delivery item 4 (Web UI verification: chat workspace, saved history artifacts, multi-turn, refresh recovery) — **PASS with one documented limitation** (agent verification, human state unchanged): backend restarted on 127.0.0.1:8765 with final code (`dfe29d2`); real WKWebView sessions on `rev005-6aa173b7` (base `7a184de3…` / `c046cc25…`) verified A chat/URL restore, B gallery artifact open cross-session and back with zero LLM/run/tool deltas (ledger 302/30/238 unchanged), C refresh restore + stage reload, D1 text-only follow-up `e81c7f66…` PARTIAL/revise (parent `7a184de3…`, prior `c046cc25…`; harness skips plan `report` steps and evaluates before reporter → known limitation), D2 viz follow-up `9b8b03f9…` PASS/evaluator pass (plan dataset_query→viz_publish, 5 LLM/3 tools, new viz `ae20e1d7…` 287,711 B hash verified, iframe 874×500), D3 refresh after multi-turn restores 3 runs/messages/lineage/latest viz. Evidence `artifacts/evidence/ux/final/final_ui_verification_evidence.json` + 6 screenshots + 5 scenario/result pairs; doc `docs/UX_WORKSPACE_REFACTOR.md` §6; test matrix `T-FINAL-UI-01..06`. Ledger delta +9 LLM / +2 runs / +5 tools came only from the two explicit follow-ups. `BLOCKER-SANDBOX` unchanged; local backend unauthenticated loopback.

- Final Delivery item 6 (project READMEs, design figures, reproduction reports, run instructions, demo video scripts) — **PASS (docs only; demo videos NOT_RUN)**: design figures refreshed for the verified final state (`scripts/make_design_figures.py` + editable SVG; `matplotlib`/`python-docx` declared in `pyproject.toml`; tests 34 passed). Rewrote root `README.md`, `projects/explorer/README.md`, `projects/reproduction/README.md`, `datasets/README.md`, `docs/PAPER_REPRODUCTION.md`, `docs/REAL_LLM_EVIDENCE.md`, `docs/DEMO.md` and `docs/DELIVERY_CHECKLIST.md`; updated `docs/FINAL_DELIVERY_CHECK.md` with the report-format gap: final Agent-driven Project 2 report is Markdown + JSON, while `projects/reproduction/output/report.docx` remains the separately labeled deterministic baseline. No videos recorded/uploaded, no remote repositories/push/email; R0–R4 and REV-* remain `HUMAN_REVIEW_PENDING`.

## Final Delivery — demo videos recorded locally (2026-12-25) — RECORDED_LOCAL

- User instruction: "根据 demo.md, 直接录制对应的视频 demo". Earlier `NOT_RUN` statements about demo videos are superseded by this entry (historical stage records above are left as written).
- Method: OS screen capture (`screencapture`) was unavailable in this environment, so a local Swift pipeline was written: `scripts/record_demo.swift` opens each page shown in `docs/DEMO.md` in a real `WKWebView` inside a real `NSWindow` (live local backend `http://127.0.0.1:8765` for UI/chart scenes, local HTML summary slides for the talk scenes), snapshots at 10 fps, composites a caption band (eyebrow, elapsed clock, burned-in caption), encodes H.264 with `AVAssetWriter`, and muxes macOS TTS narration (`say -v Samantha -r 176`, per-scene AIFF) placed at the actual scene start. `scripts/build_demo_videos.py` orchestrates slides, TTS, storyboard JSON, recording, and merges per-scene timeline into `docs/demo/recording_manifest.json`.
- Outputs (written to `docs/demo/`; the `.mp4` files are local and gitignored by repo policy `*.mp4`, while the recorder scripts, manifest and stills are committed):
  - `docs/demo/project1_demo.mp4` — 217.68 s (3:37.7), 20,679,821 B, sha256 `588a0b1766dd94c0…`, 1280×720 @ 10 fps, H.264 + AAC mono 22.05 kHz, 8 scenes (intro, workspace with cross-session history + Artifacts evidence panel, Q1 bar chart with hover tooltip + legend toggle, Q2 force network with selection/search/reset, Q3 hierarchical edge bundling, held-out heatmap, multi-turn + refresh recovery with Lineage hash chain, security/limits).
  - `docs/demo/project2_demo.mp4` — 180.40 s (3:00.4), 18,255,728 B, sha256 `3aa1def108b2bc8e…`, same spec, 6 scenes (intro, Agent run UI with expanded report + Artifacts/events tabs, 4-panel chart interaction, independent verification numbers, deterministic baseline `report.docx` + figures, limitations + honest verdict).
  - `docs/demo/frames/*.png` — 14 stills extracted from the final MP4s with `AVAssetImageGenerator` (8 + 6), visually inspected; `docs/demo/recording_manifest.json` — per-scene start/end, planned vs actual duration, narration text, dispatched actions, source URL/HTML, bytes + sha256.
- Interactions are real events dispatched into the live page (`mouseover/mouseenter/mousemove`, `click`, `input`, Evidence/Lineage tab buttons, `location.reload()`), not mocked screenshots. A WKWebView CSS-transition quirk (tooltip `opacity` not advancing in snapshots) was fixed by forcing the tooltip's transition off after hover so the real tooltip text is captured.
- Verification: both MP4s parsed by `afinfo`/AVFoundation (AAC track present); audio decoded with `afconvert` and per-scene RMS checked non-silent; key frames viewed (Q1 tooltip text, workspace cross-session switch and Artifacts panel, Lineage hash-chain panel after reload, 4-panel chart, evidence slides). `.venv/bin/python -m pytest tests -q` → 34 passed (recorder is not on the runtime path).
- Honest limitations: narration is synthetic macOS TTS, not a human voice; 10 fps snapshot pipeline, not OS screen capture; videos are local files only — no upload, no hosted link, no email; `BLOCKER-SANDBOX`, local unauthenticated backend and `HUMAN_REVIEW_PENDING` gates are unchanged. No case-specific workflow was added for the demo; scene pages are the existing saved runs/artifacts.
- Docs updated to match: `docs/DEMO.md`, `README.md`, `projects/explorer/README.md`, `docs/DELIVERY_CHECKLIST.md`, `docs/FINAL_DELIVERY_CHECK.md`, `docs/REAL_LLM_EVIDENCE.md`, `docs/TEST_MATRIX.md` (`T-P10-02`).

## Final Delivery — public GitHub push (2026-12-25) — PUSHED (public)

- User supplied the repository URL <https://github.com/Maydayahah/AgentForScience>; it was verified via GitHub API as **public**, empty (size 0), `default_branch: main`. Because the repo is public and AGENTS.md forbids unapproved public publishing, the user was asked and explicitly confirmed: push to the public repo, local `feat/sciflow-harness` → `main`.
- Actions: `git remote add origin https://github.com/Maydayahah/AgentForScience.git`; `git push -u origin feat/sciflow-harness:main` (exit 0, `[new branch] feat/sciflow-harness -> main`, tracking `origin/main`). First pushed commit `23bfc9000e419065a1cc5061dc68d74182fb832d`.
- Verification: `git ls-remote origin` → `refs/heads/main` equals local HEAD; GitHub API `visibility: public`, `default_branch: main`; raw `README.md` HTTP 200 and repo page HTTP 200. History scan: `.env`/key files never committed (only `.env.example`); `sk-` scan hits only the dummy literal `sk-ABCDEFGHIJKLMNOP1234567890` in `tests/unit/test_observability.py`; `*.mp4` stays gitignored (videos not uploaded; manifest/stills/scripts tracked). Six tracked evidence/doc files contain local absolute paths `/Users/zhongyibugu/...` and are now public — recorded as a limitation, history not rewritten.
- Docs updated to reflect pushed state: `README.md` (repo link, status row, limitation), `projects/explorer/README.md`, `projects/reproduction/README.md`, `docs/DELIVERY_CHECKLIST.md`, `docs/FINAL_DELIVERY_CHECK.md` (repository + shared-link rows now PASS; limitation 1 updated), `docs/REAL_LLM_EVIDENCE.md`, `docs/DEMO.md`, `docs/TEST_MATRIX.md` (`T-FINAL-REPO-01`). No submission email sent, no hosted demo-video upload, no separate Project 2 repo, no force push/history rewrite. Human gates remain `HUMAN_REVIEW_PENDING`.

## Project 2 standalone repository split (2026-12-25) — PUSHED (public)

- User instruction: "Project 2 拆分为独立仓库，地址为 https://github.com/Maydayahah/AgentForReproduction.git". Per AGENTS.md ("For Project 2 external submission, prepare an independent runnable repo with shared core pinned/vendored and verify its own setup; no destructive history operations").
- Target repo checked: public, empty, default branch `main` (`git ls-remote` exit 0 with no refs; GitHub page HTTP 200, accessible anonymously). Built a new standalone repository at `/tmp/agentforreproduction` (new initial commit, no history rewrite of the monorepo):
  - Vendored shared `core/` from AgentForScience commit `05eea800b2a9dca92bb7e05a0790c6c558eb13a7` (pinned in README/pyproject description), plus `projects/reproduction/` (prompt, deterministic CLI, output report + figures), SciSciNet fetch script + metadata, `scripts/rev005_agent_reproduction.py`, `scripts/rev005_report_consistency.py`, `scripts/webkit_render_probe.swift`, `scripts/verify_visual_interaction.swift`, tests, sanitized P2 evidence, reports, design figure and 6 demo stills.
  - Tailored packaging: own `pyproject.toml` (name `sciflow-reproduction`, deps trimmed to core+P2: httpx/pydantic/duckdb/pandas/pyarrow/numpy/scipy/matplotlib/python-docx + pytest), `.gitignore` (`.env`, derived data, `*.mp4` ignored), `README.md` (setup, results, fresh-verification section, limitations), P2-focused `datasets/README.md`; `projects/reproduction/README.md` header updated to the standalone repo.
  - Tests: `tests/unit/test_harness.py` + `test_observability.py` copied; added `tests/unit/conftest.py` auto-skipping 13 shared-core tests that need the Project 1 ECNU dataset when `datasets/derived/ecnu_subset.duckdb` is absent; `tests/integration/test_real_data.py` reduced to the SciSciNet integrity test; added `tests/integration/test_reproduction_evidence.py` (p08 report/figure hashes vs manifest; rev005 PASS evidence + consistency checks). 78 tracked files, 5.4 MB.
- Fresh-clone-style verification in `/tmp/p2_verify` (clean copy, no venv/data/runtime): `.venv/bin/pip install -e ".[dev]"` exit 0; `datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576` exit 0 → 70,303 rows, `raw_sha256 e905bdee…` (≈71 s, matches manifest); `pytest tests` → **16 passed, 13 skipped**; `projects/reproduction/cli/reproduce.py` exit 0 with `harness_status: BLOCKED_LLM_CREDENTIALS` (no `.env`), statistics and binned table identical to committed manifest (Spearman −0.1296 / +0.2183, Welch p=0.00615, H=184.85, p=4.92e-38). Noted honestly: re-running rewrites report/manifest with new run ID/timestamp; `rev005_report_consistency.py` fails without the original gitignored runtime artifact store (tracked consistency JSON is the recorded output).
- Push: initial commit `f22b38348fa4ef3f765bbf7f5d4da3a827b93b84` ("Initial import: Project 2 standalone SciFlow reproduction (Nature 2019) with vendored shared core") pushed `main` → `origin/main` (exit 0, new branch). Secret scan of committed tree: only dummy `sk-ABCDEFGHIJKLMNOP1234567890` in the unit test; `.env.example` only, no key files. Verified: `git ls-remote` `refs/heads/main` == `f22b383…`; fresh `git clone --depth 1` → 78 files, and test suite replayed from the clone with SciSciNet data: 16 passed, 13 skipped.
- Monorepo docs updated (this commit, pushed to AgentForScience): `README.md`, `projects/reproduction/README.md`, `docs/DELIVERY_CHECKLIST.md`, `docs/FINAL_DELIVERY_CHECK.md`, `docs/REAL_LLM_EVIDENCE.md`, `docs/DEMO.md`, `docs/TEST_MATRIX.md` (`T-FINAL-REPO-02`), `docs/PROGRESS.md`. No submission email sent, no hosted demo video upload, no force push/history rewrite; human gates remain `HUMAN_REVIEW_PENDING`.

## Design Test Option A — paper-style figure redraw (2026-12-25)

- Requirement: Option A asks for one clear figure per attempted Coding Project in paper-figure style. The previous 2026-12-25 figures were content-complete but slide-like (rounded cards, pastel fills, no panel labels/legend, 180 dpi, no caption). Both were redrawn in `scripts/make_design_figures.py`; facts unchanged.
- Outputs (overwritten, same paths): `docs/design/project1_architecture.{svg,pdf,png}` (Figure 1) and `docs/design/project2_reproduction.{svg,pdf,png}` (Figure 2). Each is one figure with panel (a) workflow/design and panel (b) bounded substrate/boundaries (P1) or independent verification/limits/verdict (P2).
- Journal conventions: 180 mm double-column width; Arial 5.4–7.4 pt (6.7 pt caption); uniform 0.7 pt outlines and 0.75 pt connectors; flat semantic Okabe-Ito tints (blue agents/tools, green data/artifacts, orange deterministic baseline, red dashed limits/fail-closed boundary) with dash redundancy; bold lowercase panel labels (a)/(b); shared legend; caption below with bold "Figure N |" lead.
- Verification: `.venv/bin/python scripts/make_design_figures.py` → `DESIGN_FIGURES_OK`. `audit_layout` fails on overflow; measured rightmost text 174.0 mm (P1) and 175.7 mm (P2) of 180 mm, bottom margin 3.8 mm. PNG 4251 px wide @ 600 dpi (3916 / 4058 px tall). PDF MediaBox 510.24 × 469.98 / 510.24 × 486.99 pt (180 mm wide) with embedded Arial TrueType subsets (`ArialMT`, `Arial-BoldMT`). SVG keeps editable text (`svg.fonttype=none`; 65 / 46 `<text>` elements). Both PNGs inspected at full resolution (previews plus crops of role container, Track B and both captions).
- Facts re-verified against evidence before drawing: P1 OpenAlex ECNU 960 works (2015–2022) / 4,360 authors / 18,392 edges; tool names incl. `catalog.algorithms`; `d3@7.9.0`; retries ≤ 2. P2 70,303 papers (49,303 in 1954–2014), 24 × 1 MiB ranges, run `7a184de3` PASS (agent verification), chart `c046cc25`, gaps +0.00482 / −4.22, ρ −0.120 / +0.144, 104/104 values, 9/9 claims, `code.execute_untrusted` → `SANDBOX_UNAVAILABLE`.
- Sync/push: Project 2's three figure files copied to standalone repository `AgentForReproduction`, commits `e8ff03e` then `f94091e6e04f84fe782e84e91469d0adb1721880` (final files), pushed to `main` (`f22b383..f94091e`) and confirmed via `git ls-remote`. Monorepo docs updated (`FINAL_DELIVERY_CHECK.md`, `DELIVERY_CHECKLIST.md`, `TEST_MATRIX.md` T-P09-01, `PROGRESS.md`); this pass's monorepo commit hash is reported in the final response.
- Limitation: the locally recorded demo MP4s (gitignored, not uploaded) still show the previous figure revision in their intro slides; the factual content is identical. Re-record with `.venv/bin/python scripts/build_demo_videos.py --project all` (backend on 127.0.0.1:8765) if the updated figures must appear in the videos. R0–R4 and REV-* remain `HUMAN_REVIEW_PENDING`.

## Figure compliance pass — journal submission checklist (2026-12-25)

- Requirement: user supplied the figure-making checklist (sizes/panels, Helvetica/Arial 5–7 pt with larger bold upright (a)/(b), colour-blind-safe non-rainbow palette, low-saturation conceptual diagrams, consistent strokes, no on-figure clutter, standalone legends ≤300 words at the end of the main text, vector-first outputs with editable text/layers). Applied to both Option A figures.
- Changes in `scripts/make_design_figures.py`: removed embedded captions and on-figure key rows (figures are now figure-only; 180 × 143 mm and 180 × 150 mm); Arial is the only configured font (`font.sans-serif: ["Arial"]`), panel titles 7.0 pt and labels 5.4–6.6 pt, panel labels (a)/(b) 8.0 pt bold upright; replaced Okabe-Ito blue/green/orange/red with a low-saturation 5-hue palette (blue agents/tools, purple data/artifacts, amber deterministic baseline, grey interface, plum dashed limits/fail-closed boundary) with dash/label redundancy and no red+green pair; unified container strokes to 0.8 pt (standard 0.7 pt, connectors 0.75 pt); audit now also enforces font-size bounds (5.0–7.0 pt, only (a)/(b) at 8.0 pt).
- Standalone legends: `docs/design/FIGURE_LEGENDS.md` (Figure 1 = 176 words, Figure 2 = 171 words, both ≤300; title sentence, per-panel explanation, colour/line semantics, no methods detail; notes that no error bars apply).
- Verification: `scripts/make_design_figures.py` → `DESIGN_FIGURES_OK`; layout audit rightmost text 174.0 / 170.7 mm of 180 mm, bottom margins 6.3 / 7.9 mm, fonts 5.4–8.0 pt. PNG 4251 × 3377 / 4251 × 3543 px @ 600 dpi. PDF MediaBox 510.24 × 405.35 / 510.24 × 425.20 pt, 0 `/Subtype /Image` objects, embedded fonts only `ArialMT` + `Arial-BoldMT`. SVG: 54 / 37 `<text>` nodes, `font-family: 'Arial', sans-serif`, `svg.fonttype=none`. Both PNGs inspected at full resolution and as grayscale conversions (semantics remain readable via dashed boundary, dotted baseline frame, and explicit box text).
- Sync/push: Project 2 figure files + `docs/design/FIGURE_LEGENDS.md` (Figure 2 only) copied to standalone repository `AgentForReproduction`; commit `3eecfb82212661723a6b6325c04c33e85efc467d`, pushed `main` (`f94091e..3eecfb8`) and confirmed by `git ls-remote`. Monorepo docs updated (`FINAL_DELIVERY_CHECK.md`, `DELIVERY_CHECKLIST.md`, `TEST_MATRIX.md` T-P09-01, `projects/*/README.md`, `PROGRESS.md`); this pass's monorepo commit hash is reported in the final response.
- Unchanged limitations: demo MP4s (local, gitignored) still show the previous figure revision; R0–R4 / REV-* remain `HUMAN_REVIEW_PENDING`; the standalone repository does not include the figure generator script (`scripts/make_design_figures.py` stays in the monorepo).

## Submission checklist and email draft (2026-12-25)

- Requirement: user supplied the submission instructions (Part I Coding Test: per-project GitHub repo with source/setup/dependencies/README, ≤5 min narrated demo video each, email Yifang the repo links + demo video links + Design Test deliverable; Part II Design Test: one diagram shared by public link; paper reproduction of Wu, Wang & Evans 2019) and asked to organize the checklist and draft the email.
- Outputs: `docs/SUBMISSION_CHECKLIST.md` (requirement-by-requirement table with verified links and honest gaps) and `docs/SUBMISSION_EMAIL_DRAFT.md` (ready-to-send after placeholders are filled). README documentation index updated.
- Verified live links (HTTP 200 on 2026-12-25): both public repositories, both root READMEs, Project 1 system README, both PDF/PNG/SVG figure sets, and standalone legends (`docs/design/FIGURE_LEGENDS.md`).
- Gaps stated explicitly: (1) the two local demo MP4s (`docs/demo/project1_demo.mp4` 3:37.7, `docs/demo/project2_demo.mp4` 3:00.4) are gitignored and **not uploaded**, so public demo-video links do not exist yet and remain bracketed placeholders in the draft; uploading requires explicit authorization; (2) Yifang's email address and sender signature are placeholders; (3) the email is **not sent** (authorization required).
- No email was sent, no video uploaded, no new public link created beyond the already-authorized repositories; `pytest` unchanged (no code changes).
## Demo videos committed to public repositories (2026-12-25)

- User instruction: "mp4提交进仓库" (commit the MP4s into the repositories), resolving the only missing public links in the submission checklist.
- `.gitignore` (monorepo and standalone) now keeps `*.mp4`/`*.mov` ignored except narrow exceptions `!docs/demo/project1_demo.mp4` and `!docs/demo/project2_demo.mp4` (monorepo) / `!docs/demo/project2_demo.mp4` (standalone).
- Committed without re-encoding: monorepo commit `3feb529` adds `docs/demo/project1_demo.mp4` (20,679,821 B) and `docs/demo/project2_demo.mp4` (18,255,728 B) via `git push origin feat/sciflow-harness:main`; standalone repository `AgentForReproduction` commit `b332c8e4a65346da638dbd449c689de2ad07b550` adds `docs/demo/project2_demo.mp4` (same bytes) and was pushed to `main`. No history rewrite, no force push.
- Public links: Project 1 <https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project1_demo.mp4>; Project 2 <https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/demo/project2_demo.mp4> (monorepo copy <https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project2_demo.mp4>). Verified: GitHub blob pages HTTP 200; raw URLs return `Content-Length` 20,679,821 (P1) and 18,255,728 (P2) matching local files; remote `main` matched local at push time (monorepo `3feb529`, standalone `b332c8e`). GitHub anonymous contents API was rate-limited, so sizes were verified via raw headers and local `git cat-file -s`.
- Docs updated for the new state: `README.md`, `docs/DEMO.md`, `docs/DELIVERY_CHECKLIST.md`, `docs/FINAL_DELIVERY_CHECK.md`, `docs/REAL_LLM_EVIDENCE.md`, `docs/TEST_MATRIX.md` (T-P10-02 updated; T-SUB-01 added), `docs/SUBMISSION_CHECKLIST.md`, `docs/SUBMISSION_EMAIL_DRAFT.md` (demo-video placeholders replaced with the real links), `projects/explorer/README.md`, `projects/reproduction/README.md`, and the standalone repository's `README.md` + `projects/reproduction/README.md`. Historical entries above are preserved as written.
- Submission status: all repository, demo-video and Design Test links are now public; the email draft is complete except Yifang's email address and the sender signature. **No email has been sent** (requires explicit authorization). Other limitations unchanged: synthetic TTS narration, 10 fps WebKit snapshots (not OS capture), videos hosted only as repository files on GitHub, `BLOCKER-SANDBOX`, PARTIAL replication verdict, human review gates `HUMAN_REVIEW_PENDING`.

## Review gates

See `docs/REVIEW.md` for R0–R4 scope, exact commit hashes and human review state. All gates start as `HUMAN_REVIEW_PENDING`.
