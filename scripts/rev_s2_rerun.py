"""Submit the original cross-field collaboration request to the live API and record the full run evidence."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8765"
REQUEST = (
    "Keep the same analysis, but only show collaborations\n"
    "between researchers from different research fields.\n\n"
    "Highlight the cross-field connections."
)
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "artifacts" / "evidence" / "rev_s2_rerun_evidence.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    OUT = Path(args.out)
    with httpx.Client(base_url=BASE, timeout=30.0) as client:
        sid = client.post("/sessions").json()["session_id"]
        created = client.post(f"/sessions/{sid}/runs", json={"request": REQUEST, "dataset_scope": "ecnu"}).json()
        run_id = created["run_id"]
        print("SUBMITTED", run_id, "session", sid)
        deadline = time.time() + 420
        state = None
        while time.time() < deadline:
            state = client.get(f"/runs/{run_id}").json()
            if state["status"] != "RUNNING":
                break
            time.sleep(2)
        events = client.get(f"/runs/{run_id}/events").json()["events"]
        artifacts = client.get(f"/runs/{run_id}/artifacts").json()["artifacts"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "run_id": run_id, "session_id": sid, "request": REQUEST,
        "state": state, "events": events, "artifacts": artifacts,
        "captured_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("STATUS", state["status"], "ERROR", state.get("error_code"), state.get("error_message"))
    print("COMPLETED", state.get("completed_steps"), "FAILED", state.get("failed_steps"), "BLOCKED", state.get("blocked_steps"))
    print("ATTEMPTS", state.get("attempts"), "VIZ", state.get("visualization_artifact_ids"))
    print("EVAL", (state.get("evaluator") or {}).get("decision"), (state.get("evaluator") or {}).get("uncertainty", "")[:300])
    print("EVIDENCE", OUT)


if __name__ == "__main__":
    main()
