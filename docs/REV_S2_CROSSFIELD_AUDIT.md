# REV-S2 Cross-Field Failure Diagnosis & Correction

> Real evidence only. Human review remains `HUMAN_REVIEW_PENDING`; agent verification is not human approval.
> Code/test/evidence commit: `4a4fa1da0dcac97189532211bcb7a65ccf55de21`.

## 0. Runs under review

| Role | Run ID | Status | Notes |
|---|---|---|---|
| Original failing run | `94d89f4c-6ee2-4a15-a61e-73a69a78fa5b` | PARTIAL (`BinderException`) | s2 failed after 4 attempts; s3/s4 still executed |
| Rerun #1 (after core fixes, before viz data validation) | `af72d0f3-79a9-48c4-80f6-f606e1a99c46` | PASS (harness) / **FAIL (independent viz audit)** | SQL + graph correct; viz HTML embedded altered data (1 same-field edge) |
| Rerun #2 (after viz data-integrity guard) | `b94c97fe-5a8d-4798-9ea9-df31d019d49b` | **PASS** (harness + independent audit) | All 52 graph edges / 58 nodes embedded exactly; 0 same-field violations |

Request (identical in all runs):

> Keep the same analysis, but only show collaborations between researchers from different research fields. Highlight the cross-field connections.

Evidence files:

