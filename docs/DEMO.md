# Demo video scripts (≤5 min per project)

> **Status: recorded locally — `RECORDED_LOCAL`** (2026-12-25 local / 2026-12-24T17:52Z manifest). Both demo videos were rendered from the **real running application** (local backend at `http://127.0.0.1:8765`, real WebKit pages, real DOM interaction events) plus local HTML summary slides, and written to `docs/demo/` (the `.mp4` files are local and gitignored via `*.mp4` in `.gitignore`; the recorder scripts, manifest and extracted stills are tracked in Git):
>
> | Video | Duration | Size | SHA256 | Spec |
> |---|---|---|---|---|
> | `docs/demo/project1_demo.mp4` (Project 1) | 3:37.7 (217.68 s) | 20,679,821 B | `588a0b1766dd94c009709d98040ed34ec6a61199b350c7fd0df21f0dccf7ed0b` | 1280×720, 10 fps, H.264 + AAC mono 22.05 kHz |
> | `docs/demo/project2_demo.mp4` (Project 2) | 3:00.4 (180.40 s) | 18,255,728 B | `3aa1def108b2bc8e425d552ab2d58768a09c7845f576efbc6c8407af401259b4` | 1280×720, 10 fps, H.264 + AAC mono 22.05 kHz |
>
> **How it was recorded:** no screen/window-capture API was available here, so a local Swift recorder (`scripts/record_demo.swift`, orchestrated by `scripts/build_demo_videos.py`) opens each real page (`http://127.0.0.1:8765/...` on the live local backend, or a local HTML slide) in a real `WKWebView` inside a real `NSWindow`, takes snapshots at 10 fps, composites a 72 px caption band (scene title + live caption + elapsed clock), encodes H.264 with `AVAssetWriter`, and muxes English narration generated with macOS `say -v Samantha -r 176` — **synthetic TTS, not a human recording** — aligned to each scene. Hover tooltips, click-to-pin/filter, cross-session history, Evidence/Lineage tabs and reload are real JS events dispatched into the live page. No case-specific workflow was added; the pages shown are the saved runs/artifacts listed in the scripts below. Captions are burned in so the videos are understandable even muted.
>
> **Verification artifacts:** per-scene stills extracted from the final MP4s via `AVAssetImageGenerator` in `docs/demo/frames/` (8 for Project 1, 6 for Project 2), and `docs/demo/recording_manifest.json` (per-scene start/end, planned vs actual duration, narration text, dispatched actions, source URL/HTML, video bytes + SHA256). Rendered audio track checked by decoding the final MP4 with `afconvert`/`afinfo` (non-silent RMS per scene). `.venv/bin/python -m pytest tests -q` → 34 passed (unchanged; recorder is not part of the runtime path).
>
> **Honest limitations:** narration is synthetic TTS; frames are 10 fps WebKit snapshots rather than a 30/60 fps OS screen capture; the videos are **local files only — no upload, no hosted link, no email**; human review gates remain `HUMAN_REVIEW_PENDING`. The scripts below remain the canonical walkthrough and the recorded videos follow them; exact recorded timings are in the manifest scene table.
>
> **Re-record (optional):** with the backend running on 127.0.0.1:8765, run `.venv/bin/python scripts/build_demo_videos.py --project all` (macOS, Xcode CLT `swiftc`, `say`, `afconvert`; no ffmpeg required). This regenerates the gitignored MP4s in `docs/demo/` together with the tracked manifest and stills.

Before recording (local-only setup):

```bash
# terminal 1 — local backend (loopback only, no auth; do not expose)
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
curl -s http://127.0.0.1:8765/health
# browser: http://127.0.0.1:8765
```

The backend loads persisted runs from `.sciflow/runtime/artifacts/` and `.sciflow/runtime/sessions/`; no new LLM calls happen when browsing saved history. If you prefer a fresh recording of a prompt, use the composer with the same question (the planning/SQL/HTML are generated at run time; no prompt is hardcoded).

## Project 1 — Agentic data-science workflow and interactive web UI (target 4:30)

