"""UX refactor backend contract: persisted sessions, timeline, gallery, explicit continuation."""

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
        llm_base_url="https://api.openai.com/v1", llm_api_key="", llm_model="mock-v1",
        llm_provider="deterministic_mock", runtime_root=tmp_path / "runtime",
        data_root=ROOT / "datasets" / "raw", sandbox_mode="fail_closed",
        execution_timeout_s=20, max_retries=1,
    )


def _wait(client: TestClient, run_id: str) -> dict:
    deadline = time.time() + 15
    while time.time() < deadline:
        state = client.get(f"/runs/{run_id}").json()
        if state["status"] != "RUNNING":
            return state
        time.sleep(0.02)
    raise AssertionError("run did not finish")


def _good_provider() -> MockProvider:
    ev = {"decision": "pass", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    plan1 = {"goal": "annual counts", "steps": [
        {"step_id": "s1", "capability": "dataset_query", "instructions": "aggregate by year"},
        {"step_id": "s2", "capability": "viz_publish", "instructions": "publish chart", "depends_on": ["s1"]},
    ]}
    plan2 = {"goal": "follow-up median", "steps": [
        {"step_id": "q1", "capability": "dataset_query", "instructions": "median by year"},
        {"step_id": "v1", "capability": "viz_publish", "instructions": "publish median chart", "depends_on": ["q1"]},
    ]}
    sql1 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT publication_year, COUNT(*) AS n FROM works GROUP BY 1 ORDER BY 1"}}
    sql2 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT publication_year, COUNT(*) AS n FROM works WHERE cited_by_count >= 0 GROUP BY 1 ORDER BY 1"}}
    viz = {"tool": "viz.publish", "args": {"title": "Annual chart", "engine": "html_standalone", "content": "<div id='sciflow-visual'><svg></svg></div>"}}
    return MockProvider([
        json.dumps(plan1), json.dumps(sql1), json.dumps(viz), json.dumps(ev), "First report.",
        json.dumps(plan2), json.dumps(sql2), json.dumps(viz), json.dumps(ev), "Follow-up report.",
    ])


def _failing_provider() -> MockProvider:
    plan = {"goal": "failing query", "steps": [
        {"step_id": "s1", "capability": "dataset_query", "instructions": "bad query"},
        {"step_id": "s2", "capability": "viz_publish", "instructions": "blocked viz", "depends_on": ["s1"]},
    ]}
    bad1 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT nope_a FROM works"}}
    bad2 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT nope_b FROM works"}}
    ev = {"decision": "revise", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    return MockProvider([json.dumps(plan), json.dumps(bad1), json.dumps(bad2), json.dumps(ev)])


def test_session_timeline_gallery_lineage_and_restart(tmp_path):
    s = _settings(tmp_path)
    provider = _good_provider()
    app = create_app(settings=s, harness_factory=lambda: Harness(settings=s, provider=provider))
    client = TestClient(app)

    # Empty session is persisted immediately and survives restart.
    sid = client.post("/sessions").json()["session_id"]
    assert (s.runtime_root / "sessions" / f"{sid}.json").exists()
    empty_restart = create_app(settings=s)
    assert any(x["session_id"] == sid and x["run_ids"] == [] for x in TestClient(empty_restart).get("/sessions").json()["sessions"])

    r1 = client.post(f"/sessions/{sid}/runs", json={"request": "annual counts please", "dataset_scope": "ecnu"}).json()
    st1 = _wait(client, r1["run_id"])
    assert st1["status"] == "PASS"
    viz1 = st1["visualization_artifact_ids"][0]

    # Timeline exposes the run with its visualization card metadata.
    view = client.get(f"/sessions/{sid}").json()
    assert view["session_id"] == sid and view["title"].startswith("annual counts")
    assert len(view["runs"]) == 1
    run1 = view["runs"][0]
    assert run1["run_id"] == r1["run_id"] and run1["parent_run_id"] is None
    assert run1["created_utc"]
    assert run1["visualizations"][0]["artifact_id"] == viz1
    assert run1["visualizations"][0]["title"] == "Annual chart"
    assert run1["visualizations"][0]["run_status"] == "PASS"
    assert run1["visualizations"][0]["request"] == "annual counts please"
    assert run1["visualizations"][0]["hash_verified"] is True

    # Gallery lists visualizations with all review fields.
    gallery = client.get("/visualizations").json()
    item = next(v for v in gallery["visualizations"] if v["artifact_id"] == viz1)
    for key in ("title", "created_utc", "request", "run_id", "artifact_id", "run_status", "session_id"):
        assert item.get(key), key
    assert item["run_status"] == "PASS"
    assert client.get(f"/visualizations?session_id={sid}").json()["total"] == 1
    assert client.get("/visualizations?session_id=no-such-session").json()["total"] == 0

    # Explicit continuation: parent run + prior artifact are recorded and lineage is real.
    r2 = client.post(f"/sessions/{sid}/runs", json={
        "request": "same analysis but median instead", "dataset_scope": "ecnu",
        "parent_run_id": r1["run_id"], "prior_artifact_ids": [viz1],
    }).json()
    st2 = _wait(client, r2["run_id"])
    assert st2["status"] == "PASS"
    assert st2["parent_run_id"] == r1["run_id"]
    assert st2["prior_artifact_ids"] == [viz1]
    viz2 = st2["visualization_artifact_ids"][0]
    assert viz2 != viz1
    replay2 = client.get(f"/replay/{viz2}").json()
    assert replay2["hash_chain_ok"] is True and replay2["llm_rerun"] is False
    assert replay2["run_state"]["parent_run_id"] == r1["run_id"]
    assert replay2["run_state"]["prior_artifact_ids"] == [viz1]
    # Explicit artifact lineage: the follow-up run's request and plan declare the prior artifact as input.
    follow_arts = client.get(f"/runs/{r2['run_id']}/artifacts").json()["artifacts"]
    for kind in ("request", "plan"):
        rec = next(a for a in follow_arts if a["kind"] == kind)
        assert viz1 in rec["parent_artifact_ids"], (kind, rec["parent_artifact_ids"])
    assert next(a for a in follow_arts if a["kind"] == "plan")["metadata"]["used_prior_artifacts"] is True
    # The independent first run must not claim a parent artifact.
    first_arts = client.get(f"/runs/{r1['run_id']}/artifacts").json()["artifacts"]
    assert all(a["parent_artifact_ids"] == [] for a in first_arts if a["kind"] in ("request", "plan"))

    # Viewer fit mode injects a layout shim at serve time without ever mutating the artifact.
    raw = client.get(f"/artifacts/{viz1}")
    assert raw.status_code == 200 and "data-sciflow-viewer='fit'" not in raw.text
    assert "default-src 'none'" in raw.headers["content-security-policy"]
    fit = client.get(f"/artifacts/{viz1}?view=fit")
    assert fit.status_code == 200 and "data-sciflow-viewer='fit'" in fit.text
    assert "<div id='sciflow-visual'>" in fit.text
    assert "default-src 'none'" in fit.headers["content-security-policy"]
    rec1, path1 = app.state.store.get(viz1)
    assert app.state.store.verify(viz1) and "data-sciflow-viewer" not in path1.read_text(encoding="utf-8")
    assert "?view=fit" in (ROOT / "projects" / "explorer" / "frontend" / "app.js").read_text(encoding="utf-8")

    view = client.get(f"/sessions/{sid}").json()
    assert [r["run_id"] for r in view["runs"]] == [r1["run_id"], r2["run_id"]]
    assert len(view["visualizations"]) == 2
    by_art = {v["artifact_id"]: v for v in view["visualizations"]}
    assert by_art[viz1]["run_id"] == r1["run_id"] and by_art[viz2]["run_id"] == r2["run_id"]
    assert by_art[viz1]["run_status"] == "PASS" and by_art[viz2]["run_status"] == "PASS"

    # Restart restores sessions, timeline, gallery and artifact integrity.
    restarted = create_app(settings=s)
    c2 = TestClient(restarted)
    sessions = c2.get("/sessions").json()["sessions"]
    assert sessions[0]["session_id"] == sid and sessions[0]["run_ids"] == [r1["run_id"], r2["run_id"]]
    view2 = c2.get(f"/sessions/{sid}").json()
    assert [r["request"] for r in view2["runs"]] == ["annual counts please", "same analysis but median instead"]
    assert view2["runs"][1]["parent_run_id"] == r1["run_id"]
    assert {v["artifact_id"] for v in view2["visualizations"]} == {viz1, viz2}
    assert c2.get(f"/artifacts/{viz1}").status_code == 200
    assert c2.get(f"/replay/{viz1}").json()["hash_chain_ok"] is True


def test_failed_run_keeps_history_and_reports_failure(tmp_path):
    s = _settings(tmp_path)
    good = _good_provider()
    app = create_app(settings=s, harness_factory=lambda: Harness(settings=s, provider=good))
    client = TestClient(app)
    sid = client.post("/sessions").json()["session_id"]
    r1 = client.post(f"/sessions/{sid}/runs", json={"request": "good first chart", "dataset_scope": "ecnu"}).json()
    st1 = _wait(client, r1["run_id"])
    assert st1["status"] == "PASS"
    viz1 = st1["visualization_artifact_ids"][0]

    # Second run in the same session genuinely fails (binder errors, no visualization).
    bad_app = create_app(settings=s, harness_factory=lambda: Harness(settings=s, provider=_failing_provider()))
    bad_client = TestClient(bad_app)
    r2 = bad_client.post(f"/sessions/{sid}/runs", json={"request": "new question that fails", "dataset_scope": "ecnu"}).json()
    st2 = _wait(bad_client, r2["run_id"])
    assert st2["status"] == "FAIL"
    assert st2["failed_steps"] == ["s1"] and "s2" in st2["blocked_steps"]
    assert st2["visualization_artifact_ids"] == []
    assert st2["error_code"]
    assert "PARTIAL RESULT" in st2["report"] and "Run status: FAIL" in st2["report"]
    assert "Deterministic summary: LLM roles blocked" not in st2["report"]

    # The failed run must not inherit or mislabel the previous chart.
    view = bad_client.get(f"/sessions/{sid}").json()
    runs = {r["run_id"]: r for r in view["runs"]}
    assert runs[r2["run_id"]]["status"] == "FAIL"
    assert runs[r2["run_id"]]["visualizations"] == []
    assert runs[r1["run_id"]]["status"] == "PASS"
    assert runs[r1["run_id"]]["visualizations"][0]["artifact_id"] == viz1

    # History keeps the old visualization intact with its original status.
    gallery = bad_client.get(f"/visualizations?session_id={sid}").json()
    assert gallery["total"] == 1
    assert gallery["visualizations"][0]["artifact_id"] == viz1
    assert gallery["visualizations"][0]["run_status"] == "PASS"
    assert bad_client.get(f"/artifacts/{viz1}").status_code == 200


def test_unknown_session_returns_404():
    app = create_app(settings=_settings(Path("/tmp/sciflow-ux-404-unused")))
    client = TestClient(app)
    assert client.get("/sessions/does-not-exist").status_code == 404
