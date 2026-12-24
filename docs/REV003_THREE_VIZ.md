# REV-003 — Three real visualizations end-to-end through the Web UI

Status: **Q1 PASS, Q2 PASS, Q3 PASS** (initial Q3 attempt degenerate and kept; attempt 2 PARTIAL due to evaluator `revise`; attempt 3 in Final Delivery reused the exact prior graph, rendered verified HTML and passed the evaluator). Human review: `HUMAN_REVIEW_PENDING`.

- Browser: real macOS WebKit (`WKWebView`) via `scripts/wk_scenario.swift` at `http://127.0.0.1:8765/?session=7dd707a1-9e9f-4c02-974d-d4943b95cb82`, real backend, real DeepSeek `deepseek-flash` (every LLM call recorded in the event ledger).
- No question-specific workflow was added. Requests were typed into the unified composer; plans, SQL, graph/viz specs and HTML were generated dynamically by the LLM roles.
- Raw evidence: `artifacts/evidence/rev003_three_viz_evidence.json` (requests, plans, tool calls incl. SQL & args previews, artifacts with metadata, reports, evaluator decisions), browser result dumps, screenshots and interaction JSONs under `artifacts/evidence/rev003/`.
- Interaction evidence: `scripts/verify_visual_interaction.swift` loads each published artifact in WebKit, dispatches real mouse/click/input events and captures tooltip/state changes (`interaction_pass=true` for all three final charts).

## Q1 — Annual trend with actual publication counts

Prompt: **"Show the annual publication trend of ECNU between 2015 and 2022 using actual publication counts."**

- Run `59f5200a-da2e-4dd6-936c-2cf5b3ddab77` — **PASS**, evaluator `pass`.
- Dynamic plan: `s1_inspect` (dataset_inspect) → `s2_query` (dataset_query) → `s3_viz` (viz_publish).
- Data choice respects the dataset notes: schema inspection returned the annotated tables, and the Data Agent queried the **complete** table:
  `SELECT publication_year, total_works, journal_articles, retrieved_utc, source FROM publication_year_totals WHERE publication_year BETWEEN 2015 AND 2022 ORDER BY publication_year` → 8 rows: total works 2,536 (2015) → 5,423 (2022); journal articles 2,046 → 4,218. It did **not** use the 120/year sample.
- Visualization `1600dbe7-7da3-41de-ad26-2a3cc07f5a57` (291,234 B HTML, d3@7.9.0, parent = query_result `eeb80dd1…`), title "ECNU Annual Publication Output 2015–2022 — Complete OpenAlex Counts (not sample counts)", two interactive series (all works / journal articles), exact value labels, hover + legend toggle + resize redraw; `interaction_pass=true`; screenshot `q1_trend.png` / `q1_interaction.png`.

## Q2 — Force-directed co-authorship network

Prompt: **"Visualize the co-authorship network using a force-directed layout with interactive node selection."**

- Run `e34daa9b-ece7-42fc-ae86-63747a2e7eb6` — **PASS**, evaluator `pass`.
- Dynamic plan: `s1_inspect` → `s2_profile` (dataset_query, 37-row degree/weight profile) → `s3_build_graph` (graph_build) → `s4_publish_viz` (viz_publish) → `s5_verify` (artifact_inspect).
- Graph `33843e47-09f4-44ef-b0c0-6d6f30c98219`: **150 nodes / 449 edges** (weight ≥ 2, node_sql ordered by connectivity) from `coauthor_edges` joined with `author_stats.primary_field`.
- Visualization `0bb1d412-ada6-494c-b33b-c77985864c43` (329,103 B HTML, d3@7.9.0): data injected via `__SCIFLOW_DATA__` and validated — metadata `embedded_nodes=150`, `embedded_edges=449`, `injected/validated_graph_artifact_id=33843e47…`. Force layout with field colours, hover tooltip, click-to-select node + neighbors, drag, search/filter, reset; `interaction_pass=true`; screenshot `q2_force.png` / `q2_interaction.png`.

## Q3 — Hierarchical edge bundling with hierarchy explanation

Prompt: **"Organize the same collaboration network using hierarchical edge bundling, and explain the hierarchy."**