| Time | On-screen action | Verified evidence to show / say |
|---|---|---|
| 0:00–0:25 | Show `docs/design/project1_architecture.png` (editable source `.svg`, PDF `.pdf`) and `README.md`. | LLM Planner → capability DAG → per-role LLM calls (data / analysis / visualization / evaluator / reporter) → bounded tools → hash-chained artifacts; no case-specific workflow. |
| 0:25–0:55 | Open the chat workspace: `http://127.0.0.1:8765/?session=b8a302ca-9485-4b60-a67e-1b018573cf66`. Show conversation bubbles, report panel, visualization stage, history count, session selector. | Real WebKit/WKWebView acceptance A–F: `docs/UX_WORKSPACE_REFACTOR.md`, `artifacts/evidence/ux/acceptance_evidence.json`, screenshots `artifacts/evidence/ux/A_chat_1..3.png`. Session `b8a302ca…` holds 3 consecutive real visualizations from chat. |
| 0:55–1:40 | Show **standard statistical chart** Q1: open saved history card / artifact `1600dbe7…` (or the Q1 bar chart in the F evidence). Hover a bar, click legend/filter. | Real run `59f5200a…` PASS, complete OpenAlex `publication_year_totals` (2,536→5,423 total works; 2,046→4,218 articles), exact labels, hover tooltip, `interaction_pass=true` (`artifacts/evidence/rev003/q1_interaction.json`, `q1_trend.png`, `docs/REV003_THREE_VIZ.md`). |
| 1:40–2:20 | Show **network visualization** Q2 then **advanced network layout** Q3. Compare force layout vs hierarchical edge bundling; hover/click/drag a node, show field colours and bundled paths. | Q2 run `e34daa9b…` PASS, viz `0bb1d412…` 150 nodes / 449 edges from real `coauthor_edges` (`artifacts/evidence/rev003/q2_force.png`, `q2_interaction.json`). Q3 run `3b669759…` PASS, viz `324a72da…` reuses the exact Q2 graph + 158 `root → field → author` hierarchy links and draws bundled paths (`q3_heb_v3.png`, `q3_v3_interaction.json`). Earlier blank/degenerate attempts were retained as history and fixed generically (`GRAPH_TRUNCATION_DROPPED_EDGES`). |
| 2:20–3:00 | Show **multi-turn lineage** in the Final Delivery UI: open `http://127.0.0.1:8765/?session=rev005-6aa173b7&run=7a184de3-2126-4995-965d-b978c7f94790&artifact=c046cc25-ea4a-4797-8526-8a56c9f4494f`. Point to the lineage note, then show the follow-up run `9b8b03f9-3296-473f-92b3-9a01ff623374` with new chart `ae20e1d7-85ef-43a1-b90d-a6cd38f34f17`; mention click "Continue from this result". | Base `7a184de3…` PASS; explicit visualization follow-up `9b8b03f9…` PASS/evaluator pass, `parent_run_id=7a184de3…`, `prior_artifact_ids=[c046cc25…]`, new plan `dataset_query → viz_publish`, new chart 287,711 B hash-verified, iframe 874×500 (`artifacts/evidence/ux/final/final_E_multiturn_viz.png`, `final_ui_verification_evidence.json`). Text-only follow-up `e81c7f66…` is honestly `PARTIAL` (known harness limitation: evaluator runs before Reporter and plan `report` steps are skipped; shown in `final_D_multiturn.png`). |
| 3:00–3:35 | Show **history + refresh recovery**: click another saved gallery card (e.g. `f6dcde8d…` in session `b8a302ca…`) and back; press browser refresh (or load the copied URL in a fresh window). Show Evidence/Trace tabs (`trace-summary`, per-run event trace, artifacts). | Gallery open restored chart with **zero** new LLM calls / runs / tools (ledger counts unchanged in `final_ui_verification_evidence.json`); refresh restores runs, chat, selected artifact, hash-verified iframe (`final_A_chat_restore.png`, `final_B_history_artifact.png`, `final_C_after_refresh.png`, `final_F_after_multiturn_refresh.png`). |
| 3:35–4:15 | Show **generality + safety**: run the held-out question "Show a heatmap of top research fields by publication year for ECNU" (or show its saved evidence) and show the security audit summary. | Held-out heatmap run `8c4e853a…` PASS + follow-up `8119958e…` PASS (`docs/REV004_GENERALITY_FOLLOWUP.md`, `artifacts/evidence/rev004/heatmap*.png`). REV-006 audit 13/13 checks, 0 `eval/exec/subprocess/pickle` in agent runtime, SQL read-only guard + DuckDB lockdown (external access disabled, config locked, path-literal rejection), HTML/CSP `sandbox="allow-scripts"` iframe (`docs/REV006_CODE_SECURITY_AUDIT.md`). `code.execute_untrusted` remains fail-closed `SANDBOX_UNAVAILABLE`. |
| 4:15–4:30 | Close honestly with limitations: local-only video, public GitHub repos (code/docs/manifest only; no video upload), `BLOCKER-SANDBOX`, human review pending. | R0–R4 / REV-* `HUMAN_REVIEW_PENDING` (`docs/REVIEW.md`); demo video recorded locally at `docs/demo/project1_demo.mp4` (synthetic TTS narration, no hosted link); repositories <https://github.com/Maydayahah/AgentForScience> (monorepo) and <https://github.com/Maydayahah/AgentForReproduction> (Project 2 standalone). |

## Project 2 — Agent-driven reproduction of Wu, Wang & Evans (Nature 2019) (target 3:50)

