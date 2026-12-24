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
| REV-UX | R4 (post-review UX refactor) | Rebuild the test panel into a Conversational Visual Analytics Workspace: two-column layout, chat stream, unified composer, persisted visualization history, click-to-restore saved artifacts (no LLM call), explicit Continue-from-result lineage, collapsible Evidence/Trace per Run ID, real-browser acceptance A–F | `b3ea50611a13c59e119ba2a1019f3cd4c08050c7` (+ docs commit) | `docs/UX_WORKSPACE_REFACTOR.md`; `artifacts/evidence/ux/acceptance_evidence.json`; screenshots `A_*`–`F_*`, `T1..T4`; session `b8a302ca-9485-4b60-a67e-1b018573cf66`; `pytest tests` 25 passed | HUMAN_REVIEW_PENDING |
| REV-005 | R3 Review Correction | Project 2 Agent-driven reproduction with the shared Harness on real LLM: re-enter the Nature 2019 paper (Wu, Wang & Evans) and research question, Agent generates research plan, methods, execution instructions and report; distinguish fixed-script experiment from Agent-driven run; audit SciSciNet sampling scope, duplicates, missing values, team classification, metric definitions and statistical limits; no strong causal claims | `c04da49` (+ docs commit) | `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`; `artifacts/evidence/rev005_agent_reproduction_evidence.json` (run `d1b3a5cd…` PARTIAL: 5-step LLM plan, real SQL with ParserException recovery, evaluator revise, no-causal report; independent 70,303-row audit; viz `8d7d32dc…` non-rendering failure kept) | HUMAN_REVIEW_PENDING |
| REV-003 | R3 Review Correction | Real three-visualization end-to-end test via Web UI: (1) ECNU annual publication trend with actual counts, (2) force-directed co-authorship network with interactive node selection, (3) hierarchical edge bundling of the same network + hierarchy explanation; real LLM dynamic processing, record request/plan/code/tools/artifacts/browser interaction, no question-specific workflows | `efb7962f6e1a80f47b74c9d6e73356ca5720a5ee` (+ docs commit) | `docs/REV003_THREE_VIZ.md`; `artifacts/evidence/rev003_three_viz_evidence.json`; screenshots/interaction JSONs under `artifacts/evidence/rev003/`; Q1 `59f5200a…` PASS, Q2 `e34daa9b…` PASS, Q3 attempt1 `0b0de67a…` PARTIAL (kept), Q3 rerun `97a28127…` PARTIAL (valid artifact); 27 passed | HUMAN_REVIEW_PENDING |
| REV-004 | R3 Review Correction | Generality and multi-turn: freeze implementation, ask a new heatmap question (field × publication year), then a natural-language follow-up; verify `parent_run_id`, data reuse and an actual visualization modification; record success or real failure | `af160baaf25ca73cce5d2d80e769183095b88d13` (+ docs commit) | `docs/REV004_GENERALITY_FOLLOWUP.md`; `artifacts/evidence/rev004_generality_followup_evidence.json`; runs `8c4e853a…` PASS and `8119958e…` PASS; interaction JSONs; 27 passed | HUMAN_REVIEW_PENDING |
| REV-001 | R3 Review Correction | Real LLM verification: check local LLM config, smoke-test the real API without disclosing the key, verify independent multi-agent calls, dynamic planning, tool execution, artifact generation and evaluation, save full redacted call evidence | `1497efcac08eb2a6a7fc5b94f6c2f6813f11bf50` (+ docs commit) | `docs/REV001_REAL_LLM_VERIFICATION.md`; `artifacts/evidence/rev001_real_llm_verification.json` (run `rev001-29b11fdb…` PASS, 6 calls / 5 roles, redaction_ok) | HUMAN_REVIEW_PENDING |
| REV-002 | R3 Review Correction | Fix data semantics: the 120/year OpenAlex sample cannot support annual publication trend analysis; acquire real complete annual totals, keep the sample for network analysis, make the Agent recognise data scope, sampling bias and statistical applicability, and forbid reporting sample counts as totals | `21196ac30d8fe45adf87c5ba01cf4aadc89694fd` (+ docs commit) | `docs/REV002_DATA_SEMANTICS.md`; `artifacts/evidence/rev002_openalex_annual_totals.json`; `datasets/metadata/ecnu.json`; `pytest tests` 26 passed | HUMAN_REVIEW_PENDING |
| REV-S2 | R4 (post-review correction) | Diagnose repeated `BinderException` in `s2_crossfield_query`, audit `graph.build` / `viz.publish` continuing after prerequisite failure, add generic failure-aware revision + dependency blocking + viz data integrity, rerun same request | `4a4fa1da0dcac97189532211bcb7a65ccf55de21` (+ docs commit) | `docs/REV_S2_CROSSFIELD_AUDIT.md`; `artifacts/evidence/rev_s2_crossfield_failure_audit.json`; `rev_s2_rerun_audit.json` (rerun #1 FAIL); `rev_s2_rerun_v2_audit.json` (rerun #2 PASS, run `b94c97fe-5a8d-4798-9ea9-df31d019d49b`); `pytest tests` 21 passed | HUMAN_REVIEW_PENDING |

### REV-005 summary (agent review only — human state unchanged)

- Distinction explicit: deterministic fixed-SQL report (`projects/reproduction/cli/reproduce.py`, `p08_reproduction_manifest.json`) vs the fresh real-LLM shared-Harness run `d1b3a5cd-e6cc-4ea1-be7e-f4ff74be0812` (session `rev005-4f6d5eac`, scope `sciscinet`, `deepseek-flash`); no shared code path, plan/SQL/report generated live.
- Real Agent-driven execution: Planner produced a 5-step plan (schema profile → core team-size buckets → robustness strata → visualization → report) with constraints (read-only SQL, no causal claims, must-state caveats, n<30 suppression); data role SQL attempt 1 PASS (11 rows), robustness SQL attempt 1 real `ParserException` → revised attempt 2 PASS (26 rows); evaluator `revise` (308 KB HTML not fully inspected; rank stats only inline in viz) → **PARTIAL**.
- Data-quality audit (independent read-only DuckDB): 70,303 rows, 1876–2022 (49,303 in 1954–2014), PaperID unique, 4 duplicate DOI rows = 5× malformed `10.3324/%X`, missing DOI 2,776 / DocType 4,614 / Institution_Count 16,136 / C5 14,064 / C10 29,332; Team_Size 1–2935 median 3, small m≤3 39,317 vs large m>3 30,986; precomputed Disruption (not recomputed); Spearman ρ(log2 m, D) = −0.1299, ρ_cit = +0.2058 — small-magnitude associations, descriptive only. Deterministic manifest ρ_D −0.1296 / ρ_cit +0.2183 (n=10,000) same direction.
- Real failure kept: Agent visualization `8d7d32dc…` renders only caveat/titles in WebKit (`svgs=0`, `interaction_pass=false`) because generated layout gives panels ~19 px height and the drawing guard skips; report's visual claim therefore unsupported — recorded, not patched with question-specific code.
- Honest limits: byte-range sample not random; summary statistics (Spearman/Welch) exist only in report/viz inline data, not as separate `query_result` artifacts; precomputed disruption scope; no causal inference; `BLOCKER-SANDBOX` unchanged.

### REV-S2 summary (agent review only — human state unchanged)

- Old run `94d89f4c-6ee2-4a15-a61e-73a69a78fa5b`: first error = attempt 1 `08:49:11.525Z` `SUM(weight)` in `summary` CTE (derived-table scope), 4 attempts all BinderException, attempt 4 == attempt 2 SQL hash; old harness fed no prior SQL/schema hint/directive; s3/s4 executed after s2 exhaustion; old graph 300 nodes/156 edges all cross-field but `graph.build` used independent SQL; old viz embedded only 30/30 edges (126 silently missing).
- Generic fixes: non-overwriting artifact store, full SQL/LLM-response audit trail, schema-hint + duplicate-SQL skip, dependency blocking with explicit partial report, `__SCIFLOW_DATA__` injection + exact graph/HTML validation (`VIZ_DATA_MISMATCH`).
- Honest result: rerun #1 `af72d0f3…` harness PASS but independent viz audit **FAIL** (same-field Physics edge fabricated); rerun #2 `b94c97fe…` **PASS** (1,532-row s2 query, 58 nodes/52 edges all cross-field, viz exact 58/52, 7/7 artifact hashes).
- Residual gaps: `graph.build` still does not consume the s2 `query_result` artifact (scheduling-level dependency only); subgraph is weight-filtered (52 of 1,492 edges); old SQL texts unrecoverable; `BLOCKER-SANDBOX` unchanged. Human gates R0–R4 remain `HUMAN_REVIEW_PENDING`.

### REV-UX summary (agent review only — human state unchanged)

- Deliverable: `docs/UX_WORKSPACE_REFACTOR.md`; code `b3ea506`.
- A: real session `b8a302ca…` generated three visualizations in one chat (bar `f6dcde8d`, force network `a960fecf`, HEB `abe10d59`) and each was reopened from its chat card; screenshots `A_run1..3.png`, `A_chat_1..3.png`.
- B: history click restored `/artifacts/f6dcde8d…?view=fit` with `llm.call_started` 134→134 and `run.submitted` 18→18.
- C: page refresh and backend restart restored runs, gallery, selected artifact and verified hashes.
- D: explicit `Continue from this result` → follow-up `4ade0008…` PASS; `parent_run_id=2c372e07…`, `prior_artifact_ids=[a960fecf…]`, `request`/`plan` parent links and replay chain `0fdd9d8a → 83c39aa1` verified.
- E: genuine failure `e7adda3e…` (PARTIAL, no viz, `s3` failed / `s4` blocked); 19 saved visualizations preserved; UI reports failure explicitly and hides Continue/Open for that run.
- F: interaction verification `pass` for all three chart types; no horizontal overflow at 1440/1280/960; `pytest tests` 25 passed (API + security suite included).
- Honest limits: run 1 PARTIAL = evaluator `revise` (uncertainty), run 5 was an honest proxy PASS, run 6 still records `MISSING_ROWS` (new `CAPABILITY_TOOL_MISMATCH` added afterwards); fit shim scales very tall charts small; follow-up data-parent attribution (`83c39aa1`) vs current-run query (`805e696c`) not auto-verified; `BLOCKER-SANDBOX` unchanged.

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
