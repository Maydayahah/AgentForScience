"""REV-001: real-LLM verification on the live DeepSeek endpoint (no secrets logged).

Runs a fresh real Harness request with the configured provider, then writes a fully
redacted call ledger: role-by-role independent LLM calls (planner / data / analysis /
visualization / evaluator / reporter), dynamic plan, tool executions, produced
artifacts with hashes, evaluator decision, and a leak check proving the API key does
not appear in events, state, artifacts or the evidence file.

Usage:
    .venv/bin/python scripts/rev001_real_llm_verification.py --out artifacts/evidence/rev001_real_llm_verification.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_settings  # noqa: E402
from core.harness.engine import Harness  # noqa: E402
from core.harness.state import TaskRequest  # noqa: E402

PROMPT = (
    "Using this real dataset, publish an interactive bar chart of the five most frequent "
    "level-0 research fields in the sample (count how many distinct works in the sample are "
    "assigned each field). Label each bar with its exact count and keep it interactive."
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="artifacts/evidence/rev001_real_llm_verification.json")
    ap.add_argument("--prompt", default=PROMPT)
    args = ap.parse_args()

    settings = load_settings()
    if not settings.llm_configured:
        print(json.dumps({"error": "LLM not configured"}))
        return 2
    secret = settings.llm_api_key
    summary = settings.redacted_summary()
    assert "llm_api_key" not in json.dumps(summary)

    harness = Harness(settings=settings)
    assert harness.provider.name != "blocked_no_credentials"
    state = harness.run(TaskRequest(session_id="rev001-smoke", request=args.prompt, dataset_scope="ecnu"), stage_id="REV-001", run_id="rev001-" + str(__import__("uuid").uuid4()))

    events = [e for e in harness.logger.read_events() if e.get("run_id") == state.run_id]
    # pair llm.call_started / llm.call_finished events by (actor, attempt)
    calls: list[dict] = []
    pending: dict[tuple, list] = defaultdict(list)
    for e in events:
        if e["event_type"] == "llm.call_started":
            pending[(e["actor"], e.get("attempt", 1))].append(e)
        elif e["event_type"] == "llm.call_finished":
            starts = pending.get((e["actor"], e.get("attempt", 1))) or []
            start = starts.pop(0) if starts else {}
            md = e.get("metadata") or {}
            calls.append({
                "role": e["actor"],
                "action": e["action"],
                "attempt": e.get("attempt", 1),
                "started_utc": start.get("timestamp_utc"),
                "finished_utc": e["timestamp_utc"],
                "status": e["status"],
                "provider": md.get("provider"),
                "model": md.get("model"),
                "usage": md.get("usage"),
                "duration_ms": round(e.get("duration_ms") or 0, 1),
                "response_artifact_id": md.get("response_artifact_id") or (e.get("output_artifact_ids") or [None])[0],
                "response_sha256": md.get("response_sha256"),
            })

    tool_calls = [
        {
            "action": e["action"], "status": e["status"], "attempt": e.get("attempt", 1),
            "error_code": e.get("error_code"),
            "args_preview": (e.get("metadata") or {}).get("args_preview"),
            "output_artifact_ids": e.get("output_artifact_ids") or [],
        }
        for e in events if e["event_type"] == "tool.execution_finished"
    ]

    artifacts = []
    for rec in harness.store.records():
        if rec.get("run_id") != state.run_id and rec["artifact_id"] not in state.artifact_ids:
            continue
        if rec["artifact_id"] not in state.artifact_ids:
            continue
        artifacts.append({
            "artifact_id": rec["artifact_id"], "kind": rec["kind"], "producer": rec["producer"],
            "sha256": rec["sha256"], "size_bytes": rec["size_bytes"],
            "hash_verified": harness.store.verify(rec["artifact_id"]),
            "repo_relative_path": rec["relative_path"],
        })

    # Leak checks: key must not appear anywhere we persist.
    leaks: list[str] = []
    run_dir = harness.store.root / state.run_id
    for p in run_dir.rglob("*"):
        if p.is_file():
            try:
                if secret in p.read_text(encoding="utf-8", errors="ignore"):
                    leaks.append(str(p.relative_to(ROOT)))
            except Exception:
                pass
    evidence_text = json.dumps({
        "run_id": state.run_id, "calls": calls, "tools": tool_calls, "state": json.loads(state.model_dump_json()),
    }, ensure_ascii=False)
    if secret in evidence_text:
        leaks.append("evidence_payload")

    roles_called = sorted({c["role"] for c in calls})
    out = {
        "schema_version": "1.0",
        "requirement": "REV-001 real LLM verification",
        "config_redacted": summary,
        "provider_name": harness.provider.name,
        "provider_is_mock": harness.provider.name == "deterministic_mock",
        "request": args.prompt,
        "run_id": state.run_id,
        "run_status": state.status,
        "dynamic_plan": {
            "goal": state.plan.goal,
            "steps": [{"step_id": s.step_id, "capability": s.capability.value, "instructions": s.instructions, "depends_on": s.depends_on} for s in state.plan.steps],
            "plan_version": state.plan_version,
        },
        "llm_calls": calls,
        "roles_called": roles_called,
        "independent_role_calls": len({c["role"] for c in calls}) >= 4 and len(calls) >= 4,
        "tool_calls": tool_calls,
        "artifacts": artifacts,
        "completed_steps": state.completed_steps,
        "failed_steps": state.failed_steps,
        "blocked_steps": state.blocked_steps,
        "evaluator": state.evaluator.model_dump(),
        "report": state.report,
        "secret_leaks_found": leaks,
        "redaction_ok": len(leaks) == 0,
    }
    outp = ROOT / args.out
    outp.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(out, ensure_ascii=False, indent=2)
    assert secret not in body, "secret leaked into evidence"
    outp.write_text(body, encoding="utf-8")
    print(json.dumps({
        "out": str(outp), "run_id": state.run_id, "status": state.status,
        "roles_called": roles_called, "llm_calls": len(calls),
        "independent_role_calls": out["independent_role_calls"],
        "artifacts": len(artifacts), "redaction_ok": out["redaction_ok"],
        "evaluator": state.evaluator.decision, "tool_calls": [t["action"] for t in tool_calls],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
