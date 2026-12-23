"""P00 smoke: emit real build events and verify artifact integrity."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger, Redactor


def main() -> int:
    settings = load_settings()
    runtime = settings.runtime_root
    runtime.mkdir(parents=True, exist_ok=True)
    redactor = Redactor()
    logger = EventLogger(runtime / "build-events.jsonl", redactor=redactor)
    store = ArtifactStore(runtime / "artifacts", redactor=redactor)
    run_id = "p00-bootstrap"

    logger.emit(
        run_id=run_id,
        stage_id="P00",
        event_type="stage.start",
        actor="lead_engineer",
        action="bootstrap_repo_and_audit_contract",
        status="RUNNING",
        metadata=settings.redacted_summary(),
    )
    rec = store.put(
        kind="evidence",
        relative_path="p00/environment_summary.json",
        content=json.dumps(settings.redacted_summary(), indent=2, sort_keys=True).encode("utf-8"),
        content_type="application/json",
        producer="p00_smoke",
        metadata={"stage": "P00", "scope": "redacted environment baseline"},
    )
    verified = store.verify(rec["artifact_id"])
    logger.emit(
        run_id=run_id,
        stage_id="P00",
        event_type="artifact.verified",
        actor="observability",
        action="sha256_check",
        status="PASS" if verified else "FAIL",
        output_artifact_ids=[rec["artifact_id"]],
        metadata={"sha256": rec["sha256"], "size_bytes": rec["size_bytes"]},
    )
    logger.emit(
        run_id=run_id,
        stage_id="P00",
        event_type="stage.finished",
        actor="lead_engineer",
        action="bootstrap_repo_and_audit_contract",
        status="PASS" if verified else "FAIL",
        metadata={"artifact_id": rec["artifact_id"]},
    )
    print(json.dumps({"verified": verified, "artifact_id": rec["artifact_id"], "runtime": str(runtime)}))
    return 0 if verified else 1


if __name__ == "__main__":
    raise SystemExit(main())
