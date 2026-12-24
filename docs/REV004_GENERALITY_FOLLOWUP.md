# REV-004 — Generality and multi-turn interaction

Status: **PASS** (heatmap question and natural-language follow-up both completed; lineage and a real visualization modification verified). Human review: `HUMAN_REVIEW_PENDING`.

- **Frozen implementation:** runs were made against commit `8bdeb13583ba36959e887d58cf434b9f139343b0` (code `efb7962`); no application code was changed between the heatmap request and its follow-up. (Only the standalone interaction-verification script was widened afterwards to recognise `.cell` marks and inline-styled tooltips; this does not affect app behaviour or artifact bytes.)
- **Session:** `8ec12a2d-008e-431c-a991-6079a955243a`, real WebKit WKWebView, real backend, real DeepSeek `deepseek-flash` (all LLM calls in the event ledger).
- **Evidence:** `artifacts/evidence/rev004_generality_followup_evidence.json`, screenshots and interaction JSONs under `artifacts/evidence/rev004/`.

## Turn 1 — new question (not in REV-003): fields × year heatmap

Prompt: **"Generate an interactive heatmap of research fields by publication year for ECNU (2015–2022), showing how many sampled works in each field fall in each year."**

- Run `8c4e853a-d648-4f9f-8afd-3bf0b9782f66` — **PASS**, evaluator `pass`.
- Dynamic plan: `s1_inspect` → `s2_query_matrix` (dataset_query) → `s3_publish_heatmap` (viz_publish) → `s4_verify` (artifact_inspect).
- Query returned 120 rows (15 fields × 8 years) with columns `field_name, publication_year, sampled_work_count, field_total, year_total`; subtitle states counts are from the stratified 120/year sample, not real annual output (REV-002 semantics respected).
- Visualization `4d5464f4-1aac-4999-a8a8-ea1cb2e6a2b9` (304 KB, d3@7.9.0): sequential Blues heatmap with legend, marginal totals, hover tooltip (`Organic chemistry / Year: 2015 / Sampled works: 22 / Field total: 205 · Year total: 120`), click-to-highlight row/column; WebKit interaction `true` (hover on `rect.cell`, tooltip text and DOM state change captured). Screenshot `heatmap.png`.
- Note: showing all fields in one view makes row labels dense; exact values are available on hover. Kept as-is.

## Turn 2 — explicit natural-language follow-up

The user clicked the heatmap result card and **"Continue from this result"**, then sent: **"Update this heatmap to show only the top 8 research fields by total sampled works, and keep exact hover details for each cell."**

- Run `8119958e-eaca-4702-9d8d-6871ef845291` — **PASS**, evaluator `pass`.
- Lineage: `parent_run_id = 8c4e853a-d648-4f9f-8afd-3bf0b9782f66`; `prior_artifact_ids = [4d5464f4-1aac-4999-a8a8-ea1cb2e6a2b9]`; request artifact `43acd3ab…` and plan artifact `8a34721a…` both have parent `4d5464f4…`; plan metadata `used_prior_artifacts=true`; UI shows "continued from run 8c4e853a · prior artifact 4d5464f4".
- Dynamic plan (recomputed, not replayed): `s1_rank_fields` (dataset_query) → `s2_rebuild_heatmap` (viz_publish) → `s3_verify_artifact` (artifact_inspect).
- Data reuse: the follow-up ran a new SQL that ranks fields by sampled works (top 8: Chemistry 343, Biology 313, Computer science 308, Physics 284, Materials science 222, Organic chemistry 205, Engineering 193, Mathematics 187) and returns 80 rows (8 field totals + 8×8 cells); the year total is labelled "top-8 fields".
- **Actual visualization modification:** a new artifact `c0eea4cf-b33b-4eeb-9a44-55c6693cf7ed` (291 KB, parent = new query_result `bc024aa3…`) with title "Top 8 Research Fields by Sampled Works, 2015–2022"; 8 rows × 8 years with numeric labels, distinct from `4d5464f4…` (which remains unchanged and hash-verified in history). Interaction `true`, tooltip `Chemistry / Year: 2015 / Sampled works: 40 / Field total: 343 / Year total (top-8 fields): 253`. Screenshot `heatmap_followup.png`.

## Honest limits

- Evaluators returned `pass` but stated they did not inspect the ~290–300 KB HTML byte-by-byte; independent WebKit interaction runs and the query-result row counts corroborate the rendered content.
- The revised artifact's parent chain is `query_result bc024aa3… → viz c0eea4cf…`; the prior visualization `4d5464f4…` is recorded as parent of the follow-up request and plan, not as data parent of the new visualization (same pattern noted in P15).
- Only heatmap rows above were changed; follow-up edits rely on the model interpreting the natural-language request (general behaviour, no hardcoded edit path).
