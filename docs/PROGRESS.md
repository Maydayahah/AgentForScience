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
| **Real LLM API** | **MISSING / BLOCKED** — no `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`; Ollama not running with no models; local WorkBuddy VLM endpoint returned `unauthorized` |
| **Container/OS sandbox** | **BLOCKED** — no docker/podman/bubblewrap/firejail; `sandbox-exec` fails with `Operation not permitted` |

### Immediate blockers & decisions

1. **BLOCKER-LLM:** real LLM runs cannot execute until the user supplies an OpenAI-compatible `SCIFLOW_LLM_API_KEY` (+ optional `SCIFLOW_LLM_BASE_URL`, `SCIFLOW_LLM_MODEL`) or explicitly authorizes an alternative managed LLM. Provider abstraction + deterministic mock tests are built now; real LLM runs are marked `BLOCKED`, never simulated.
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

## Review gates

See `docs/REVIEW.md` for R0–R3 scope, exact commit hashes and human review state. All gates start as `HUMAN_REVIEW_PENDING`.
