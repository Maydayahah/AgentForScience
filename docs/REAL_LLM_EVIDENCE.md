# Real LLM End-to-End & Chart Interaction Evidence

> Started from live runs on 2026-12-23 (P08/P11) and updated 2026-12-25 for the Final Delivery state. No simulated LLM outputs are reported as real; unit tests use a separately labeled mock provider. Human review gates remain `HUMAN_REVIEW_PENDING`.

## Configuration (secret-free summary)

- `.env` (gitignored, never committed): `SCIFLOW_LLM_BASE_URL=https://api.deepseek.com/v1`, `SCIFLOW_LLM_MODEL=deepseek-flash` (simplest available model; `deepseek-chat` alias resolves to it), `SCIFLOW_LLM_REASONING_EFFORT=none`, `SCIFLOW_MAX_RETRIES=3`, `SCIFLOW_SANDBOX_MODE=fail_closed`.
- `GET /health` exposes only `redacted_summary()`; no API key appears in event logs, run states, evidence JSON, or Git history.
- Engineering fixes required by real provider behavior: `reasoning_effort` passthrough (reasoning tokens otherwise exhausted `max_tokens` before content), balanced-brace `parse_json_object` (tolerates trailing text/fences), `SCIFLOW_MAX_RETRIES` config, higher viz token budget; later `planner-v6` / `roles-v9` prompt updates and in-loop `BAD_ROLE_OUTPUT` revision.

## Final verified real-LLM evidence (authoritative for delivery)

| Scope | Run(s) | Status / evidence |
|---|---|---|
| Project 1 three required visualizations + held-out | Q1 `59f5200a…` bar/line chart; Q2 `e34daa9b…` force network (150 nodes/449 edges); Q3 `3b669759…` hierarchical edge bundling (exact reuse 150/449 + 158 hierarchy links); heatmap `8c4e853a…` + follow-up `8119958e…` | All PASS (evaluator pass); real WebKit `interaction_pass=true`; `docs/REV003_THREE_VIZ.md`, `docs/REV004_GENERALITY_FOLLOWUP.md` |
| Project 1 chat UI, history, multi-turn, refresh | base `7a184de3…`; visualization follow-up `9b8b03f9…` PASS (new viz `ae20e1d7…`); text-only follow-up `e81c7f66…` PARTIAL (documented) | `docs/UX_WORKSPACE_REFACTOR.md` §6, `artifacts/evidence/ux/final/final_ui_verification_evidence.json` |
| Project 2 Agent-driven reproduction | final `7a184de3-2126-4995-965d-b978c7f94790` PASS / evaluator pass; viz `c046cc25…`; independent recomputation `overall_pass=true` | `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`, `artifacts/evidence/rev005_agent_reproduction_evidence.json`, `rev005_report_query_consistency.json`, `rev005_repro_viz_v4_interaction.json/.png` |
| Security / code audit | 8 real runs analyzed (7 distinct capability sequences / 11 distinct SQL / 8 distinct viz hashes) | `docs/REV006_CODE_SECURITY_AUDIT.md`, `artifacts/evidence/rev006_code_security_audit.json` |

## Historical record — P11 real-LLM smoke & browser interaction (2026-12-23)

| Item | Run 1 (base) | Run 2 (follow-up, lineage) |
|---|---|---|
| run_id | `0acad5af-6954-4f15-aaad-4fe81e1caa11` | `82102c89-46b5-4b88-a8ee-b29707095c06` |
| status | `PASS` | `PASS` |
| parent_run_id | — | `0acad5af-6954-4f15-aaad-4fe81e1caa11` |
| real LLM calls | 6 started / 6 finished | 7 started / 7 finished |
| models | deepseek-flash | deepseek-flash |
| completed steps | s1_inspect, s2_aggregate, s3_publish_viz | s1_inspect, s2_query, s3_viz, s4_verify |
| viz artifact | `3c11cbc1-4759-4377-b1a2-68ac00a9c855` (302,045 B) | `961dd2d0-3202-44c9-89ec-4b91be0fb38a` (289,407 B) |

- Full trace: `artifacts/evidence/real_llm_e2e_evidence.json`.
- Run 1 evaluator uncertainty is recorded honestly: annual counts are uniformly 120 per year because of the stratified 120/year sample, and the evaluator flagged that the underlying data semantics could not be verified from artifacts alone. REV-002 added `publication_year_totals` with complete annual counts (30,381 works; 23,884 journal articles) and runtime dataset-scope notes.
- Historical real-browser interaction (script `scripts/verify_visual_interaction.swift`): run 1 chart `interaction_pass=true` (hover `g.bar`, tooltip `2015 Publications: 120`, chip filter click, screenshot `artifacts/evidence/webkit/run1_chart.png`), run 2 chart `interaction_pass=true` (hover `rect.hit`, tooltip with avg/median/total citations, chip click, screenshot `run2_chart.png`; 0 external URLs).

## Historical record — P08 Project 2 dynamic LLM path (2026-12-23)

- `projects/reproduction/cli/reproduce.py` with credentials configured executed Harness run `ed3f6cc3-765e-46d0-a657-8bb7a2e203b5` (`deepseek-flash`), status `PARTIAL`: all 4 plan steps completed with no unrecovered error, but the evaluator conservatively returned `revise` (share-definition mismatch / viz internals not verified).
- That P08 run predates the Final Delivery generic harness fixes; the **final Agent-driven reproduction run is `7a184de3-2126-4995-965d-b978c7f94790` PASS** (see table above and `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`). `projects/reproduction/output/report.docx` remains the separately labeled deterministic baseline report.

## Reproduction commands

```bash
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
.venv/bin/python scripts/real_llm_e2e.py
.venv/bin/python scripts/rev005_agent_reproduction.py
.venv/bin/python scripts/rev005_report_consistency.py --out artifacts/evidence/rev005_report_query_consistency.json
swift scripts/verify_visual_interaction.swift <viz.html> <chart.png> <interaction.json> <run_id>
.venv/bin/python projects/reproduction/cli/reproduce.py
```

## Still unresolved

- `BLOCKER-SANDBOX`: no container/OS isolation; `code.execute_untrusted` remains fail-closed `SANDBOX_UNAVAILABLE` (ADR-002).
- Demo videos ≤5 min each: committed in the public repositories (`PUBLISHED`) — Project 1 <https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project1_demo.mp4> (217.68 s) and Project 2 <https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/demo/project2_demo.mp4> (180.40 s; monorepo copy `docs/demo/project2_demo.mp4`), 1280×720 @ 10 fps, rendered from real WKWebView pages of the live local app plus local summary slides, synthetic macOS TTS narration + burned-in captions (`scripts/record_demo.swift`, `scripts/build_demo_videos.py`; manifest `docs/demo/recording_manifest.json`, stills `docs/demo/frames/`); scripts in `docs/DEMO.md`. Committed 2026-12-25: monorepo `3feb529`, standalone `b332c8e`.
- Public GitHub repositories pushed with user authorization: monorepo <https://github.com/Maydayahah/AgentForScience> (branch `main`, verified) and Project 2 standalone <https://github.com/Maydayahah/AgentForReproduction> (branch `main`, initial commit `f22b383`, fresh-clone verified); demo videos are committed in both repositories; the submission email is drafted (`docs/SUBMISSION_EMAIL_DRAFT.md`) but not sent (recipient/signature and explicit authorization pending); no application submission performed.
- R0–R4 and REV-* human review gates: `HUMAN_REVIEW_PENDING` (Agent verification is not human approval).
