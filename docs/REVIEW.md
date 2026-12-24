# Human Review Checkpoints

> Agent engineering PASS/FAIL is **not** human approval. Only the user may set a gate to `APPROVED` or `CHANGES_REQUESTED`. Review snapshots are immutable Git commits (optional tags); never rewrite them.

| Gate | Trigger | Commit (verified) | Review scope | Reproduction | Human state |
|---|---|---|---|---|---|
| R0 | After P01 | `24836df7ef9855887b237fb0006d37da26595969` (tag `milestone/R0-pass`) | Real data source, schema, counts, provenance, LLM/sandbox status, architecture | `git show --stat 24836df`; `.venv/bin/python -m pytest tests`; `cat artifacts/evidence/p01_*_manifest.json` | HUMAN_REVIEW_PENDING |
| R1 | After P03 | `82574d76827105f9489320a6f69f7ddf53cd567e` (tag `milestone/R1-pass`) | First end-to-end API run, trace, API tests, diff | `git show --stat 82574d7`; `.venv/bin/python -m pytest tests`; `curl http://127.0.0.1:8765/health` | HUMAN_REVIEW_PENDING |
| R2 | After P07 | `d81f9e022e3a758a71926f4ed7d46f5b2e9abaac` (tag `milestone/R2-partial`) | Project 1 review snapshot: UI, generic catalog, lineage, recovery, replay, tests (real LLM/browser evidence BLOCKED) | `git show --stat d81f9e0`; `.venv/bin/python -m pytest tests`; `curl http://127.0.0.1:8765/` | HUMAN_REVIEW_PENDING |
| R3 | After P10 | `3892bc0e333eea76fe058eec6b79aa923387915c` (tag `milestone/R3-partial`; packaging fix `8f093ab`) | Dual-project candidate, P2 report, design figures, README, clean-start (real LLM/video/remote pending) | `git show --stat 3892bc0`; `.venv/bin/python -m pytest tests`; `cat docs/DELIVERY_CHECKLIST.md` | HUMAN_REVIEW_PENDING |
| R4 | After P11 | `15835ba258a5c01df8c0b680b9652ca0d899ed35` (tag `milestone/R4-real-llm`) | Real DeepSeek `deepseek-flash` 2-run end-to-end trace, WebKit chart interaction JSON + PNG evidence, P2 dynamic LLM PARTIAL note, secret hygiene | `git show --stat 15835ba`; `.venv/bin/python scripts/real_llm_e2e.py`; `swift scripts/verify_visual_interaction.swift ...`; `cat docs/REAL_LLM_EVIDENCE.md` | HUMAN_REVIEW_PENDING |

## Reviewer feedback log

| ID | Gate | User instruction | Correction commit | Retest evidence | State |
|---|---|---|---|---|---|
| REV-S2 | R4 (post-review correction) | Diagnose repeated `BinderException` in `s2_crossfield_query`, audit `graph.build` / `viz.publish` continuing after prerequisite failure, add generic failure-aware revision + dependency blocking + viz data integrity, rerun same request | `4a4fa1da0dcac97189532211bcb7a65ccf55de21` (+ docs commit) | `docs/REV_S2_CROSSFIELD_AUDIT.md`; `artifacts/evidence/rev_s2_crossfield_failure_audit.json`; `rev_s2_rerun_audit.json` (rerun #1 FAIL); `rev_s2_rerun_v2_audit.json` (rerun #2 PASS, run `b94c97fe-5a8d-4798-9ea9-df31d019d49b`); `pytest tests` 21 passed | HUMAN_REVIEW_PENDING |

### REV-S2 summary (agent review only — human state unchanged)

- Old run `94d89f4c-6ee2-4a15-a61e-73a69a78fa5b`: first error = attempt 1 `08:49:11.525Z` `SUM(weight)` in `summary` CTE (derived-table scope), 4 attempts all BinderException, attempt 4 == attempt 2 SQL hash; old harness fed no prior SQL/schema hint/directive; s3/s4 executed after s2 exhaustion; old graph 300 nodes/156 edges all cross-field but `graph.build` used independent SQL; old viz embedded only 30/30 edges (126 silently missing).
- Generic fixes: non-overwriting artifact store, full SQL/LLM-response audit trail, schema-hint + duplicate-SQL skip, dependency blocking with explicit partial report, `__SCIFLOW_DATA__` injection + exact graph/HTML validation (`VIZ_DATA_MISMATCH`).
- Honest result: rerun #1 `af72d0f3…` harness PASS but independent viz audit **FAIL** (same-field Physics edge fabricated); rerun #2 `b94c97fe…` **PASS** (1,532-row s2 query, 58 nodes/52 edges all cross-field, viz exact 58/52, 7/7 artifact hashes).
- Residual gaps: `graph.build` still does not consume the s2 `query_result` artifact (scheduling-level dependency only); subgraph is weight-filtered (52 of 1,492 edges); old SQL texts unrecoverable; `BLOCKER-SANDBOX` unchanged. Human gates R0–R4 remain `HUMAN_REVIEW_PENDING`.

## P00 baseline review (non-gate)

- Commit: `aa8446c8040d02ca5e0cf60fab5117aea9c117cf` (`feat/sciflow-harness`, local only)
- Status: `HUMAN_REVIEW_PENDING`
- Commands for reviewer:
  ```bash
  git status --short
  git show --stat --oneline HEAD
  .venv/bin/python -m pytest tests/unit -q
  .venv/bin/python scripts/p00_smoke.py
  ```