### Attempt 1 — real failure kept: `0b0de67a-45fb-4057-ab71-daa1fe04cd50` — PARTIAL, evaluator `revise`

- Plan: `s1_inspect` → `s2_hierarchy_graph` (graph_build) → `s3_bundle_viz` (viz_publish) → `s4_explain` (report).
- graph.build attempt 1 failed with a real `ParserException` (syntax error near FROM); attempt 2 succeeded but produced a **degenerate graph: 300 nodes, only 3 edges, 64 hierarchy links** — the generated `node_sql` had no ordering/priority and `max_nodes=300` truncated an ~4,300-author list arbitrarily; almost no edge retained both endpoints.
- Visualization `c4c8962e-d986-49b2-8a4a-baae5ed6ff48` faithfully rendered that 3-edge graph (embedded 300 nodes/3 edges). Evaluator flagged it (`revise`) → run PARTIAL. **This failure is retained in history** and not counted as a success.

### Generic fix prompted by the failure

- `graph.build` now fetches `max_nodes + 1` rows to detect truncation and returns `graph_stats` (`node_rows_returned`, `nodes_truncated`, `candidate_edges`, `edges_kept`, `edges_dropped_by_node_filter`, `hierarchy_rows_dropped`), stored in artifact metadata.
- `Harness._validate_result` (GRAPH_BUILD) rejects `GRAPH_TRUNCATION_DROPPED_EDGES` when node truncation dropped most candidate edges (candidates ≥ 10, kept < max(2, 10 % of candidates)) with actionable revision feedback (order node_sql by connectivity, align edge_sql to the node subset, or bound the node list). Unit test `test_graph_node_truncation_dropping_edges_is_rejected`; full suite **27 passed**. No chart- or question-specific logic was added.

### Attempt 2 (after explicit "Continue from this result" on the Q2 network) — `97a28127-72b2-4a19-b059-d9ad102568b2` — PARTIAL (evaluator `revise`), valid artifact

- `parent_run_id=e34daa9b…`, `prior_artifact_ids=[0bb1d412…]`; request and plan artifacts record the lineage.
- Plan: `s1_inspect_prior` (artifact_inspect prior viz) → `s2_hierarchy` (graph_build) → `s3_bundled_viz` → `s4_explain` (report).
- Graph `9ca747b3-5d03-4430-a018-e9973329d26c`: **150 nodes / 230 edges / 150 hierarchy links** (root "ECNU (sample)" → 15 primary fields → 150 authors; top-150 authors by `publication_count`, edges among them).
- Visualization `cd02f019-5ecb-433f-98ad-c8a566b425f8` (327 KB HTML, d3@7.9.0): `__SCIFLOW_DATA__` injected and validated (`embedded_nodes=150`, `embedded_edges=230`, graph `9ca747b3…`), radial `d3.cluster` layout with `d3.curveBundle.beta(0.85)` bundled links through field hubs, field ring + labels, search, field filter, hover tooltip, click to highlight bundled neighbours and reset; `interaction_pass=true`; screenshot `q3_heb_rerun.png` / `q3_rerun_interaction.png`.
- Hierarchy is explained in the run report and the visible caption: "Hierarchy: root → primary_field → author (leaves on the outer ring); edges are bundled through least common ancestors", plus the sample-scope caveat. The report explicitly attributes edges to shared sampled works.
- **Why PARTIAL:** the evaluator returned `revise` with honest uncertainty — it did not inspect the ~327 KB HTML fully and noted the edge count (230) differs from the earlier Q2 graph (449) because the node selection criterion changed (top-150 by publication count vs. connectivity-ordered 150); it could not confirm the cause without deeper inspection. This is a conservative evaluator outcome, not a visual defect: the artifact is interactive, data-consistent (150/230 exact) and shows the hierarchy. Recorded as PARTIAL, not PASS.

## Honest summary

- Q1: PASS — real complete counts (not sample counts) plotted and labelled; pattern fully solved with the REV-002 data.
- Q2: PASS — real graph build + exact data injection + interactive force layout.
- Q3: first attempt genuinely failed (3-edge graph after arbitrary node cap); after a generic truncation guard and an explicit follow-up run, the HEB artifact is valid and interactive (150 nodes/230 edges, hierarchy explained) but the run remains PARTIAL due to evaluator `revise`. No hardcoded workflow exists for any of the three questions.


