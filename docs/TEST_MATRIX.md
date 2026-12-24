# Test Matrix

Status values: PASS / FAIL / PARTIAL / BLOCKED / SKIPPED / NOT_RUN.

| ID | Stage | Coverage | Command | Expected | Actual | Status | Evidence |
|---|---|---|---|---|---|---|---|
| T-P00-01 | P00 | Event schema, append-only, UUID/UTC | `.venv/bin/python -m pytest tests/unit` | pass | 6 passed | PASS | `tests/unit/test_observability.py` |
| T-P00-02 | P00 | Secret redaction + no credential leak | same | pass | passed | PASS | `test_redaction_of_secrets_and_tokens`, `test_settings_redacted_summary` |
| T-P00-03 | P00 | Artifact SHA256 verify + path confinement | same | pass | passed | PASS | `test_artifact_store_hash_and_path_confinement`, `test_event_logger_path_confinement` |
| T-P00-04 | P00 | Build event smoke + artifact manifest | `.venv/bin/python scripts/p00_smoke.py` | verified=true | verified=true, artifact `42d6f1ec-a002-4c7c-b94e-23e6f7ce5c29` | PASS | `.sciflow/runtime/build-events.jsonl` |
| T-P00-05 | P00 | Real LLM smoke run | `.venv/bin/python scripts/real_llm_e2e.py` | real LLM call | 13 real DeepSeek calls, 2 PASS runs, `deepseek-flash` | PASS | `artifacts/evidence/real_llm_e2e_evidence.json`, `docs/REAL_LLM_EVIDENCE.md` |
| T-P00-06 | P00 | Isolated arbitrary code execution | — | OS/container sandbox | `sandbox-exec` denied | BLOCKED | ADR-002 |
| T-P01-01 | P01 | OpenAlex ECNU real fetch, schema, counts | `.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120` | 960 works, 8 years | 960 works, 120/year, 2015–2022 | PASS | `artifacts/evidence/p01_openalex_manifest.json` |
| T-P01-02 | P01 | Coauthorship + hierarchy real views | `.venv/bin/python datasets/scripts/build_graph_views.py` | real edges, no orphans | 18,392 edges, 4,360 authors, 18 fields, 0 orphans | PASS | `artifacts/evidence/p01_graph_views.json` |
| T-P01-03 | P01 | SciSciNet v1 precomputed-metric range sample | `.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576` | real rows > 0 | 70,303 rows, 1876–2022 | PASS | `artifacts/evidence/p01_sciscinet_manifest.json` |
| T-P01-04 | P01 | Real-data integrity & SHA256 tests | `.venv/bin/python -m pytest tests` | 8 passed | 8 passed in 5.22s | PASS | `tests/integration/test_real_data.py` |
| T-P02-01 | P02 | Plan schema, invalid deps, cycles | `.venv/bin/python -m pytest tests` | pass | 13 passed | PASS | `tests/unit/test_harness.py` |
| T-P02-02 | P02 | SQL/HTML guards, fail-closed code tool | same | pass | pass | PASS | `test_sql_and_html_safety_guards` |
| T-P02-03 | P02 | Dynamic mock run with real SQL + viz artifact | same | pass | pass | PASS | `test_dynamic_mock_harness_real_sql_and_visualization` |
| T-P02-04 | P02 | Failure → revision → checked output | same | pass | pass (2 attempts) | PASS | `test_revision_on_tool_failure_then_success` |
| T-P02-05 | P02 | Real LLM smoke run | `.venv/bin/python scripts/real_llm_e2e.py` | real provider calls | 6 + 7 calls, dynamic plans, real SQL + viz artifacts | PASS | `docs/REAL_LLM_EVIDENCE.md`, `test_blocked_real_llm_state_is_explicit` (no-credential fail-closed unit) |
| T-P03-01 | P03 | Health/catalog/session/run/events/artifacts API | `.venv/bin/python -m pytest tests` | pass | 14 passed | PASS | `tests/integration/test_api.py` |
| T-P03-02 | P03 | Real uvicorn process HTTP probe | `curl http://127.0.0.1:8765/health` | 200, datasets ready | 200, ecnu+sciscinet true | PASS | live process on 127.0.0.1:8765 |
| T-P03-03 | P03 | Path traversal / invalid scope / 404 guards | same test | reject | rejected | PASS | `test_api_end_to_end_and_security` |
| T-P04-01 | P04 | Static UI assets + JS syntax | `.venv/bin/python -m pytest tests`; `curl http://127.0.0.1:8765/` | 200 + valid JS | 16 passed, all assets 200, `node --check` ok | PASS | `test_static_ui_and_js_syntax` |
| T-P04-02 | P04 | Real LLM browser chart + interaction screenshot | `swift scripts/verify_visual_interaction.swift <viz.html> <png> <json> <run_id>` | real browser evidence | WebKit WKWebView: 2/2 `interaction_pass=true`, tooltip text + filter state diff + PNG snapshots | PASS | `artifacts/evidence/webkit/run{1,2}_interaction.json`, `run{1,2}_chart.png`, `docs/REAL_LLM_EVIDENCE.md` |
| T-P05-01 | P05 | Generic algorithm/library catalog | `GET /catalog` | D3 + algorithm docs | returned 8 catalog entries | PASS | `core/tools/algorithms.py` |
| T-P05-02 | P05 | Real generated force/HEB browser charts | — | real LLM + browser | real LLM produced linked bar/heatmap/citation charts, not force/HEB in these two runs | NOT_RUN | generic catalog present (`core/tools/algorithms.py`); not fabricated |
| T-P06-01 | P06 | Follow-up lineage & distinct dynamic plans | `.venv/bin/python -m pytest tests` | parent_run_id, different plans | pass (mock provider) | PASS | `test_followup_lineage_and_replay` |
| T-P07-01 | P07 | Evidence replay + hash chain + tamper detection | same | PASS then FAIL on tamper | pass | PASS | `test_followup_lineage_and_replay` |
| T-P07-02 | P07 | Real natural failure → revision → checked output | same | event sequence | pass (test-injected SQL error) | PASS | `test_revision_on_tool_failure_then_success` |
| T-P08-01 | P08 | Real SciSciNet v1 secondary analysis + DOCX report | `.venv/bin/python projects/reproduction/cli/reproduce.py` | report + figures + manifest | exit 0, 189 KB DOCX, 2 PNGs, 8 SQL tool events | PASS | `artifacts/evidence/p08_reproduction_manifest.json` |
| T-P08-02 | P08 | Shared Harness dynamic LLM reproduction | `.venv/bin/python projects/reproduction/cli/reproduce.py` | real LLM plan | `deepseek-flash` run `ed3f6cc3…`: 4/4 steps, no error, evaluator `revise` | PARTIAL | `artifacts/evidence/p08_reproduction_manifest.json`, `docs/REAL_LLM_EVIDENCE.md` |
| T-P09-01 | P09 | Option A design figures per project | `.venv/bin/python scripts/make_design_figures.py` | SVG+PNG+PDF each | 6 files generated & visually inspected | PASS | `docs/design/` |
| T-P10-01 | P10 | Clean-checkout install + documented data fetch + full tests | `git archive HEAD \| tar -x -C <tmp>; venv; pip install -e ".[dev]"; fetch scripts; pytest tests` | pass | 16 passed; identical SciSciNet raw SHA256 `e905bdee…` | PASS | `/tmp/sciflow-clean4.oDInxM`, ADR fix commit `8f093ab` |
| T-P10-02 | P10 | Demo videos ≤5 min each | — | playable recordings | no recording capability | NOT_RUN | `docs/DEMO.md` scripts only |
| T-P11-01 | P11 | Real-provider robustness: reasoning budget, balanced JSON | `.venv/bin/python -m pytest tests` | 17 passed | 17 passed | PASS | `test_parse_json_object_tolerates_fences_and_trailing_text`, `reasoning_effort` env passthrough |
| T-P11-02 | P11 | Secret hygiene after real credential setup | `git diff --cached --name-only \| xargs grep -nE 'sk-[A-Za-z0-9]{20,}'` | no secrets | no secrets in staged files / events / evidence | PASS | `.env` gitignored; `redacted_summary()` |
| T-P14-01 | P14 | Duplicate failed SQL skipped + feedback includes prior SQL, error, schema columns | `.venv/bin/python -m pytest tests` | pass | pass (`test_duplicate_failed_sql_is_skipped_and_audited`) | PASS | `tests/unit/test_harness.py` |
| T-P14-02 | P14 | Failed dependency blocks downstream, independent step still runs, explicit partial report | same | pass | pass (`test_failed_dependency_blocks_downstream_but_independent_step_runs`) | PASS | `tests/unit/test_harness.py` |
| T-P14-03 | P14 | Artifact store never overwrites; repeated schema inspection unique & verifiable | same | pass | pass (`test_artifact_store_never_overwrites_existing_path_and_schema_reinspection_is_unique`) | PASS | `tests/unit/test_harness.py` |
| T-P14-04 | P14 | `__SCIFLOW_DATA__` injection + exact graph/HTML data validation (`VIZ_DATA_MISMATCH`) | same | pass | pass (`test_viz_placeholder_injection_and_data_mismatch_rejection`) | PASS | `tests/unit/test_harness.py` |
| T-P14-05 | P14 | Old failing run `94d89f4c…` forensics (4 BinderException attempts, schema overwrite, graph/viz audit) | `.venv/bin/python scripts/audit_run_integrity.py --run-id 94d89f4c-6ee2-4a15-a61e-73a69a78fa5b --out …` | full audit | 4 attempts (attempt 4 == attempt 2 hash), graph 156/156 cross-field, viz only 30/30 edges vs graph 156 (126 missing), schema artifact hash False | FAIL (recorded) | `artifacts/evidence/rev_s2_crossfield_failure_audit.json`, `docs/REV_S2_CROSSFIELD_AUDIT.md` |
| T-P14-06 | P14 | Real rerun #1 `af72d0f3…` after core fixes | `.venv/bin/python scripts/rev_s2_rerun.py`; audit script | SQL+graph correct; viz data matches | harness PASS, independent viz audit FAIL (51 nodes/38 edges; 1 same-field edge `A5042057503`–`A5070178395`; 15 graph edges missing) | FAIL (recorded) | `artifacts/evidence/rev_s2_rerun_audit.json` |
| T-P14-07 | P14 | Real rerun #2 `b94c97fe…` after viz data-integrity guard | same | PASS + exact embedded graph data | PASS: s2 SQL 1,532 rows; graph 58 nodes/52 edges all cross-field; viz injected 58/52 exact match, 0 violations; 7/7 artifact hashes verify | PASS | `artifacts/evidence/rev_s2_rerun_v2_audit.json`, `rev_s2_rerun_v2_evidence.json` |
| T-P14-08 | P14 | Full regression suite | `.venv/bin/python -m pytest tests` | pass | 21 passed | PASS | 2026-12-24 run |
