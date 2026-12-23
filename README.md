# SciFlow

Generalizable scientific multi-agent harness for interactive data science (Project 1) and Nature paper reproduction (Project 2).

> **Status (P00):** bootstrap skeleton, observability contract and environment audit only. Real LLM and isolated code-execution credentials are currently missing — see `docs/PROGRESS.md`. Do not treat this as a completed candidate.

## Quick start (P00)

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest tests/unit -q
.venv/bin/python scripts/p00_smoke.py
```

Real LLM runs require a local `.env` (see `.env.example`):
```bash
cp .env.example .env
# fill SCIFLOW_LLM_API_KEY with your OpenAI-compatible key
```

## Layout

- `core/config.py` — environment configuration with secret hygiene
- `core/observability/` — append-only structured events, redaction, atomic SHA256 artifact store
- `projects/explorer/` — Project 1 interactive web application (P03+)
- `projects/reproduction/` — Project 2 paper reproduction CLI using the same core (P08+)
- `datasets/` — reproducible fetch/sample scripts, ignored raw data, versioned fixtures
- `docs/` — PROGRESS, REVIEW, DECISIONS, TEST_MATRIX, DATA_PROVENANCE, PAPER_REPRODUCTION
- `.sciflow/runtime/` — ignored structured logs, intermediates and manifests

## Governance

See `AGENTS.md` and `SCIFLOW_DEVELOPMENT_PLAN.md` for the execution contract, deadlines and acceptance matrix. Human review gates R0–R3 are recorded in `docs/REVIEW.md`; engineering self-tests never count as human approval.
