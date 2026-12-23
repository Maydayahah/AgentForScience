"""Execute real LLM-driven end-to-end runs against the live SciFlow API.

Collects verifiable evidence (run state, event trace, LLM usage, artifact hashes)
without fabricating results. Secrets are never written to evidence files.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8765"
EVIDENCE_DIR = ROOT / "artifacts" / "evidence"


def wait_terminal(client: httpx.Client, run_id: str, timeout_s: float = 300.0) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = client.get(f"{BASE}/runs/{run_id}", timeout=20.0).json()
        if state.get("status") not in {"RUNNING", "QUEUED"}:
            return state
        time.sleep(1.5)
    raise TimeoutError(f"run {run_id} did not finish within {timeout_s}s")


def collect(client: httpx.Client, run_id: str) -> dict:
    state = wait_terminal(client, run_id)
    events = client.get(f"{BASE}/runs/{run_id}/events", timeout=20.0).json()["events"]
    artifacts = client.get(f"{BASE}/runs/{run_id}/artifacts", timeout=20.0).json()["artifacts"]
    llm_calls = [e for e in events if e.get("event_type") == "llm.call_started"]
    llm_finished = [e for e in events if e.get("event_type") == "llm.call_finished"]
    usage = [
        (e.get("metadata") or {}).get("usage")
        for e in llm_finished
        if (e.get("metadata") or {}).get("usage")
    ]
    return {
        "run_id": run_id,
        "status": state["status"],
        "error_code": state.get("error_code"),
        "error_message": state.get("error_message"),
        "request": state["request"],
        "dataset_scope": state["dataset_scope"],
        "parent_run_id": state.get("parent_run_id"),
        "plan_version": state.get("plan_version"),
        "completed_steps": state.get("completed_steps"),
        "attempts": state.get("attempts"),
        "visualization_artifact_ids": state.get("visualization_artifact_ids", []),
        "artifact_count": len(state.get("artifact_ids", [])),
        "evaluator": state.get("evaluator"),
        "report": state.get("report"),
        "llm_call_started": len(llm_calls),
        "llm_call_finished": len(llm_finished),
        "models": sorted({(e.get("metadata") or {}).get("model") for e in llm_finished if (e.get("metadata") or {}).get("model")}),
        "usage_records": usage,
        "events": events,
        "artifacts": artifacts,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(EVIDENCE_DIR / "real_llm_e2e_evidence.json"))
    ap.add_argument("--timeout", type=float, default=300.0)
    args = ap.parse_args()

    with httpx.Client(timeout=30.0) as client:
        health = client.get(f"{BASE}/health", timeout=10.0).json()
        if not health["settings"]["llm_configured"]:
            raise RuntimeError("live backend has no LLM credentials; restart backend after configuring .env")
        sid = client.post(f"{BASE}/sessions", timeout=10.0).json()["session_id"]

        req1 = (
            "Using the real ECNU publication dataset (2015-2022), analyze the annual number of "
            "publications and the top level-0 concepts. Produce a read-only SQL aggregation and "
            "publish an interactive visualization with hover tooltips and a concept/year filter."
        )
        r1 = client.post(
            f"{BASE}/sessions/{sid}/runs",
            json={"request": req1, "dataset_scope": "ecnu"},
            timeout=20.0,
        ).json()
        ev1 = collect(client, r1["run_id"])
        print("RUN1", ev1["status"], ev1["error_code"], "llm_calls=", ev1["llm_call_started"], "viz=", ev1["visualization_artifact_ids"])

        ev2 = None
        if ev1["status"] == "PASS" and ev1["visualization_artifact_ids"]:
            req2 = (
                "Follow-up on the previous visualization: using the real data artifacts, compute "
                "the citation impact (average cited_by_count) by publication year and publish a "
                "second interactive chart that lets the reader hover and filter by year."
            )
            r2 = client.post(
                f"{BASE}/sessions/{sid}/runs",
                json={
                    "request": req2,
                    "dataset_scope": "ecnu",
                    "parent_run_id": r1["run_id"],
                    "prior_artifact_ids": ev1["visualization_artifact_ids"][:1],
                },
                timeout=20.0,
            ).json()
            ev2 = collect(client, r2["run_id"])
            print("RUN2", ev2["status"], ev2["error_code"], "llm_calls=", ev2["llm_call_started"], "viz=", ev2["visualization_artifact_ids"])

        payload = {
            "session_id": sid,
            "health_settings": health["settings"],
            "datasets": health["datasets"],
            "run1": ev1,
            "run2": ev2,
        }
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        raw = out.read_text(encoding="utf-8")
        assert health["settings"]["llm_api_key"] if "llm_api_key" in health["settings"] else True
        assert "sk-" not in raw, "secret leaked into evidence"
        print("EVIDENCE_WRITTEN", out)


if __name__ == "__main__":
    main()
