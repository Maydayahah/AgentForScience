# P15 — Frontend UX Refactor: Conversational Visual Analytics Workspace

- Date (UTC): 2026-12-24
- Code + evidence commit: `b3ea50611a13c59e119ba2a1019f3cd4c08050c7` (`feat(P15): conversational visual analytics workspace with persistent history, trace and fit-view`)
- Scope: presentation + session/gallery APIs only. The multi-agent harness (planner, roles, tools, DuckDB queries, graph algorithms, artifact hash store, CSP/sandbox) is unchanged in behaviour except for the two lineage/validation additions listed below.
- Human review state: `HUMAN_REVIEW_PENDING` (see `docs/REVIEW.md` REV-UX).

## 1. What was rebuilt

| Requirement | Implementation |
|---|---|
| Two-column layout (35–40% chat / 60–65% workspace) | `.workspace{grid-template-columns:minmax(360px,37%) minmax(0,1fr)}`; measured at 1440×900: chat 522 px / viz 876 px. Collapses to one column below 1020 px. |
| Chat stream with user question, agent answer, execution status, clickable result cards | `#messages`: `.msg-user` bubble + `.msg-agent` card (status pill, error box, report with `Show full conclusion`, `.viz-card` per saved artifact, lineage note, action links). Progress lines while RUNNING (`run.started`, `plan.created`, `tool.*`, `step.*`). |
| Single composer for first turn + follow-ups | One `#composer-input` + `#composer-send`. First turn creates a run on the current session; follow-ups reuse `session_id` and send `parent_run_id` / `prior_artifact_ids` only when the user explicitly armed "Continue from this result". |
| Dataset selector + New Session + history | `#dataset` (ecnu / sciscinet), `#new-session`, `#session-select` (persisted titles, run counts), `#reload-sessions`. |
| Large responsive stage, no clipped charts | Stage gets 484–500 px of the 900 px window (previously ~376 px). Header compacted to one line (72 px). Viewer adds `?view=fit` (see §2.3) so oversized generated documents are scaled to the iframe viewport. `ResizeObserver` re-renders the iframe when stage width changes by >16% (or 110 px). |
| Visualization history, never overwritten | `/visualizations` is derived from the append-only artifact manifest; every new run creates new artifact files (`ArtifactStore.put` never overwrites). Gallery cards show title, run status, request, Run ID, Artifact ID, timestamp, hash-verified state. `All saved visualizations` / `This conversation` filter. |
| Click chat card / history → load saved artifact, no LLM call | `open-viz` (chat) and gallery click call `applySelection/applyVizSelection`, which only sets the iframe `src` to `/artifacts/{id}?view=fit`. Verified: `llm.call_started` 134 → 134, `run.submitted` 18 → 18 across three chat-card clicks and one history click. |
| Browse history ≠ continue | Selecting a chart never changes the follow-up context. Only the explicit `Continue from this result` button (or chat action) sets `state.followContext`, which renders `#continue-chip` and switches the composer hint to "Follow-up mode…". `New session` clears it. |
| Persist across refresh/restart | Session index `runtime/sessions/{session_id}.json` (empty sessions included, atomic replace), run states in `runtime/artifacts/{run_id}/state.json`, and the manifest are reloaded at startup; legacy sessions are migrated and back-filled with timestamps. |
| Collapsible Evidence/Trace, one Run per panel | `<details id="evidence-panel">` is closed by default and holds tabs **Events / Artifacts / Generated Code / Report / Lineage** for the selected Run ID only. Chat shows short status/report; full SQL, tool args and event ledger stay in the drawer. |
| One selected Run ID drives everything | `state.selectedRunId / selectedArtifactId` feed header, stage, gallery highlight, trace tabs and `document.body.dataset.*`; the header states `Latest result` vs `Saved history result · not the latest run` vs `Live run in progress`. Failed runs render an explicit failure state (never a previous chart). |
| Security preserved | Artifacts render only inside `<iframe sandbox="allow-scripts">` with the artifact CSP (`default-src 'none'; script-src 'unsafe-inline'; …`) and API CSP header; `/artifacts/{id}` still verifies SHA256 before serving (409 on mismatch); `/static` path confinement unchanged; `code.execute_untrusted` still fail-closed (`BLOCKER-SANDBOX`). |

