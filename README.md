# SciFlow — Generalizable Scientific Multi-Agent Harness

**Public GitHub repositories:**
- **Monorepo (Project 1 + shared core + Project 2):** <https://github.com/Maydayahah/AgentForScience> (branch `main`; pushed from local `feat/sciflow-harness` on 2026-12-25 with user authorization; `git ls-remote` verified).
- **Project 2 standalone repository:** <https://github.com/Maydayahah/AgentForReproduction> (branch `main`; independent runnable extraction with the shared `core/` vendored from commit `05eea80`, verified in a fresh clone: install, SciSciNet fetch, tests, deterministic baseline).

Both repositories are public. The demo videos are committed in Git too: Project 1 at <https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project1_demo.mp4>; Project 2 at <https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/demo/project2_demo.mp4> (a copy also lives in the monorepo at `docs/demo/project2_demo.mp4`).

SciFlow implements the WHALES Lab Round 1 Coding / Design Test with **one shared Python core** and two independently runnable projects:

- **Project 1 (`projects/explorer/`)** — an interactive conversational web application where a user's natural-language analytical question is planned dynamically by role-specific LLM agents, executed through bounded tools on real OpenAlex data, and returned as an interactive, traceable visualization with follow-up support.
- **Project 2 (`projects/reproduction/`)** — an Agent-driven partial independent replication of Wu, Wang & Evans (Nature 2019, *"Large teams develop and small teams disrupt science and technology"*) on real SciSciNet v1 precomputed-metric data using the **same shared harness**, plus a deterministic secondary-analysis Word report and figures.
- **Design Test Option A** — one paper-style architecture/workflow figure per project (`docs/design/`).

## Verified status (agent verification — human review pending)

| Area | Status | Evidence |
|---|---|---|
| Real LLM end-to-end | **PASS** — real DeepSeek `deepseek-flash`; no mock in reported runs | `docs/REV001_REAL_LLM_VERIFICATION.md`, `docs/REAL_LLM_EVIDENCE.md` |
| Project 1 chat / history / multi-turn / refresh | **PASS with one limitation** — real WebKit `WKWebView`; saved history opens with zero LLM calls; visualization follow-up `9b8b03f9…` PASS; text-only follow-up `e81c7f66…` ends `PARTIAL` (documented) | `docs/UX_WORKSPACE_REFACTOR.md`, `artifacts/evidence/ux/final/final_ui_verification_evidence.json` |
| Project 1 three required chart classes + held-out | **PASS** — bar/line statistical chart, force-directed network, hierarchical edge bundling, plus held-out heatmap; all real Agent runs, real WebKit interaction | `docs/REV003_THREE_VIZ.md`, `docs/REV004_GENERALITY_FOLLOWUP.md` |
| Project 2 Agent-driven reproduction | **PASS (partial independent replication)** — final run `7a184de3-2126-4995-965d-b978c7f94790` evaluator `pass`; independent pandas/scipy recomputation `overall_pass=true`; 104/104 inline viz numbers traceable; WebKit interaction PASS | `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`, `artifacts/evidence/rev005_report_query_consistency.json` |
| Code / security audit | **PASS (13/13 checks)** — no hardcoded case workflows, read-only SQL guard + DuckDB connection lockdown, CSP + sandboxed iframe, fail-closed untrusted code | `docs/REV006_CODE_SECURITY_AUDIT.md`, `artifacts/evidence/rev006_code_security_audit.json` |
| Unit / integration tests | **PASS** — `.venv/bin/python -m pytest tests` → `34 passed` | `tests/unit/test_harness.py`, `docs/TEST_MATRIX.md` |
| Original Coding/Design Test checklist | **audited item by item** | `docs/FINAL_DELIVERY_CHECK.md`, `docs/DELIVERY_CHECKLIST.md` |
| Demo videos (≤5 min each) | **PUBLISHED (committed in public repos)** — real WKWebView renders of the live local app + local summary slides; synthetic English TTS narration; burned-in captions; 1280×720 @ 10 fps | Project 1: [docs/demo/project1_demo.mp4](https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project1_demo.mp4) (3:37.7, 20.7 MB); Project 2: [docs/demo/project2_demo.mp4](https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/demo/project2_demo.mp4) (3:00.4, 18.3 MB; monorepo copy in `docs/demo/`); manifest `docs/demo/recording_manifest.json`, stills `docs/demo/frames/` |
| Public GitHub repository | **PUSHED (public)** — <https://github.com/Maydayahah/AgentForScience> | `main` tracks local `feat/sciflow-harness`; first pushed commit `23bfc90`; verified with `git ls-remote origin` and a fresh clone |
| Project 2 standalone repository | **PUSHED (public)** — <https://github.com/Maydayahah/AgentForReproduction> | Independent runnable repo: vendored `core/` pinned to `05eea80`, P2 code/data scripts/tests/evidence/docs + 6 demo stills; initial commit `f22b383`; fresh-clone verification: `pip install -e ".[dev]"`, SciSciNet fetch (70,303 rows), `pytest` 16 passed / 13 skipped (ECNU-only scope), `reproduce.py` exit 0 |