## Attempt 3 (Final Delivery) — `3b669759-289d-4885-b208-41ef38b16121` — PASS

Two intermediate reruns before the final fix were honest failures, kept in history:

- `5ec7a4ee-a56d-4211-ad70-7e6c59ce005a` — evaluator PASS but the chart was blank: WebKit raised `TypeError: i.eachAfter is not a function` because the generated code passed a plain object to `d3.cluster()` without `d3.hierarchy(...)`. Screenshot `q3_heb_final.png`, run PASS is **not** accepted as HEB acceptance.
- `80da4fb8-452a-4563-97ac-5d0953066501` — same blank-chart JavaScript error (`d3.cluster()` called on a plain tree object); screenshot `q3_heb_v2.png`, interactions `q3_v2_interaction.json` (`interaction_pass=false`, `svgs=0`).

Generic fixes made from those failures (no case-specific workflow):

- `graph.build`: optional `source_graph_artifact_id` reuses the exact nodes/edges/weights of an existing `graph_data` artifact (refuses silent truncation with `SOURCE_GRAPH_TRUNCATION`; records `reused_source_graph_artifact_id` and parent lineage); optional `hierarchy_mode='group'` derives `root -> group -> node` from node groups; `hierarchy_sql` now keeps all referenced ancestors (root/group rows) so the hierarchy is a closed tree; `Harness._validate_result` rejects `HIERARCHY_DANGLING_PARENT`.
- Roles/planner guidance: reorganize/restyle of an existing graph must reuse `source_graph_artifact_id`; d3 layout functions require `d3.hierarchy(...)`; evaluator checks reuse against prior artifacts and gives concrete `revision_instructions`.
- Real-browser render guard: `scripts/webkit_render_probe.swift` + `core/tools/render_check.py` execute each published HTML in WKWebView after `viz.publish`; `VIZ_RUNTIME_ERROR` (JS exception) / `VIZ_EMPTY_RENDER` are returned as revision feedback instead of silently passing blank charts. Event `viz.render_checked` records probe evidence. Unit test `test_browser_render_check_rejects_js_error_and_accepts_drawn_chart`.
- `verify_visual_interaction.swift`: hover now prefers node marks over link paths and recognizes `#tip`-style tooltips.

Attempt 3 result (run `3b669759-289d-4885-b208-41ef38b16121`, Continue from Q2 result `0bb1d412`):

- Plan: `s1_inspect_prior_graph` (`artifact_inspect` prior graph `33843e47`) → `s2_build_hierarchy_graph` (`graph.build` with `source_graph_artifact_id=33843e47-09f4-44ef-b0c0-6d6f30c98219`, `hierarchy_mode='group'`) → `s3_publish_bundled_viz` → `s4_explain_hierarchy` (report).
- Graph `c16dc3bf-3801-4568-9f93-57f6d524e3a1`: **150 nodes / 449 edges / 158 hierarchy links**, `reused_source_graph_artifact_id=33843e47…`, `nodes_truncated=false`, `edges_dropped_by_node_filter=0`, `hierarchy_rows_dropped=0` — exact reuse of the Q2 network (no recomputation).
- Visualization `324a72da-a89a-43d1-8c8a-d4205ee75c6c` (d3@7.9.0, radial cluster with `curveBundle.beta(0.85)`), `__SCIFLOW_DATA__` injected and validated exact (150 nodes / 449 edges vs graph artifact).
- Real-browser render check: `viz.render_checked` **PASS** — 1 SVG, 599 marks, 0 JS errors. Interaction verification `q3_v3_interaction.json`: `interaction_pass=true`, hover on `circle.node` shows real tooltip text "Ruijuan Qi Field: Materials science Degree: 22 Top co-authors: …"; screenshot `q3_heb_v3.png` / `q3_v3_interaction.png`.
- Evaluator: **pass** (uncertainty notes only that the hierarchy explanation lives in the viz metadata/explanation rather than a separate report artifact; the reporter's run report also explains the hierarchy).
- Report explains hierarchy root → primary_field → author, LCA bundling, sample-scope caveat.