- `artifacts/evidence/rev_s2_crossfield_failure_audit.json` (old run forensics)
- `artifacts/evidence/rev_s2_rerun_evidence.json`, `rev_s2_rerun_audit.json` (rerun #1)
- `artifacts/evidence/rev_s2_rerun_v2_evidence.json`, `rev_s2_rerun_v2_audit.json` (rerun #2)
- Raw runtime traces: `.sciflow/runtime/build-events.jsonl`, `.sciflow/runtime/artifacts/<run_id>/`

## 1. Original failure (94d89f4c): four attempts, first actual error

### 1.1 Four real attempts (what was persisted)

| Attempt | Timestamp (UTC) | Tool | `args_sha256` | Error |
|---|---|---|---|---|
| 1 | 08:49:11.505Z | `dataset.query_sql` | `b39eec98d8dbfdef63d431929f2715ccad611b31c12b37d692df25c0bf5f0332` | BinderException |
| 2 | 08:49:14.926Z | `dataset.query_sql` | `28c651f3d97d0034a004299778e64c7cf8b7e829798aad9c96ed41a24ac63f34` | BinderException |
| 3 | 08:49:17.864Z | `dataset.query_sql` | `313fd1c23b5368c2308f08517a7036e8b0e9a61ae8938b6768167e32a051588c` | BinderException |
| 4 | 08:49:20.991Z | `dataset.query_sql` | `28c651f3d97d0034a004299778e64c7cf8b7e829798aad9c96ed41a24ac63f34` (**identical to attempt 2**) | BinderException |

**Auditability gap in the old run:** the old harness logged only `args_sha256`, not the SQL text, and did not persist LLM responses. Therefore the full text of the four old SQL statements cannot be extracted post-hoc from the ledger — only hashes, token usage and DuckDB's error snippet exist. This gap is now fixed (see §2).

LLM revision evidence (still persisted): Data Agent calls for s2 used `prompt_tokens=3731` with `cached_tokens=3584` on **attempts 2, 3 and 4** — identical prompt size/cache hits, confirming the prompt was effectively unchanged after the first retry; attempt 4 reproduced attempt 2's exact SQL hash.

### 1.2 Full redacted BinderException (all four attempts identical)

```
Binder Error: Referenced column "weight" not found in FROM clause!
Candidate bindings: "author_id"

LINE 1: ...), summary AS (SELECT COUNT(*) AS total_cross_field_edges, SUM(weight) AS total_weight, COUNT(DISTINCT author_id) AS disti...
                                                                          ^^^^^^
```

### 1.3 Real database schema (independent DuckDB check)

| Table | Rows | Columns |
|---|---|---|
| `coauthor_edges` | 18,392 | `author_a`, `author_b`, **`weight`**, `years` |
| `author_stats` | 4,360 | `author_id`, `author_name`, `publication_count`, `primary_field` |
| `field_stats` | 18 | `field_name`, `author_count`, `publication_count` |
| `works` | 960 | `work_id`, `openalex_id`, `doi`, `title`, `publication_year`, `publication_date`, `doc_type`, `cited_by_count`, `primary_source` |
| `work_authors` | 5,393 | `work_id`, `author_id`, `author_name`, `author_position`, `is_corresponding` |
| `work_concepts` | 15,081 | `work_id`, `concept_id`, `concept_name`, `score`, `level` |
| `work_institutions` | 7,746 | `work_id`, `author_id`, `institution_id`, `institution_name`, `country_code`, `ror` |
| `author_primary_field` | 4,360 | `author_id`, `concept_id`, `field_name`, `total_score` |
| `work_references` | 42,674 | `work_id`, `ref_openalex_id` |

**First actual error:** attempt 1 at `08:49:11.525Z`, inside `dataset.query_sql`, at `SUM(weight)` of the `summary` CTE. `weight` **does exist** in `coauthor_edges`; DuckDB reports `Candidate bindings: "author_id"` because the `summary` CTE's `FROM` clause only exposed `author_id`. So the first error was a Data-Agent SQL composition mistake (derived table scope), not a catalog/schema mismatch.

**Additional bug found:** `dataset.inspect_schema` reused `run_id/schema_ecnu.json` on every call; the s1 call with `table=author_stats` overwrote the full 4,972-byte schema with 321 bytes. Manifest artifact `08bbb0c6…` then failed hash verification (declared 4,972 B, actual 321 B). Same root pattern as artifact overwrites in general.

## 2. What the old harness fed back to the Data Agent

Old `core/harness/engine.py` passed only `context["last_error"] = "<error_code>: <error_message>"` after a failure; `ToolRunner` truncated tool exceptions to 400 chars.

- Previous SQL text: **not passed** (not saved either).
- Attempt history: **not passed**.
- Available columns: `compact_schema` was present in context, but no error-specific schema hint or candidate-binding mapping was provided.
- Revision directive: none ("must change"); identical prompt produced repeated failure.
- Duplicate detection: none; attempt 4 re-executed the exact attempt-2 SQL.
- After `step.exhausted`, the loop continued to subsequent steps regardless of dependencies.

## 3. Dependency handling in the old run and graph data provenance

Plan (LLM-generated):

- `s1_schema` (no deps) → `s2_crossfield_query` (deps `s1_schema`) → `s3_graph_build` (deps `s2_crossfield_query`) → `s4_viz_publish` (deps `s3_graph_build`) → `s5_report` (deps `s2_crossfield_query`, `s4_viz_publish`).

Observed old run: `s2` exhausted 4 attempts, yet `s3` and `s4` ran and were recorded as `completed_steps`, `s5` never ran, final status `PARTIAL`.

**What `graph.build` actually used:** the old `graph.build` tool executes caller-supplied `node_sql` / `edge_sql` directly against DuckDB; it has no input-artifact parameter. In the old run, `s2` produced no artifact, so `analysis_agent` issued independent SQL; graph artifact `9275c230…` has `parent_artifact_ids: []`. Old graph object: 300 nodes, 156 edges, 0 hierarchy. Its exact SQL was not persisted in the old run (only event `args_sha256`).

Independent DB validation of old graph artifact:

- 156 / 156 edges connect authors with **different** `primary_field` (`same_field=0`, `missing_author=0`), node groups match `author_stats` (`mismatch=0`).
- Graph edges are a strict subset of the 1,492 true cross-field edges (weight-based / node-cap selection; 1,336 omitted).
- So downstream graph data was *semantically valid* but was produced after an unrecovered prerequisite failure and without declared lineage to s2.

Old final chart (`432b9512…`, 294,712 B) independent check:

- Embedded data parsed from HTML: **30 nodes / 30 edges** (not the 300 / 156 claimed in its own metadata explanation).
- 30 / 30 embedded edges are valid cross-field edges and a subset of graph artifact edges (`same_field=0`, `missing_author=0`).
- **126 of 156 graph edges are missing from the chart silently** — a data-fidelity defect the old evaluator could not verify.
- Old run report text was misleadingly hardcoded as `"Deterministic summary: LLM roles blocked or unavailable..."` even though a real LLM was configured.

## 4. Generic fixes implemented (`4a4fa1d`)

No case-specific SQL or query-to-chart branches were added.

1. **Artifact integrity** (`core/observability/artifacts.py`, `core/tools/catalog.py`): `ArtifactStore.put` never overwrites an existing path (auto-suffixes with content hash instead); schema artifacts use content/scope-nonced filenames. Old hash mismatches become impossible.
2. **Full audit trail** (`core/tools/catalog.py`, `core/harness/roles.py`): tool events record redacted `args_preview` including complete SQL for `query_sql`, `graph.build` (node/edge/hierarchy SQL) and viz metadata/content hash; tool error messages keep up to 4,000 chars; every role LLM response is persisted as a redacted `llm_response` artifact with usage.
3. **Error-driven revision feedback** (`core/harness/engine.py`):
   - `retry_feedback` carries `previous_attempts` (attempt, tool, SQL, error code/message, rationale), `last_error`, `must_change_query` and `rule`;
   - `build_schema_hint()` extracts the tables referenced in the failed SQL, returns their exact columns/row counts, plus DuckDB `Candidate bindings`, for any SQL binder/catalog/parser error;
   - normalized-SQL duplicate detection (`step.duplicate_failure`, `DUPLICATE_FAILED_QUERY`) skips execution of an identical retry and returns actionable feedback instead of burning another real query.
4. **Dependency-aware execution** (`core/harness/engine.py`, `core/harness/state.py`):
   - exhausted steps enter `failed_steps`;
   - any step whose declared dependency is failed/blocked is **not executed**: it is recorded in `blocked_steps`, emits `step.blocked_by_dependency` (`DEPENDENCY_FAILED`), and produces no LLM/tool call;
   - independent steps still execute (unit-tested);
   - `state.report` for failed/blocked runs is an explicit partial-result summary listing failed, blocked and completed steps and the first error;
   - deterministic criteria now require all executable plan steps to complete; evaluator receives `failed_steps` / `blocked_steps`.
5. **Visualization data fidelity** (`core/tools/catalog.py`, `core/harness/roles.py`):
   - `viz.publish` supports `__SCIFLOW_DATA__` as a JS expression; it is replaced deterministically with the referenced `graph_data` artifact's exact `{nodes, edges, hierarchy}` JSON;
   - `validate_html_against_graph()` parses inline node/edge object literals and requires exact equality with the referenced graph artifact (node ids/labels/groups, edge endpoints/weights); otherwise fails with `VIZ_DATA_MISMATCH`, listing missing/extra/altered items, so the agent receives concrete revision feedback;
   - metadata records `injected_graph_artifact_id`, `validated_graph_artifact_id`, `embedded_nodes`, `embedded_edges`.

## 5. Real reruns of the same request

### Rerun #1 — `af72d0f3…` (before viz validation)

- All 4 plan steps PASS on first attempt; evaluator `pass`. s2 SQL included two endpoint joins and `sa.primary_field <> sb.primary_field`; returned 1,563 rows (1,492 edges + 71 field pairs).
- Graph: 58 nodes / 52 edges, all cross-field (0 violations), subset of 1,492 (weight ≥ 2, top-300 cap).
- **Independent viz audit FAIL:** HTML inline data had 51 nodes / 38 edges; 5 node labels/groups altered; 15 graph edges missing; **1 same-field edge fabricated** (`A5042057503`–`A5070178395`, both `Physics`). Harness evaluator could not inspect inline data and passed it. Retained as historical failure in `rev_s2_rerun_audit.json`.

### Rerun #2 — `b94c97fe…` (after viz validation enabled)

- Real API call through live backend (`scripts/rev_s2_rerun.py`); all 4 steps PASS on first attempt; evaluator `pass`.
- s2 SQL: joins `coauthor_edges` with `author_stats` twice, filters `sa.primary_field <> sb.primary_field`, unions edge rows with field-pair aggregates; returned **1,532 rows** (1,492 edges + 40 field pairs).
- Graph (`0661b50b…`): **58 nodes / 52 edges**, edges all cross-field (0 same-field, 0 missing authors, node groups match DB), subset of 1,492 true cross-field edges (weight ≥ 2 / node cap, 1,440 omitted).
- Visualization (`bbfe0007…`): `__SCIFLOW_DATA__` injected from `0661b50b…`; independent parse confirms **58 nodes / 52 edges**, **0 missing vs graph**, **0 same-field violations**, weights identical. Metadata: `injected_graph_artifact_id = validated_graph_artifact_id = 0661b50b…`, `embedded_nodes=58`, `embedded_edges=52`.
- All 7 artifacts hash-verify (`request`, two distinct `schema` files, `plan`, `query_result`, `graph_data`, `visualization`); schema files no longer collide.
- Unit tests: `.venv/bin/python -m pytest tests` → **21 passed**.

## 6. Honest residual limitations

- Graph.build still executes its own SQL directly on DuckDB rather than consuming the s2 `query_result` artifact; the plan dependency is enforced at scheduling level, but data lineage from query artifact to graph is not yet bound by an explicit input-artifact parameter. Recorded as remaining gap.
- Rerun #2 uses a readability-filtered subgraph (weight ≥ 2 / node cap): 52 of 1,492 cross-field edges, not the full cross-field network.
- Old run's raw SQL texts for attempts 1–4 are unrecoverable (hashes only); all new runs record complete SQL in event `args_preview`.
- `VIZ_DATA_MISMATCH` validation relies on recognizable inline `{id,label,group}` / `{source,target,weight}` object literal formats plus the deterministic `__SCIFLOW_DATA__` injection path.