Human review gates R0–R4 and all REV-* items remain `HUMAN_REVIEW_PENDING` (`docs/REVIEW.md`); agent PASS checks are not human approval. Both repositories were pushed to the public GitHub URLs above with explicit user authorization on 2026-12-25, and the demo MP4s were committed on 2026-12-25 with explicit user instruction (narrow `.gitignore` exceptions). A submission email draft exists (`docs/SUBMISSION_EMAIL_DRAFT.md`) with all links filled in, but no email has been sent yet.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Real data: small documented subsets (raw/derived files are gitignored; see datasets/README.md)
.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120
.venv/bin/python datasets/scripts/fetch_openalex_annual_totals.py
.venv/bin/python datasets/scripts/build_graph_views.py
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576

# Configure a real OpenAI-compatible LLM (required for real Agent runs; never commit .env)
cp .env.example .env    # set SCIFLOW_LLM_API_KEY (+ optional base URL / model)

# Project 1 web application -> http://127.0.0.1:8765
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765

# Project 2 (baseline deterministic secondary analysis + optional LLM harness plan)
.venv/bin/python projects/reproduction/cli/reproduce.py

# Project 2 Agent-driven reproduction + independent verification (uses real LLM)
.venv/bin/python scripts/rev005_agent_reproduction.py
.venv/bin/python scripts/rev005_report_consistency.py --out artifacts/evidence/rev005_report_query_consistency.json

