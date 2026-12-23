"""Append-only structured event ledger with secret redaction."""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
VALID_STATUSES = frozenset({"PASS", "FAIL", "PARTIAL", "BLOCKED", "SKIPPED", "NOT_RUN", "RUNNING"})
REQUIRED_FIELDS = frozenset(
    {
        "schema_version",
        "event_id",
        "run_id",
        "stage_id",
        "timestamp_utc",
        "event_type",
        "actor",
        "action",
        "status",
        "attempt",
    }
)

_SECRET_KEY_PATTERN = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|AUTH)", re.IGNORECASE)
_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_OPENAI_KEY_PATTERN = re.compile(r"\bsk-[A-Za-z0-9._\-]{16,}\b")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Redactor:
    """Redacts known secret values and common credential patterns from text."""

    def __init__(self, extra_secrets: list[str] | None = None) -> None:
        self._secrets: list[str] = []
        for key, value in os.environ.items():
            if _SECRET_KEY_PATTERN.search(key) and value and len(value) >= 6:
                # Enforce minimum length to avoid over-redacting short innocuous strings.
                self._secrets.append(value)
        for value in extra_secrets or []:
            if value and len(value) >= 6:
                self._secrets.append(value)
        self._secrets = sorted(set(self._secrets), key=len, reverse=True)

    def redact(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, "[REDACTED]")
        text = _BEARER_PATTERN.sub(r"\1[REDACTED]", text)
        text = _OPENAI_KEY_PATTERN.sub("[REDACTED]", text)
        return text

    def redact_obj(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self.redact(obj)
        if isinstance(obj, dict):
            return {str(k): self.redact_obj(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [self.redact_obj(v) for v in obj]
        return obj


def validate_event(event: dict[str, Any]) -> None:
    missing = REQUIRED_FIELDS - set(event)
    if missing:
        raise ValueError(f"event missing required fields: {sorted(missing)}")
    if event["status"] not in VALID_STATUSES:
        raise ValueError(f"invalid event status: {event['status']}")
    if event["schema_version"] != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version: {event['schema_version']}")
    if not isinstance(event["event_id"], str) or not event["event_id"]:
        raise ValueError("event_id must be a non-empty string")


class EventLogger:
    """Append-only JSONL writer confined to a runtime directory."""

    def __init__(self, path: Path, redactor: Redactor | None = None) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.redactor = redactor or Redactor()

    @staticmethod
    def safe_path(root: Path, relative: str) -> Path:
        root = root.resolve()
        candidate = (root / relative).resolve()
        if candidate != root and root not in candidate.parents:
            raise ValueError(f"path escapes runtime root: {relative}")
        return candidate

    def emit(
        self,
        *,
        run_id: str,
        stage_id: str,
        event_type: str,
        actor: str,
        action: str,
        status: str,
        attempt: int = 1,
        session_id: str | None = None,
        duration_ms: float | None = None,
        input_artifact_ids: list[str] | None = None,
        output_artifact_ids: list[str] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "event_id": str(uuid.uuid4()),
            "run_id": run_id,
            "session_id": session_id,
            "stage_id": stage_id,
            "timestamp_utc": utc_now(),
            "event_type": event_type,
            "actor": actor,
            "action": action,
            "status": status,
            "attempt": attempt,
            "duration_ms": duration_ms,
            "input_artifact_ids": input_artifact_ids or [],
            "output_artifact_ids": output_artifact_ids or [],
            "error_code": error_code,
            "error_message": error_message,
            "metadata": metadata or {},
        }
        validate_event(event)
        clean = self.redactor.redact_obj(event)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(clean, ensure_ascii=False, separators=(",", ":")) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return clean

    def read_events(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        result: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            validate_event(event)
            result.append(event)
        return result
