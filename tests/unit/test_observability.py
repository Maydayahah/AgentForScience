"""P00 unit tests: structured events, redaction and artifact integrity."""

from __future__ import annotations

import json
import uuid

import pytest

from core.config import Settings
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger, Redactor, validate_event


def test_event_schema_and_append_only(tmp_path):
    logger = EventLogger(tmp_path / "events.jsonl")
    run_id = str(uuid.uuid4())
    first = logger.emit(
        run_id=run_id,
        stage_id="P00",
        event_type="stage.start",
        actor="lead_engineer",
        action="audit_environment",
        status="PASS",
        metadata={"python": "3.13"},
    )
    second = logger.emit(
        run_id=run_id,
        stage_id="P00",
        event_type="test.finished",
        actor="pytest",
        action="unit_tests",
        status="PASS",
        attempt=1,
    )
    lines = (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert first["event_id"] != second["event_id"]
    assert first["timestamp_utc"].endswith("Z")
    assert validate_event(first) is None
    assert len(logger.read_events()) == 2


def test_event_rejects_invalid_status_and_missing_fields(tmp_path):
    logger = EventLogger(tmp_path / "events.jsonl")
    with pytest.raises(ValueError, match="invalid event status"):
        logger.emit(
            run_id="r1", stage_id="P00", event_type="t", actor="a", action="b", status="SUCCESS"
        )
    with pytest.raises(ValueError, match="missing required fields"):
        validate_event({"schema_version": "1.0"})


def test_redaction_of_secrets_and_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("SCIFLOW_TEST_API_KEY", "supersecretvalue123456")
    redactor = Redactor(extra_secrets=["another-secret-value-999"])
    logger = EventLogger(tmp_path / "events.jsonl", redactor=redactor)
    event = logger.emit(
        run_id="r1",
        stage_id="P00",
        event_type="tool.execution_finished",
        actor="tester",
        action="redaction_smoke",
        status="PASS",
        metadata={
            "text": "key=supersecretvalue123456 and another-secret-value-999",
            "header": "Authorization: Bearer abcdef1234567890",
            "openai": "sk-ABCDEFGHIJKLMNOP1234567890",
        },
    )
    raw = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    assert "supersecretvalue123456" not in raw
    assert "another-secret-value-999" not in raw
    assert "abcdef1234567890" not in raw
    assert "sk-ABCDEFGHIJKLMNOP1234567890" not in raw
    assert raw.count("[REDACTED]") >= 4
    assert event["metadata"]["openai"] == "[REDACTED]"


def test_artifact_store_hash_and_path_confinement(tmp_path):
    store = ArtifactStore(tmp_path / "artifacts")
    rec = store.put(
        kind="evidence",
        relative_path="p00/smoke.json",
        content=b'{"status":"PASS"}',
        content_type="application/json",
        producer="p00_smoke",
        metadata={"stage": "P00"},
    )
    assert rec["sha256"]
    assert store.verify(rec["artifact_id"]) is True
    assert store.get(rec["artifact_id"])[1].read_bytes() == b'{"status":"PASS"}'
    with pytest.raises(ValueError, match="escapes store root"):
        store.safe_path("../../etc/passwd")
    with pytest.raises(ValueError, match="invalid relative artifact path"):
        store.put(
            kind="evil",
            relative_path="/tmp/escape.txt",
            content=b"x",
            content_type="text/plain",
            producer="test",
        )


def test_event_logger_path_confinement(tmp_path):
    with pytest.raises(ValueError, match="path escapes runtime root"):
        EventLogger.safe_path(tmp_path, "../outside.jsonl")


def test_settings_redacted_summary(monkeypatch):
    monkeypatch.setenv("SCIFLOW_LLM_API_KEY", "my-private-key-value-123")
    from core.config import load_settings

    summary = load_settings().redacted_summary()
    assert "my-private-key-value-123" not in json.dumps(summary)
    assert summary["llm_configured"] is True
    assert summary["arbitrary_code_execution_enabled"] is False
