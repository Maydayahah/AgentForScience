"""P03 integration tests: real FastAPI process via ASGI TestClient."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from core.agent.provider import MockProvider
from core.config import Settings
from core.harness.engine import Harness
from projects.explorer.backend.app import create_app

ROOT = Path(__file__).resolve().parents[2]


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        llm_base_url="https://api.openai.com/v1",
        llm_api_key="",
        llm_model="mock-v1",
        llm_provider="deterministic_mock",
        runtime_root=tmp_path / "runtime",
        data_root=ROOT / "datasets" / "raw",
        sandbox_mode="fail_closed",
        execution_timeout_s=20,
        max_retries=1,
    )


def _mock_provider() -> MockProvider:
    plan = {"goal": "API smoke", "steps": [
        {"step_id": "s1", "capability": "dataset_query", "instructions": "aggregate by year"},
        {"step_id": "s2", "capability": "viz_publish", "instructions": "publish visualization", "depends_on": ["s1"]},
    ]}
    sql = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT publication_year, COUNT(*) AS n FROM works GROUP BY 1 ORDER BY 1"}}
    viz = {"tool": "viz.publish", "args": {"title": "Annual counts", "engine": "html_standalone", "content": "<div id='sciflow-visual'><svg></svg></div>"}}
    ev = {"decision": "pass", "criteria": {"smoke": True}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    return MockProvider([json.dumps(plan), json.dumps(sql), json.dumps(viz), json.dumps(ev), "Evidence summary."])


def test_api_end_to_end_and_security(tmp_path):
    s = _settings(tmp_path)
    provider = _mock_provider()
    app = create_app(settings=s, harness_factory=lambda: Harness(settings=s, provider=provider))
    client = TestClient(app)

    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["datasets"] == {"ecnu": True, "sciscinet": True}
    assert r.json()["settings"]["arbitrary_code_execution_enabled"] is False

    r = client.get("/catalog")
    assert r.status_code == 200 and len(r.json()["tools"]) >= 6

    r = client.post("/sessions")
    assert r.status_code == 200
    sid = r.json()["session_id"]
    assert len(sid) > 10

    r = client.post(f"/sessions/{sid}/runs", json={"request": "Show annual publication counts", "dataset_scope": "ecnu"})
    assert r.status_code == 200
    run_id = r.json()["run_id"]

    deadline = time.time() + 15
    state = {}
    while time.time() < deadline:
        state = client.get(f"/runs/{run_id}").json()
        if state["status"] != "RUNNING":
            break
        time.sleep(0.02)
    assert state["status"] == "PASS", state.get("error_message")
    assert state["plan_version"] == 1
    assert len(state["visualization_artifact_ids"]) == 1

    events = client.get(f"/runs/{run_id}/events").json()
    assert events["count"] >= 10
    types = [e["event_type"] for e in events["events"]]
    assert types.index("run.started") < types.index("plan.created") < types.index("run.finished")
    assert all(e["run_id"] == run_id for e in events["events"])

    artifacts = client.get(f"/runs/{run_id}/artifacts").json()["artifacts"]
    assert len(artifacts) >= 4
    viz_id = state["visualization_artifact_ids"][0]
    r = client.get(f"/artifacts/{viz_id}")
    assert r.status_code == 200 and "Content-Security-Policy" in r.headers
    assert "sciflow-visual" in r.text

    # Follow-up run with parent lineage
    r2 = client.post(f"/sessions/{sid}/runs", json={"request": "Follow-up", "dataset_scope": "ecnu", "parent_run_id": run_id, "prior_artifact_ids": [viz_id]})
    assert r2.status_code == 200
    assert r2.json()["run_id"] != run_id

    # Security / validation checks
    assert client.get("/artifacts/../../etc/passwd").status_code in (400, 404)
    assert client.post(f"/sessions/{sid}/runs", json={"request": "bad", "dataset_scope": "evil"}).status_code == 400
    assert client.post("/sessions/unknown/runs", json={"request": "bad"}).status_code == 404
    assert client.get("/runs/unknown").status_code == 404