| Time | On-screen action | Verified evidence to show / say |
|---|---|---|
| 0:00–0:30 | Show the paper question (`projects/reproduction/prompts/research_question.md`) and `docs/design/project2_reproduction.png` (`.svg` / `.pdf`). | Target: Wu, Wang & Evans, *Large teams develop and small teams disrupt science and technology*, Nature 566, 378–382 (2019). Reproduction is a **partial independent replication**, not an exact recomputation. |
| 0:30–1:25 | Open the Final Agent run in the UI: `http://127.0.0.1:8765/?session=rev005-6aa173b7&run=7a184de3-2126-4995-965d-b978c7f94790&artifact=c046cc25-ea4a-4797-8526-8a56c9f4494f`. Show `PASS / evaluator: pass`, report text, 4-panel interactive chart (`c046cc25…`, 300,429 B); hover a bar/line to show exact values; resize. | Real DeepSeek `deepseek-flash` run `7a184de3-2126-4995-965d-b978c7f94790` PASS, `planner-v6` / `roles-v9`, 6-step plan, 9 LLM calls, 3 query artifacts (`944df7a3…` 20 rows, `e63b6494…` 28 rows, `033dfd47…` 16 rows), viz parents = all 3 queries; WebKit `interaction_pass=true` (`artifacts/evidence/rev005_repro_viz_v4_interaction.json/.png`). Evidence: `artifacts/evidence/rev005_agent_reproduction_evidence.json`. |
| 1:25–2:15 | Show the results and independent verification. Optionally run `scripts/rev005_report_consistency.py` (read-only recomputation from the Parquet) and open `artifacts/evidence/rev005_report_query_consistency.json`. | n = 70,303 (1876–2022); small m≤3 n = 39,317 vs large m>3 n = 30,986; mean disruption 0.00407 vs −0.00075 (gap +0.00482); mean citations 26.51 vs 30.73 (gap −4.22); standard tie-corrected Spearman ρ(Team_Size, Disruption) = −0.120, ρ(Team_Size, Citation_Count) = +0.144; 104/104 inline viz numbers traceable, 9/9 required claims match independent pandas/scipy recomputation, 0 causal-language hits. Full report: `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`. |
| 2:15–2:55 | Show the **deterministic baseline** report and figures: `projects/reproduction/output/report.docx` (193,973 B, 2 embedded figures in `output/figures/`), and `docs/PAPER_REPRODUCTION.md`. Explain the strict distinction. | `report.docx` is generated by fixed-SQL `projects/reproduction/cli/reproduce.py` (baseline: Spearman −0.1296 / +0.2183, Welch p=0.00615, n=10,000 deterministic sample; its recorded P08 LLM harness status `PARTIAL` belongs to old run `ed3f6cc3…`, not the final Agent PASS). Agent final run uses live planning/SQL/HTML and is reported in Markdown + evidence JSON; no cached numbers are reused. |
| 2:55–3:30 | Show retained failed/rejected runs and limitations; close with `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md` limitations. | Earlier runs retained: non-rendering viz `d1b3a5cd…`, revise runs `233ab764…` / `6230a9f0…`, Binder FAIL `12f31119…`, Pearson mislabel `73cf16f1…`, fabricated arrays `3c93b226…`, derived literals `b9fe2e5f…`, truncated JSON `b1647f95…`. Limitations: `Disruption` is precomputed (not recomputed from citation neighborhoods), byte-range sample (not uniform random), 1954–2014 subset n=49,303, no causal inference, no controls, `BLOCKER-SANDBOX`, human review pending. |
| 3:30–3:50 | State status honestly: Agent run PASS (agent-verified, human review pending), replication verdict **PARTIAL independent replication**. | `docs/PAPER_REPRODUCTION.md` verdict; `docs/REVIEW.md` human gates `HUMAN_REVIEW_PENDING`; demo video recorded locally at `docs/demo/project2_demo.mp4` (synthetic TTS narration, no hosted link). |

## Recording checklist (re-record / upload — optional, after human review)

Recorded locally on 2026-12-25 (see top of this file). To re-record from scratch:

```bash
# terminal 1 — backend (loopback only; unauthenticated, do not expose)
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
curl -s http://127.0.0.1:8765/health   # status ok, llm_configured true, sandbox_mode fail_closed
# terminal 2 — render both projects (macOS + swiftc + say/afconvert; no ffmpeg, no network fetch)
.venv/bin/python scripts/build_demo_videos.py --project all
# outputs: docs/demo/project{1,2}_demo.mp4, docs/demo/frames/*.png, docs/demo/recording_manifest.json
```

- [x] Backend started with the command above; `/health` shows `status: ok`, `llm_configured: true`, `sandbox_mode: fail_closed`, `arbitrary_code_execution_enabled: false`.
- [x] Project 1 ≤ 5 min (3:37.7) and Project 2 ≤ 5 min (3:00.4); live system running and key interactions shown (hover/click/filter in charts, history restore, refresh recovery).
- [x] Voice-over states that the three visualization cases are demonstration cases and no case-specific workflow exists; Project 2 replication verdict stated honestly (`PARTIAL independent replication`). Narration is synthetic TTS, not a human recording.
- [x] `.env` and API keys never shown; the UI and event log redact secrets.
- [ ] Upload the videos to a host of your choice only after explicit authorization; no hosted video link exists yet in this repository. Project 2 code/docs are also published in its standalone repository <https://github.com/Maydayahah/AgentForReproduction> (no MP4s there either).
