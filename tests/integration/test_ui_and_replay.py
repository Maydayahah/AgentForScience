"""P04/P06/P07 integration: static UI, follow-up lineage and evidence replay."""

from __future__ import annotations

import json
import subprocess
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
        llm_base_url="https://api.openai.com/v1", llm_api_key="", llm_model="mock-v1",
        llm_provider="deterministic_mock", runtime_root=tmp_path / "runtime",
        data_root=ROOT / "datasets" / "raw", sandbox_mode="fail_closed",
        execution_timeout_s=20, max_retries=1,
    )


def _provider_for_two_runs() -> MockProvider:
    plan1 = {"goal": "annual counts", "steps": [
        {"step_id": "s1", "capability": "dataset_query", "instructions": "aggregate by year"},
        {"step_id": "s2", "capability": "viz_publish", "instructions": "publish chart", "depends_on": ["s1"]},
    ]}
    plan2 = {"goal": "held-out heatmap", "steps": [
        {"step_id": "q1", "capability": "dataset_query", "instructions": "field by year"},
        {"step_id": "v1", "capability": "viz_publish", "instructions": "publish heatmap", "depends_on": ["q1"]},
    ]}
    sql1 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT publication_year, COUNT(*) AS n FROM works GROUP BY 1 ORDER BY 1"}}
    sql2 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT w.publication_year, wc.concept_name, COUNT(*) AS n FROM works w JOIN work_concepts wc ON w.work_id = wc.work_id WHERE wc.level = 0 GROUP BY 1,2 ORDER BY 1,2"}}
    viz = {"tool": "viz.publish", "args": {"title": "Dynamic chart", "engine": "html_standalone", "content": "<div id='sciflow-visual'><svg></svg></div>"}}
    ev = {"decision": "pass", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    return MockProvider([
        json.dumps(plan1), json.dumps(sql1), json.dumps(viz), json.dumps(ev), "First report.",
        json.dumps(plan2), json.dumps(sql2), json.dumps(viz), json.dumps(ev), "Follow-up report.",
    ])


def _wait(client: TestClient, run_id: str) -> dict:
    deadline = time.time() + 15
    while time.time() < deadline:
        state = client.get(f"/runs/{run_id}").json()
        if state["status"] != "RUNNING":
            return state
        time.sleep(0.02)
    raise AssertionError("run did not finish")


def test_static_ui_and_js_syntax():
    app = create_app(settings=_settings(Path("/tmp/sciflow-ui-test-unused")))
    client = TestClient(app)
    for path, needle in [
        ("/", 'id="viz-frame"'), ("/", 'id="messages"'), ("/", 'id="composer-input"'),
        ("/", 'id="session-select"'), ("/", 'id="viz-history"'), ("/", 'id="evidence-panel"'),
        ("/", 'id="history-filter"'), ("/", 'id="continue-chip"'),
        ("/static/app.js", 'sandbox="allow-scripts"'), ("/static/app.js", 'Continue from this result'),
        ("/static/app.js", 'openGalleryItem('), ("/static/app.js", "loadGallery("),
        ("/static/app.js", "selectRun("), ("/static/app.js", "renderStage("),
        ("/static/style.css", ".viz-stage"), ("/static/style.css", ".chat-pane"), ("/static/style.css", ".gallery-card"),
    ]:
        r = client.get(path)
        assert r.status_code == 200, (path, r.status_code)
        assert needle in r.text, (path, needle)
    js = ROOT / "projects" / "explorer" / "frontend" / "app.js"
    proc = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    js_text = js.read_text(encoding="utf-8")
    assert "eval(" not in js_text and "new Function" not in js_text


def test_followup_lineage_and_replay(tmp_path):
    s = _settings(tmp_path)
    provider = _provider_for_two_runs()
    app = create_app(settings=s, harness_factory=lambda: Harness(settings=s, provider=provider))
    client = TestClient(app)
    sid = client.post("/sessions").json()["session_id"]
    r1 = client.post(f"/sessions/{sid}/runs", json={"request": "annual counts", "dataset_scope": "ecnu"}).json()
    st1 = _wait(client, r1["run_id"])
    assert st1["status"] == "PASS"
    viz1 = st1["visualization_artifact_ids"][0]

    replay = client.get(f"/replay/{viz1}").json()
    assert replay["hash_chain_ok"] is True
    assert replay["llm_rerun"] is False
    assert replay["run_state"]["run_id"] == r1["run_id"]
    assert len(replay["events"]) >= 10
    assert any(x["artifact_id"] == viz1 and x["hash_verified"] for x in replay["lineage"])

    r2 = client.post(f"/sessions/{sid}/runs", json={"request": "topic by year heatmap", "dataset_scope": "ecnu", "parent_run_id": r1["run_id"], "prior_artifact_ids": [viz1]}).json()
    st2 = _wait(client, r2["run_id"])
    assert st2["status"] == "PASS"
    assert st2["parent_run_id"] == r1["run_id"]
    assert st2["prior_artifact_ids"] == [viz1]
    assert st2["plan"]["goal"] != st1["plan"]["goal"]  # dynamic plan, not fixed workflow

    # Corrupt a copy of an artifact to prove hash verification is real.
    _, viz_path = app.state.store.get(viz1)
    viz_path.write_text(viz_path.read_text(encoding="utf-8") + "<!--tampered-->", encoding="utf-8")
    replay_bad = client.get(f"/replay/{viz1}").json()
    assert replay_bad["hash_chain_ok"] is False

    # Restarting the backend restores persisted sessions/runs for the UI history selector.
    restarted = create_app(settings=s)
    c2 = TestClient(restarted)
    sessions = c2.get("/sessions").json()["sessions"]
    assert any(x["session_id"] == sid and r2["run_id"] in x["run_ids"] for x in sessions)
    assert c2.get(f"/runs/{r2['run_id']}").json()["status"] == "PASS"