## 2. Backend / harness changes

### 2.1 Session & gallery APIs (`projects/explorer/backend/app.py`)

- `GET /sessions` now returns `created_utc`, derived `title`, `run_ids`, sorted newest-first.
- `GET /sessions/{id}` returns the full timeline: `runs[]` (each with `visualizations[]`, `parent_run_id`, status, error fields) and a flattened `visualizations[]`.
- `GET /visualizations?session_id=&limit=` lists every saved visualization artifact from the manifest with run status, request, Run ID, Artifact ID, `hash_verified`, lineage parent ids.
- Every visualization item is resolved from the manifest + run state, so a failed or later run can never overwrite or relabel an earlier chart.

### 2.2 Explicit follow-up lineage

- `Harness.run` records `prior_artifact_ids` as `parent_artifact_ids` of the run's `request` artifact.
- `PlannerAgent.plan(..., prior_artifact_ids=...)` records the same ids as parents of the `plan` artifact (`metadata.used_prior_artifacts=true`).
- Verified on real follow-up `4ade0008…`: `parent_run_id=2c372e07…`, `prior_artifact_ids=[a960fecf…]`; `request 16f580f3` and `plan 4c9b22fa` have parent `a960fecf…`; the new visualization `0fdd9d8a…` replays with `hash_chain_ok=true` and lineage `visualization 0fdd9d8a → graph_data 83c39aa1` (the graph built by the prior run).
- `_validate_result` now reports `CAPABILITY_TOOL_MISMATCH` when a `dataset_query` step calls a tool other than `dataset.query_sql` (previously this surfaced as the misleading `MISSING_ROWS: query result lacks row_count`). Unit test `test_dataset_query_step_rejects_non_query_tool`.

### 2.3 Viewer fit mode (`?view=fit`)

- `GET /artifacts/{id}` keeps serving the untouched artifact for direct links (`Open artifact ↗`).
- `GET /artifacts/{id}?view=fit` returns the same HTML with a small inline script appended (`data-sciflow-viewer='fit'`). The hash is verified first; **the file on disk and its manifest hash are never modified** (asserted in `test_session_timeline_gallery_lineage_and_restart`).
- The shim measures the `#sciflow-visual` root against the iframe viewport and applies `translate + scale` only when the document is larger than the pane, re-running on resize/load. Old artifacts whose authors hard-coded 760×440 or 760×760 viewBoxes now display completely; charts generated from now on also follow the new viewport-filling layout rules in the `visualization_agent` prompt (`html,body{height:100%}`, container-sized chart, `ResizeObserver`).

## 3. Acceptance tests (real browser, real LLM, real data)

Driver: `scripts/wk_scenario.swift` (macOS WKWebView, 1440×900 unless stated) against `http://127.0.0.1:8765` with DeepSeek `deepseek-flash` and the real ECNU subset. Aggregated evidence: `artifacts/evidence/ux/acceptance_evidence.json`.

Session: `b8a302ca-9485-4b60-a67e-1b018573cf66` ("Create an interactive bar chart of annual publication pu…", 6 runs).

| Run | Run ID | Request | Result | Visualization artifact |
|---|---|---|---|---|
| 1 | `219aa288-67b9-4e7f-a752-fff15504e521` | annual publication counts bar chart | PARTIAL (evaluator `revise` due to uncertainty, deterministic criteria true) | `f6dcde8d-e3ff-4313-8116-48ec2d5dc9da` — bar chart, 120×8 years |
| 2 | `2c372e07-33a0-4c79-a288-868cffaa64b5` | force-directed co-authorship network | PASS (`evaluator pass`) | `a960fecf-1daf-4822-b217-2e7f51618a5a` — 300 nodes / 327 edges, injected graph `83c39aa1…` |
| 3 | `a028d720-db20-4790-8147-3e462d6bb12d` | hierarchical edge bundling | PASS | `abe10d59-0829-447e-b2dd-127327af2140` — 300 nodes / 344 bundled edges |
| 4 | `4ade0008-fc77-4009-bf50-9e94bd0c6a54` | follow-up from run 2 (top-10 fields by links) | PASS | `0fdd9d8a-f2e0-43e1-bc00-47ea5781d0ed` |
| 5 | `68bd376e-00eb-4281-aa05-2fe2df0c1068` | funding in USD (no such data) | PASS, honest proxy chart ("no USD funding data in dataset") | `2b90ce00-a68a-4210-a9d2-c94704428d79` |
| 6 | `e7adda3e-3fa5-4605-bcd0-479ccac1cea1` | funding in USD, proxy explicitly forbidden | PARTIAL, no visualization (`s3` failed `MISSING_ROWS`, `s4_publish_chart` blocked) | — |

