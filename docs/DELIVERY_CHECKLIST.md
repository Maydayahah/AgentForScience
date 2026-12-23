# Delivery Checklist (verified status, no fabricated links)

| Item | Status | Actual path / note |
|---|---|---|
| Project 1 local repo | READY (local only) | this workspace, branch `feat/sciflow-harness` |
| Project 2 local repo + README | READY (local only) | `projects/reproduction/`, shares `core/`; independent repo split pending user remote authorization |
| GitHub repo URLs | NOT_CREATED | no remote configured, no push performed (requires explicit user authorization) |
| Design Option A figures | READY | `docs/design/project1_architecture.{svg,png,pdf}`, `project2_reproduction.{svg,png,pdf}` |
| Project 2 report | READY | `projects/reproduction/output/report.docx` (189 KB), figures in `output/figures/` |
| Project 1 live local URL | RUNNING (local) | `http://127.0.0.1:8765` (uvicorn process on localhost only) |
| Demo videos (≤5 min each) | NOT_RUN / PENDING_USER_RECORDING | scripts in `docs/DEMO.md`; no recording capability available; no video links fabricated |
| Real LLM end-to-end runs | BLOCKED | `SCIFLOW_LLM_API_KEY` missing; no simulated result claimed as real |
| Isolated arbitrary code execution | BLOCKED | no container/OS sandbox; fail-closed ADR-002 |
| Human review gates R0–R3 | HUMAN_REVIEW_PENDING | `docs/REVIEW.md`; Agent self-tests never count as approval |
| Submission email / external publication | NOT_SENT | requires explicit user final review and authorization |

## Reproducible verification commands

```bash
.venv/bin/python -m pytest tests
.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120
.venv/bin/python datasets/scripts/build_graph_views.py
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576
.venv/bin/python projects/reproduction/cli/reproduce.py
.venv/bin/python scripts/make_design_figures.py
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
```
