# Real LLM End-to-End & Chart Interaction Evidence

> Generated from live runs on 2026-12-23. No simulated LLM outputs. Human review gates remain HUMAN_REVIEW_PENDING.

## Configuration (secret-free summary)

- `.env` (gitignored, never committed): `SCIFLOW_LLM_BASE_URL=https://api.deepseek.com/v1`, `SCIFLOW_LLM_MODEL=deepseek-flash` (simplest available model; `deepseek-chat` alias resolves to it), `SCIFLOW_LLM_REASONING_EFFORT=none`, `SCIFLOW_MAX_RETRIES=3`, `SCIFLOW_SANDBOX_MODE=fail_closed`.
- `GET /health` exposes only `redacted_summary()`; no API key appears in event logs, run states, evidence JSON, or Git history.
- Engineering fixes required by real provider behavior: `reasoning_effort` passthrough (reasoning tokens otherwise exhausted `max_tokens` before content), balanced-brace `parse_json_object` (tolerates trailing text/fences), `SCIFLOW_MAX_RETRIES` config, higher viz token budget.

## Project 1 — two real LLM runs via live API

| Item | Run 1 (base) | Run 2 (follow-up, lineage) |
|---|---|---|
| run_id | `0acad5af-6954-4f15-aaad-4fe81e1caa11` | `82102c89-46b5-4b88-a8ee-b29707095c06` |
| status | `PASS` | `PASS` |
| parent_run_id | — | `0acad5af-6954-4f15-aaad-4fe81e1caa11` |
| real LLM calls | 6 started / 6 finished | 7 started / 7 finished |
| models | deepseek-flash | deepseek-flash |
| completed steps | s1_inspect, s2_aggregate, s3_publish_viz | s1_inspect, s2_query, s3_viz, s4_verify |
| viz artifact | `3c11cbc1-4759-4377-b1a2-68ac00a9c855` (SHA256 `4fddf462f9cf4d50…`, 302045 B) | `961dd2d0-3202-44c9-89ec-4b91be0fb38a` (SHA256 `e88919593962493e…`, 289407 B) |

- Full trace: `artifacts/evidence/real_llm_e2e_evidence.json` (every event, usage record, evaluator decision, artifact manifest).
- Run 1 evaluator uncertainty recorded honestly: `Annual counts are uniformly 120 for every year 2015-2022, which is suspicious for a real dataset and may indicate a capped/sampled query or a synthetic fixture; the query_result preview does not show a 'top' section, so top-concept ranking appears to be derived from the matrix section. Semantic correctness of the underlying data could not be independently verified from the artifacts alone.` (annual counts are uniformly 120 by design of the stratified 120/year sample).

## Real browser chart interaction evidence (macOS WebKit / WKWebView)

Script: `scripts/verify_visual_interaction.swift`. Loads the actual CSP-protected artifact HTML in a real WebKit engine, dispatches genuine DOM mouse/click events, captures tooltip text, before/after class-state diff, and a WKWebView snapshot PNG.

| Evidence | Run 1 chart | Run 2 chart |
|---|---|---|
| interaction_pass | `true` | `true` |
| external URLs | 0 | 0 |
| hover target | `dispatch:mouseover:g.bar` | `dispatch:mouseover:rect.hit` |
| tooltip text captured | `2015Publications: 120` | `2015Avg citations: 46.28Median: 20.0Total citations: 5,554Works: 120` |
| filter click target | `dispatch:click:span.chip.off` | `dispatch:click:div.chip` |
| state_before → state_after changed | `true` | `true` |
| screenshot | `artifacts/evidence/webkit/run1_chart.png` (399361 B) | `artifacts/evidence/webkit/run2_chart.png` (237953 B) |

## Project 2 — dynamic LLM path on shared harness

- `projects/reproduction/cli/reproduce.py` with credentials configured executed Harness run `ed3f6cc3-765e-46d0-a657-8bb7a2e203b5` (`deepseek-flash`), status `PARTIAL`: all 4 plan steps completed with no unrecovered error; evaluator conservatively returned `revise` (share-definition mismatch / viz internals not verified by the evaluator). The separately labeled deterministic secondary analysis (70,303 real SciSciNet rows) remains the authoritative report in `projects/reproduction/output/report.docx`.

## Reproduction commands

```bash
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
.venv/bin/python scripts/real_llm_e2e.py
swift scripts/verify_visual_interaction.swift <viz.html> <chart.png> <interaction.json> <run_id>
.venv/bin/python projects/reproduction/cli/reproduce.py
```

## Still unresolved

- BLOCKER-SANDBOX: no container/OS isolation; `code.execute_untrusted` remains fail-closed (ADR-002).
- Demo videos ≤5 min each: NOT_RUN (no screen recording performed); only `docs/DEMO.md` scripts.
- Remote repositories, email, and application submission: NOT_RUN / NOT AUTHORIZED pending human review.
- R0–R3 human review gates: HUMAN_REVIEW_PENDING (Agent verification is not human approval).
