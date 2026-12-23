# Test Matrix

Status values: PASS / FAIL / PARTIAL / BLOCKED / SKIPPED / NOT_RUN.

| ID | Stage | Coverage | Command | Expected | Actual | Status | Evidence |
|---|---|---|---|---|---|---|---|
| T-P00-01 | P00 | Event schema, append-only, UUID/UTC | `.venv/bin/python -m pytest tests/unit` | pass | 6 passed | PASS | `tests/unit/test_observability.py` |
| T-P00-02 | P00 | Secret redaction + no credential leak | same | pass | passed | PASS | `test_redaction_of_secrets_and_tokens`, `test_settings_redacted_summary` |
| T-P00-03 | P00 | Artifact SHA256 verify + path confinement | same | pass | passed | PASS | `test_artifact_store_hash_and_path_confinement`, `test_event_logger_path_confinement` |
| T-P00-04 | P00 | Build event smoke + artifact manifest | `.venv/bin/python scripts/p00_smoke.py` | verified=true | verified=true, artifact `42d6f1ec-a002-4c7c-b94e-23e6f7ce5c29` | PASS | `.sciflow/runtime/build-events.jsonl` |
| T-P00-05 | P00 | Real LLM smoke run | — | real LLM call | no credentials | BLOCKED | docs/PROGRESS.md |
| T-P00-06 | P00 | Isolated arbitrary code execution | — | OS/container sandbox | `sandbox-exec` denied | BLOCKED | ADR-002 |
