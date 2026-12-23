"""Evidence replay: trace a displayed figure to code, data, plan and run events.

Replay verifies saved artifacts and renders/inspects them; it never claims to rerun the LLM.
"""

from __future__ import annotations

import json
from typing import Any

from core.config import Settings
from core.harness.state import RunState
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger


def replay_artifact(settings: Settings, artifact_id: str) -> dict[str, Any]:
    logger = EventLogger(settings.runtime_root / "build-events.jsonl")
    store = ArtifactStore(settings.runtime_root / "artifacts", redactor=logger.redactor)
    record, path = store.get(artifact_id)

    def chain(aid: str, seen: set[str] | None = None) -> tuple[list[dict[str, Any]], bool]:
        seen = seen or set()
        if aid in seen:
            return [], True
        seen.add(aid)
        rec, p = store.get(aid)
        verified = store.verify(aid)
        entries = [{
            "artifact_id": aid, "kind": rec["kind"], "relative_path": rec["relative_path"],
            "sha256": rec["sha256"], "size_bytes": rec["size_bytes"], "content_type": rec["content_type"],
            "producer": rec["producer"], "parent_artifact_ids": rec.get("parent_artifact_ids", []),
            "metadata": rec.get("metadata", {}), "exists": p.exists(), "hash_verified": verified,
        }]
        ok = verified
        for parent in rec.get("parent_artifact_ids", []):
            sub, sub_ok = chain(parent, seen)
            entries.extend(sub)
            ok = ok and sub_ok
        return entries, ok

    lineage, all_hashes_ok = chain(artifact_id)

    run_state: dict[str, Any] | None = None
    events: list[dict[str, Any]] = []
    for state_file in store.root.glob("*/state.json"):
        try:
            state = RunState.model_validate_json(state_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if artifact_id in state.artifact_ids or artifact_id in state.visualization_artifact_ids:
            run_state = state.model_dump()
            events = [e for e in logger.read_events() if e.get("run_id") == state.run_id]
            break

    logger.emit(
        run_id=(run_state or {}).get("run_id", "replay-unknown"),
        stage_id="P07",
        event_type="evidence.replayed",
        actor="replay",
        action="replay_artifact",
        status="PASS" if all_hashes_ok else "FAIL",
        input_artifact_ids=[artifact_id],
        metadata={"hash_chain_ok": all_hashes_ok, "lineage_count": len(lineage), "llm_rerun": False},
    )
    return {
        "artifact_id": artifact_id,
        "title": record.get("metadata", {}).get("title"),
        "artifact_path": str(path),
        "hash_chain_ok": all_hashes_ok,
        "lineage": lineage,
        "run_state": run_state,
        "events": events,
        "llm_rerun": False,
        "note": "Replay verifies saved artifacts and provenance; it does not rerun LLM calls.",
    }