### A. Three visualizations in one conversation, viewed from chat

- Sent three messages through the single composer in one page session (`/tmp/ux_a.json` run); each run produced a visualization card.
- Clicked each chat card in turn: stage iframe became `/artifacts/{id}?view=fit`, header/`document.body.dataset.artifact` matched the run (`A_chat_1.png`, `A_chat_2.png`, `A_chat_3.png`).
- No chart is clipped: bar chart shows years 2015–2022 and axis titles, force network shows all 300 nodes and its footer hint, HEB shows the full ring, legend and footer count.
- Screenshots after each live run: `A_run1.png`, `A_run2.png`, `A_run3.png`.

### B. History restores the artifact without an LLM call

- Clicked the bar-chart card in the **Visualization history** gallery (`B_history_open.png`): iframe `/artifacts/f6dcde8d-…?view=fit`, header `Saved history result · not the latest run`, selected run `219aa288…`.
- Event ledger before/after the whole click sequence: `llm.call_started` 134 → 134, `run.submitted` 18 → 18. No new run, no new LLM call.
- Clicking history did **not** arm follow-up mode (`#continue-chip` stayed hidden until the explicit button was pressed).

### C. Refresh and backend restart restore sessions and artifacts

- Refresh with `?session=b8a302ca…` (`C_after_refresh.png`): all runs, chat cards and gallery restored, newest visualization selected (`2b90ce00…`), `hash_verified=true`.
- Backend killed and restarted (`uvicorn` new process), API re-queried: session `b8a302ca…` with 6 runs, `GET /visualizations?session_id=…` all `hash_verified=true`, `GET /artifacts/abe10d59…?view=fit` → 200; browser reopened (`C_after_restart.png`, captured at 17:42 before the 6th run existed: 3 runs / 3 cards / selected `abe10d59…`).

### D. Explicit follow-up on a historical result

- Opened saved run 2 chart (`2c372e07…` / `a960fecf…`, labelled `Saved history result · not the latest run`), pressed `Continue from this result` (`D_followup_context.png`): chip shows `Continuing from run 2c372e07 · ECNU Co-authorship Network by Research Field`, hint `Follow-up mode: next message records parent_run_id and prior_artifact_ids from this result.`
- Sent follow-up → run `4ade0008-fc77-4009-bf50-9e94bd0c6a54` PASS (`D_after_followup.png`), chat lineage note `continued from run 2c372e07 · prior artifact a960fecf`.
- Server verification (`acceptance_evidence.json → D_followup_lineage`): `parent_run_id=2c372e07…`, `prior_artifact_ids=[a960fecf…]`, `request` and `plan` artifact parents = `[a960fecf…]`, `plan.used_prior_artifacts=true`, plan steps `artifact_inspect → dataset_query → viz_publish`, `/replay/0fdd9d8a…` `hash_chain_ok=true`, `llm_rerun=false`, chain `visualization 0fdd9d8a → graph_data 83c39aa1`.

### E. Failed new task keeps old history and reports the failure

- Run `e7adda3e-3fa5-4605-bcd0-479ccac1cea1` (run 6) is a genuine harness failure: `status=PARTIAL`, `failed_steps=["s3_query_funding_by_year"]`, `blocked_steps={"s4_publish_chart": "dependency failed or blocked: s3_query_funding_by_year"}`, `error_code=MISSING_ROWS`, `visualization_artifact_ids=[]`.
- Browser (`E_failure.png`): header `This request did not complete cleanly` + `PARTIAL`, `Continue from this result` / `Open artifact ↗` hidden for the failed run, stage shows "This request only partially completed … No visualization artifact was produced for this run. Saved results in the history list below are unchanged and keep their original run status." Gallery still lists all 19 saved visualizations; the 5 visualizations of this session keep `hash_verified=true` and their original PASS/PARTIAL labels.
- Note: run 1 (`219aa288…`) is PARTIAL with a chart (evaluator uncertainty), while run 6 is a PARTIAL failure without a chart — the UI distinguishes both cases.

