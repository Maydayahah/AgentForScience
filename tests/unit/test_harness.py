"""P02 unit tests: dynamic DAG planning, tool safety, revision and credential blocking."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from core.agent.provider import CredentialBlockedProvider, MockProvider, parse_json_object
from core.config import Settings
from core.harness.engine import Harness
from core.harness.state import Capability, Plan, PlanStep, TaskRequest, validate_plan
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger
from core.tools.catalog import ToolRunner, validate_readonly_sql


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        llm_base_url="https://api.openai.com/v1",
        llm_api_key="",
        llm_model="mock-v1",
        llm_provider="deterministic_mock",
        runtime_root=tmp_path / "runtime",
        data_root=Path(__file__).resolve().parents[2] / "datasets" / "raw",
        sandbox_mode="fail_closed",
        execution_timeout_s=20,
        max_retries=1,
    )


def test_parse_json_object_tolerates_fences_and_trailing_text():
    assert parse_json_object('{"a": "}"} trailing comments {not json}') == {"a": "}"}
    assert parse_json_object('```json\n{"tool": "dataset.query_sql", "args": {"sql": "SELECT {1}"}}\n```\nNote: ok') == {
        "tool": "dataset.query_sql", "args": {"sql": "SELECT {1}"}
    }


def test_plan_schema_and_dag_validation():
    good = Plan(
        goal="analyze",
        steps=[
            PlanStep(step_id="s1", capability=Capability.DATASET_QUERY, instructions="q"),
            PlanStep(step_id="s2", capability=Capability.VIZ_PUBLISH, instructions="v", depends_on=["s1"]),
        ],
    )
    assert validate_plan(good) is None
    with pytest.raises(ValueError, match="unknown dependency"):
        validate_plan(Plan(goal="bad", steps=[PlanStep(step_id="s1", capability=Capability.DATASET_QUERY, instructions="q", depends_on=["missing"])]))
    with pytest.raises(ValueError, match="cycle"):
        validate_plan(Plan(goal="bad", steps=[
            PlanStep(step_id="s1", capability=Capability.DATASET_QUERY, instructions="q", depends_on=["s2"]),
            PlanStep(step_id="s2", capability=Capability.VIZ_PUBLISH, instructions="v", depends_on=["s1"]),
        ]))
    with pytest.raises(ValidationError):
        PlanStep(step_id="x", capability="unknown_capability", instructions="x")


def test_sql_and_html_safety_guards(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    for bad in ["DROP TABLE works", "SELECT 1; SELECT 2", "SELECT * FROM read_csv('/etc/passwd')", "PRAGMA version"]:
        with pytest.raises(ValueError):
            validate_readonly_sql(bad)
    assert validate_readonly_sql("SELECT publication_year, COUNT(*) AS n FROM works GROUP BY 1") .startswith("SELECT")

    blocked = runner.execute(tool="code.execute_untrusted", args={"code": "print(1)"}, run_id="r1", stage_id="P02", actor="tester")
    assert blocked.status == "BLOCKED" and blocked.error_code == "SANDBOX_UNAVAILABLE"
    bad_viz = runner.execute(
        tool="viz.publish",
        args={"title": "x", "engine": "html_standalone", "content": "<div id='sciflow-visual'><script src='https://evil.example/x.js'></script></div>"},
        run_id="r1", stage_id="P02", actor="tester",
    )
    assert bad_viz.status == "FAIL"

    assert runner.execute(tool="catalog.capabilities", args={}, run_id="r1", stage_id="P02", actor="tester").status == "PASS"


def test_dynamic_mock_harness_real_sql_and_visualization(tmp_path):
    plan = {
        "goal": "describe annual publication counts",
        "steps": [
            {"step_id": "s1", "capability": "dataset_query", "instructions": "count works by year", "depends_on": []},
            {"step_id": "s2", "capability": "viz_publish", "instructions": "visualize annual counts", "depends_on": ["s1"]},
        ],
        "planner_rationale": "dynamic plan derived from request",
    }
    sql_action = {
        "tool": "dataset.query_sql",
        "args": {"dataset_scope": "ecnu", "sql": "SELECT publication_year, COUNT(*) AS n FROM works GROUP BY publication_year ORDER BY publication_year"},
        "rationale": "real annual aggregation",
    }
    viz_html = (
        "<div id='sciflow-visual'><h2>Annual works</h2><svg id='c'></svg></div>"
        "<script>const rows=[[2015,120],[2016,120]];document.getElementById('c').setAttribute('data-n',rows.length);</script>"
    )
    viz_action = {
        "tool": "viz.publish",
        "args": {"title": "Annual works", "engine": "html_standalone", "content": viz_html, "libs": ["d3@7.9.0"], "required_interactions": ["hover"]},
        "rationale": "interactive bar chart",
    }
    evaluation = {"decision": "pass", "criteria": {"grounded": True}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    provider = MockProvider([json.dumps(plan), json.dumps(sql_action), json.dumps(viz_action), json.dumps(evaluation), "Real evidence summary."])
    harness = Harness(settings=_settings(tmp_path), provider=provider)
    state = harness.run(TaskRequest(session_id="sess-1", request="Show annual publication counts"), stage_id="P02")
    assert state.status == "PASS", state.error_message
    assert state.completed_steps == ["s1", "s2"]
    assert len(state.visualization_artifact_ids) == 1
    assert state.evaluator.decision == "pass"
    assert "Real evidence summary" in state.report

    rec, path = harness.store.get(state.visualization_artifact_ids[0])
    assert harness.store.verify(rec["artifact_id"])
    html = path.read_text(encoding="utf-8")
    assert "Content-Security-Policy" in html and "d3js.org v7.9.0" in html
    # Verify the SQL artifact really contains 8 annual counts of 120.
    query_rec = next(r for r in harness.store.records() if r["kind"] == "query_result")
    qdata = json.loads((harness.store.root / query_rec["relative_path"]).read_text(encoding="utf-8"))
    assert qdata["row_count"] == 8
    assert all(row["n"] == 120 for row in qdata["rows"])
    # All provider calls are logged with distinct roles.
    events = harness.logger.read_events()
    assert any(e["actor"] == "planner_agent" for e in events)
    assert any(e["actor"] == "data_agent" for e in events)
    assert any(e["actor"] == "visualization_agent" for e in events)
    assert any(e["actor"] == "evaluator_agent" for e in events)
    assert any(e["actor"] == "reporter_agent" for e in events)


def test_revision_on_tool_failure_then_success(tmp_path):
    plan = {"goal": "q", "steps": [{"step_id": "s1", "capability": "dataset_query", "instructions": "query"}]}
    bad_action = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT missing_column FROM works"}, "rationale": "first try"}
    good_action = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT COUNT(*) AS n FROM works"}, "rationale": "revised"}
    evaluation = {"decision": "pass", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    provider = MockProvider([json.dumps(plan), json.dumps(bad_action), json.dumps(good_action), json.dumps(evaluation), "ok"])
    harness = Harness(settings=_settings(tmp_path), provider=provider)
    state = harness.run(TaskRequest(session_id="sess-2", request="count works"))
    assert state.status == "PASS"
    assert state.attempts["s1"] == 2
    events = harness.logger.read_events()
    assert any(e["event_type"] == "step.revise" for e in events)
    assert any(e["event_type"] == "tool.execution_finished" and e["status"] == "FAIL" for e in events)


def test_blocked_real_llm_state_is_explicit(tmp_path):
    harness = Harness(settings=_settings(tmp_path), provider=CredentialBlockedProvider())
    state = harness.run(TaskRequest(session_id="sess-3", request="anything"))
    assert state.status == "BLOCKED"
    assert state.error_code == "BLOCKED_LLM_CREDENTIALS"