# Tests and artifact replay
.venv/bin/python -m pytest tests
.venv/bin/python scripts/replay_evidence.py <viz_artifact_id>
```

If `SCIFLOW_LLM_API_KEY` is missing, the app reports `BLOCKED_LLM_CREDENTIALS` honestly and does not fabricate an LLM result.

## Repository layout

```text
core/agent/          LLM provider abstraction (OpenAI-compatible, fail-closed blocked, mock for unit tests)
core/harness/        typed state, dynamic DAG planner, role agents, scheduler, validators, revision, replay
core/tools/          generic versioned tool catalog: read-only SQL, graph.build, viz.publish, provenance guards
core/observability/  redacted append-only JSONL events + atomic SHA256 artifact manifests
projects/explorer/   FastAPI backend + static conversational frontend (Project 1)
projects/reproduction/  paper question, deterministic CLI report, figures, Word report (Project 2)
datasets/            fetch/sample scripts, metadata scope notes, real derived data (gitignored)
scripts/             reproduction, consistency, security audit, WebKit scenario evidence, design figures
docs/                progress, review, decisions, test matrix, provenance, reproduction, UX, design figures
artifacts/evidence/  curated sanitized evidence (manifests, summaries, screenshots, interaction JSON)
.sciflow/runtime/    ignored full logs, raw data, artifact store
```

## Documentation index

- `docs/FINAL_DELIVERY_CHECK.md` — original Coding / Design Test requirements audited item by item with gaps
- `docs/DELIVERY_CHECKLIST.md` — delivery status (repos, figures, reports, videos, links)
- `docs/SUBMISSION_CHECKLIST.md` — submission checklist mapped to the Coding/Design Test instructions (links, gaps)
- `docs/SUBMISSION_EMAIL_DRAFT.md` — draft submission email to Yifang (not sent; repo, demo-video and figure links filled in; recipient/signature pending)
- `docs/PROGRESS.md` — full stage history P00–P16 and Final Delivery
- `docs/REVIEW.md` — R0–R4 snapshots, REV-001..REV-006 corrections, human review state
- `docs/TEST_MATRIX.md` — every verified check with exact command + evidence
- `docs/DATA_PROVENANCE.md` — real data sources, filters, sampling, hashes, bias
- `docs/PAPER_REPRODUCTION.md` — Project 2 methods, results, comparison, limitations
- `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md` — final Agent-driven reproduction report + rejected-run history
- `docs/REV003_THREE_VIZ.md` — three required visualization classes (bar, force network, HEB)
- `docs/REV004_GENERALITY_FOLLOWUP.md` — held-out heatmap and follow-up generality
- `docs/UX_WORKSPACE_REFACTOR.md` — conversational workspace acceptance A–F + Final Delivery UI verification
- `docs/REV006_CODE_SECURITY_AUDIT.md` — code review and security boundaries
- `docs/DEMO.md` — ≤5-minute demo scripts per project + committed demo videos (`docs/demo/project{1,2}_demo.mp4`, synthetic TTS narration, captions; public links inside)
- `projects/explorer/README.md` — Project 1 run instructions and design
- `projects/reproduction/README.md` — Project 2 run instructions and results
- `datasets/README.md` — dataset scripts and scope metadata

## Known limitations

- **Delivery partly remote:** public repositories <https://github.com/Maydayahah/AgentForScience> (monorepo: Project 1 + shared core + Project 2) and <https://github.com/Maydayahah/AgentForReproduction> (Project 2 standalone, vendored core pinned to `05eea80`) exist — both public, pushed with user authorization, so the materials are publicly visible. Demo videos are committed in those repositories (links above), and the Design Test figures are published there. The submission email to Yifang is drafted (`docs/SUBMISSION_EMAIL_DRAFT.md`) but not sent (recipient address/signature and explicit send authorization pending). The two-project monorepo is retained in addition to the independent Project 2 repo.
- **Public-repo leftovers:** 6 tracked files (evidence JSONs and two docs) contain absolute local paths `/Users/zhongyibugu/...`; no real API keys are present (history scan found only the dummy `sk-ABCDEFGHIJKLMNOP1234567890` literal in a unit test).
- **Demo videos:** committed in the public repositories — Project 1 [docs/demo/project1_demo.mp4](https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project1_demo.mp4) (3:37.7) and Project 2 [docs/demo/project2_demo.mp4](https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/demo/project2_demo.mp4) (3:00.4; copy in monorepo `docs/demo/`), 1280×720 @ 10 fps, H.264 + AAC, synthetic macOS TTS narration, burned-in captions; rendered from real WKWebView pages by `scripts/record_demo.swift` + `scripts/build_demo_videos.py` (10 fps WebKit snapshots rather than OS screen capture; narration is synthetic, not a human voice). Stills in `docs/demo/frames/`, per-scene timings in `docs/demo/recording_manifest.json`.
- **`BLOCKER-SANDBOX`:** no verified OS/container isolation; arbitrary generated Python (`code.execute_untrusted`) is fail-closed `SANDBOX_UNAVAILABLE`. SQL is validated read-only with DuckDB external access locked; HTML/SVG/JS renders inside a CSP-hardened `sandbox="allow-scripts"` iframe. These are defense-in-depth, not a formal sandbox.
- **Text-only follow-ups:** visualization follow-ups PASS; a text-only follow-up (`e81c7f66…`) is `PARTIAL` because the evaluator runs before the Reporter and plan `report` steps are skipped.
- **Scientific scope:** SciSciNet byte-range sample is deterministic, not a uniform random sample; `Disruption` is precomputed, not recomputed; results are descriptive/correlational (partial replication), not causal.
- **Local backend:** loopback-only, no authentication/CSRF; artifact hashes are local manifests, not signatures.
- **Human review:** R0–R4 and REV-* remain `HUMAN_REVIEW_PENDING`.