### F. Regression: statistical chart, force network, HEB, API, security

- Chart types: bar chart (run 1), force-directed network (run 2), hierarchical edge bundling (run 3) all generated by the real pipeline and rendered in the workspace (`A_chat_*.png`).
- Interaction in real WebKit (`scripts/verify_visual_interaction.swift`, results `F_bar_interaction.json`, `F_force_interaction.json`, `F_heb_interaction.json`, screenshots `F_*_interaction.png`): `interaction_pass=true`, events dispatched (mouseover/mousemove/mouseenter on bars/nodes; click+change on HEB weight slider), DOM changed, CSP present, no external URLs.
- Responsive: 1280×800 (`F_responsive_1280.png`) and 960×1040 single column (`F_responsive_960.png`); measured `hScroll=false` at all three widths, stage 874×500 / 773×358 / 938×320, `bodyOverflow=auto` only in the narrow layout.
- API and security: `.venv/bin/python -m pytest tests -q` → **25 passed** (`test_api_end_to_end_and_security`, `test_sql_and_html_safety_guards`, `test_redaction_of_secrets_and_tokens`, `test_artifact_store_hash_and_path_confinement`, `test_event_logger_path_confinement`, `test_viz_placeholder_injection_and_data_mismatch_rejection`, plus the new `test_workspace_ux` suite: timeline/gallery/lineage/restart, failed-run retention, 404 session, fit-view shim without mutating the artifact).

## 4. Honest notes and residual gaps

- Run `219aa288…` is PARTIAL because the evaluator returned `revise` with `uncertainty: "visualization artifact (285 KB) was not inspected in full"` and empty revision instructions; the chart itself is valid and hash-verified. Run 5 (`68bd376e…`) was a PASS with an explicit proxy chart, so it is not used as the failure example; run 6 (`e7adda3e…`) is the real failure.
- Run 6's recorded error code is `MISSING_ROWS` because the Data Agent called `dataset.inspect_schema` inside a `dataset_query` step. The new `CAPABILITY_TOOL_MISMATCH` message (commit `b3ea506`) improves this for future runs but was not re-exercised with a seventh live run.
- The fit shim operates on `#sciflow-visual` (or `body`) with CSS transform. Charts far taller than the pane remain fully visible but small in normal layout; use `Expand` (hides chat) or `Open artifact ↗` for full-size reading.
- Follow-up run `4ade0008…` declares the prior graph `83c39aa1…` as its visualization data parent, while its bar values actually come from the run's own `query_result 805e696c…`. The rendered numbers are real query output; the declared data parent reflects the prior network used as context. Cross-run query→visualization attribution is not yet auto-verified.
- `A_run1..3` were captured before the compact-header CSS tweak (stage 484–500 px is identical; header is now single-line, as seen in `A_chat_*`/`C_after_refresh.png`).
- `BLOCKER-SANDBOX` unchanged (no OS sandbox for `code.execute_untrusted`; still fail-closed). Human review gates R0–R4 and REV-UX remain `HUMAN_REVIEW_PENDING`.

## 5. Reproduction

```bash
# backend (loads persisted sessions + new APIs)
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765

# automated suite
.venv/bin/python -m pytest tests -q            # 25 passed

# browser scenario driver (WKWebView)
swift scripts/wk_scenario.swift "http://127.0.0.1:8765/?session=b8a302ca-9485-4b60-a67e-1b018573cf66" \
  /tmp/ux_c_refresh.json /tmp/ux_refresh_res.json 1440 900

# artifact interaction regression
swift scripts/verify_visual_interaction.swift <artifact.html> <out.png> <out.json> <run_id>

# key evidence
cat artifacts/evidence/ux/acceptance_evidence.json
```

## 6. Final Delivery verification (agent verification — human state unchanged)

Re-ran the Web UI checks on the final code (`dfe29d2`, backend restarted with current `planner-v6` / `roles-v9` code on 127.0.0.1:8765) using real WebKit `WKWebView` (`scripts/wk_scenario.swift`, 1440×900), real DeepSeek `deepseek-flash`, and the final SciSciNet session `rev005-6aa173b7` (base run `7a184de3…`, artifact `c046cc25…`). Evidence: `artifacts/evidence/ux/final/final_ui_verification_evidence.json`, scenario JSON/results and screenshots under `artifacts/evidence/ux/final/`.

| Check | Result | Evidence |
|---|---|---|
| A. Chat workspace restore from URL (`?session=…&run=…&artifact=…`): session selector 23 options, 1/1 messages, 4,126-char report, PASS/hash-verified header, iframe `/artifacts/c046cc25…?view=fit` 874×500 `sandbox="allow-scripts"`, history `37 saved · 1 in this conversation` | PASS | `final_A_chat_restore.png`, `scenario_1_results.json` |
| B. Saved history artifact opened from gallery (cross-session `f6dcde8d…` in `b8a302ca…`, then back to `c046cc25…`): session select/URL/messages/viz updated, active card tracked; event ledger unchanged `llm.call_started` 302→302, `run.submitted` 30→30, `tool.execution_started` 238→238; session run counts unchanged (rev005 1, b8a 6) → no LLM call | PASS | `final_B_history_artifact.png`, `scenario_1_results.json` |
| C. Refresh recovery (fresh WKWebView on synced URL): identical session/run/artifact, 1/1 messages, 4,126 report chars, PASS hash-verified iframe 874×500, history state; clicking `Reload chart` recreated the iframe with no LLM call | PASS | `final_C_after_refresh.png`, `scenario_2_results.json` |
| D1. Multi-turn explicit `Continue from this result` with a text-only prompt: chip/hint `Follow-up mode…`, run `e81c7f66…` created with `parent_run_id=7a184de3…`, `prior_artifact_ids=[c046cc25…]`, lineage note shown, 4 LLM calls / 2 tools, UI live-updated to 2 agent messages, chip cleared; evaluator `revise` → **PARTIAL** | PARTIAL (honest) | `final_D_multiturn.png`, `scenario_3_results.json` |
| D2. Multi-turn `Continue from this result` with a visualization follow-up: run `9b8b03f9…` **PASS** / evaluator `pass`, `parent_run_id=7a184de3…`, prior `c046cc25…`, plan `dataset_query`→`viz_publish`, 5 LLM calls / 3 tools (`planner-v6`, `roles-v9`), new viz `ae20e1d7…` (287,711 B, hash verified) rendered in stage (iframe 874×500), lineage note shown, 3 messages, history `38 saved · 2 in this conversation` | PASS | `final_E_multiturn_viz.png`, `scenario_4_results.json` |
| D3. Refresh after multi-turn (fresh WKWebView on synced URL): 3 runs restored PASS/PARTIAL/PASS, 3 user + 3 agent messages, both lineage notes, latest run `9b8b03f9…` selected with `ae20e1d7…` iframe rendered, `hash verified` | PASS | `final_F_after_multiturn_refresh.png`, `scenario_5_results.json` |

**Honest limitation (not fixed in Final Delivery):** the text-only follow-up D1 ends `PARTIAL` (`evaluator revise`). The planner emitted `artifact_inspect` + a `report` step; the harness skips plan `report` steps in the execution loop and only runs its own Reporter after evaluation, so the pre-report evaluator had no new report/extract artifact to assess even though the chat UI displays the reporter summary. The UI labels that run `PARTIAL` with no visualization and preserves all earlier history. Visualization follow-ups (D2) work end-to-end. Other limits: refresh was verified by loading the synced URL in a fresh WKWebView (equivalent to reload); the sandboxed iframe is probed via element attributes and verified visually from snapshots; base artifact interaction was separately verified in `rev005_repro_viz_v4_interaction.json`; local backend remains unauthenticated loopback; `BLOCKER-SANDBOX` unchanged.

```bash
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
swift scripts/wk_scenario.swift "http://127.0.0.1:8765/?session=rev005-6aa173b7&run=7a184de3-2126-4995-965d-b978c7f94790&artifact=c046cc25-ea4a-4797-8526-8a56c9f4494f" \
  artifacts/evidence/ux/final/scenario_1_restore_history.json artifacts/evidence/ux/final/scenario_1_results.json 1440 900
cat artifacts/evidence/ux/final/final_ui_verification_evidence.json
```
