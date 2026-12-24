"""P02 unit tests: dynamic DAG planning, tool safety, revision and credential blocking."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from core.agent.provider import CredentialBlockedProvider, MockProvider, parse_json_object
from core.config import Settings
from core.harness.engine import Harness
from core.harness.state import Capability, Plan, PlanStep, TaskRequest, ToolResult, validate_plan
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


def test_readonly_sql_and_connection_block_external_file_access(tmp_path):
    """REV-006: SQL regex guard plus DuckDB engine lockdown (fail-closed)."""
    for bad in [
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "SELECT * FROM glob('/etc/*')",
        "SELECT * FROM duckdb_settings()",
        "SELECT * FROM parquet_scan('/etc/passwd')",
        "SELECT * FROM '/etc/passwd'",
        "SELECT current_setting('home_directory')",
    ]:
        with pytest.raises(ValueError):
            validate_readonly_sql(bad)

    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    port = runner.execute(
        tool="dataset.query_sql",
        args={"dataset_scope": "sciscinet", "sql": "SELECT COUNT(*) AS n FROM papers"},
        run_id="r1", stage_id="P02", actor="tester",
    )
    assert port.status == "PASS" and port.data["rows"] == [{"n": 70303}]
    # Even bypassing the regex guard, the hardened connection refuses filesystem access and locked settings.
    con = runner._connection("sciscinet")
    with pytest.raises(Exception, match="Permission Error|disabled by configuration"):
        con.execute("SELECT * FROM read_csv_auto('/etc/passwd')").fetchall()
    with pytest.raises(Exception, match="Cannot change configuration option|locked"):
        con.execute("SET enable_external_access=true")
    ecnu = runner._connection("ecnu")
    with pytest.raises(Exception, match="Permission Error|disabled by configuration"):
        ecnu.execute("SELECT * FROM glob('/etc/*')").fetchall()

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


def test_duplicate_failed_sql_is_skipped_and_audited(tmp_path):
    plan = {"goal": "q", "steps": [{"step_id": "s1", "capability": "dataset_query", "instructions": "count works"}]}
    bad = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT missing_col FROM works"}, "rationale": "first try"}
    duplicate = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "select   missing_col  from works;"}, "rationale": "same again"}
    evaluation = {"decision": "revise", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    provider = MockProvider([json.dumps(plan), json.dumps(bad), json.dumps(duplicate), json.dumps(evaluation)])
    harness = Harness(settings=_settings(tmp_path), provider=provider)
    state = harness.run(TaskRequest(session_id="sess-dup", request="count works"))
    assert state.status == "FAIL"
    assert state.failed_steps == ["s1"]
    assert state.error_code == "DUPLICATE_FAILED_QUERY"
    events = harness.logger.read_events()
    executed = [e for e in events if e["event_type"] == "tool.execution_finished" and e["action"] == "dataset.query_sql"]
    assert len(executed) == 1  # identical normalized SQL was not executed a second time
    assert executed[0]["error_code"] == "BinderException"
    assert "missing_col" in executed[0]["error_message"]
    started = [e for e in events if e["event_type"] == "tool.execution_started" and e["action"] == "dataset.query_sql"]
    assert started[0]["metadata"]["args_preview"]["sql"] == "SELECT missing_col FROM works"
    assert any(e["event_type"] == "step.duplicate_failure" and e["error_code"] == "DUPLICATE_FAILED_QUERY" for e in events)
    # Revision feedback sent to the Data Agent must include the previous SQL, error and schema columns.
    retry_prompt = provider.calls[2][1].content
    assert "previous_attempts" in retry_prompt and "schema_hint" in retry_prompt
    assert "missing_col" in retry_prompt and "publication_year" in retry_prompt
    assert "do not repeat" in retry_prompt.lower()


def test_failed_dependency_blocks_downstream_but_independent_step_runs(tmp_path):
    plan = {"goal": "q", "steps": [
        {"step_id": "s1", "capability": "dataset_query", "instructions": "q1", "depends_on": []},
        {"step_id": "s2", "capability": "viz_publish", "instructions": "v", "depends_on": ["s1"]},
        {"step_id": "s3", "capability": "dataset_query", "instructions": "q3", "depends_on": []},
    ]}
    bad1 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT nope_a FROM works"}}
    bad2 = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT nope_b FROM works"}}
    good = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT COUNT(*) AS n FROM works"}}
    evaluation = {"decision": "revise", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    provider = MockProvider([json.dumps(plan), json.dumps(bad1), json.dumps(bad2), json.dumps(good), json.dumps(evaluation)])
    harness = Harness(settings=_settings(tmp_path), provider=provider)
    state = harness.run(TaskRequest(session_id="sess-dep", request="q"))
    assert state.status == "PARTIAL"
    assert state.failed_steps == ["s1"]
    assert "s2" in state.blocked_steps and "s1" in state.blocked_steps["s2"]
    assert state.completed_steps == ["s3"]
    assert state.visualization_artifact_ids == []
    events = harness.logger.read_events()
    blocked = [e for e in events if e["event_type"] == "step.blocked_by_dependency" and e["action"] == "s2"]
    assert len(blocked) == 1 and blocked[0]["error_code"] == "DEPENDENCY_FAILED"
    # No LLM call was made for the blocked visualization step.
    assert not any(e["event_type"] == "llm.call_started" and e["actor"] == "visualization_agent" for e in events)
    assert "Blocked dependent step" in state.report and "s2" in state.report
    assert state.evaluator.criteria["no_unrecovered_error"] is False


def test_artifact_store_never_overwrites_existing_path_and_schema_reinspection_is_unique(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    a = store.put(kind="query_result", relative_path="r/x.json", content=b'{"a":1}', content_type="application/json", producer="t")
    b = store.put(kind="query_result", relative_path="r/x.json", content=b'{"a":2}', content_type="application/json", producer="t")
    assert a["relative_path"] != b["relative_path"]
    assert store.verify(a["artifact_id"]) and store.verify(b["artifact_id"])

    runner = ToolRunner(s, store, logger)
    r1 = runner.execute(tool="dataset.inspect_schema", args={"dataset_scope": "ecnu"}, run_id="r-schema", stage_id="P02", actor="tester")
    r2 = runner.execute(tool="dataset.inspect_schema", args={"dataset_scope": "ecnu", "table": "author_stats"}, run_id="r-schema", stage_id="P02", actor="tester")
    rec1, _ = store.get(r1.artifact_id)
    rec2, _ = store.get(r2.artifact_id)
    assert rec1["relative_path"] != rec2["relative_path"]
    assert store.verify(r1.artifact_id) and store.verify(r2.artifact_id)
    assert len(json.loads((store.root / rec1["relative_path"]).read_text())) > 1
    assert list(json.loads((store.root / rec2["relative_path"]).read_text()).keys()) == ["author_stats"]


def _tiny_graph(runner: ToolRunner) -> str:
    res = runner.execute(
        tool="graph.build",
        args={
            "dataset_scope": "ecnu",
            "node_sql": "SELECT 'n1' AS node_id, 'Alice' AS label, 'F1' AS group UNION ALL SELECT 'n2','Bob','F2'",
            "edge_sql": "SELECT 'n1' AS source, 'n2' AS target, 2 AS weight",
            "max_nodes": 10,
        },
        run_id="r-viz", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS", res.error_message
    return res.artifact_id


def test_viz_placeholder_injection_and_data_mismatch_rejection(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    gid = _tiny_graph(runner)
    ok_html = "<div id='sciflow-visual'></div><script>var DATA = __SCIFLOW_DATA__; console.log(DATA.edges.length);</script>"
    ok = runner.execute(
        tool="viz.publish",
        args={"title": "ok", "engine": "html_standalone", "content": ok_html, "data_artifact_ids": [gid]},
        run_id="r-viz", stage_id="P02", actor="tester",
    )
    assert ok.status == "PASS", ok.error_message
    rec, path = store.get(ok.artifact_id)
    html = path.read_text(encoding="utf-8")
    assert "__SCIFLOW_DATA__" not in html and '"label":"Alice"' in html
    assert rec["metadata"]["validated_graph_artifact_id"] == gid
    assert rec["metadata"]["embedded_edges"] == 1 and rec["metadata"]["embedded_nodes"] == 2

    bad_html = (
        "<div id='sciflow-visual'></div><script>"
        "var DATA = {nodes:[{id:'n1',label:'Alice',group:'F1'},{id:'n2',label:'Bob',group:'F3'}],"
        "edges:[{source:'n1',target:'n2',weight:9},{source:'n2',target:'n9',weight:1}]};"
        "</script>"
    )
    bad = runner.execute(
        tool="viz.publish",
        args={"title": "bad", "engine": "html_standalone", "content": bad_html, "data_artifact_ids": [gid]},
        run_id="r-viz", stage_id="P02", actor="tester",
    )
    assert bad.status == "FAIL" and bad.error_code == "VIZ_DATA_MISMATCH"
    assert "altered label/group" in bad.error_message and "absent from graph artifact" in bad.error_message


def test_dataset_query_step_rejects_non_query_tool(tmp_path):
    harness = Harness(settings=_settings(tmp_path), provider=MockProvider([]))
    step = PlanStep(step_id="s1", capability=Capability.DATASET_QUERY, instructions="query the data")
    wrong = ToolResult(status="PASS", tool="dataset.inspect_schema", artifact_id="a1", data={"schema": {}})
    res = harness._validate_result(step, wrong, "r-test")
    assert res.status == "FAIL" and res.error_code == "CAPABILITY_TOOL_MISMATCH"
    assert "requires dataset.query_sql" in res.error_message and "dataset.inspect_schema" in res.error_message
    right = ToolResult(status="PASS", tool="dataset.query_sql", artifact_id="a2", data={"row_count": 3})
    assert harness._validate_result(step, right, "r-test").status == "PASS"
    missing = ToolResult(status="PASS", tool="dataset.query_sql", artifact_id="a3", data={})
    assert harness._validate_result(step, missing, "r-test").error_code == "MISSING_ROWS"


def test_dataset_scope_notes_guidance_reaches_planner_and_roles(tmp_path):
    plan = {"goal": "annual publication trend", "steps": [
        {"step_id": "s1", "capability": "dataset_query", "instructions": "annual publication trend using complete totals"}]}
    action = {
        "tool": "dataset.query_sql",
        "args": {"dataset_scope": "ecnu", "sql": "SELECT publication_year, total_works FROM publication_year_totals ORDER BY publication_year"},
        "rationale": "complete totals table documented in the dataset notes",
    }
    evaluation = {"decision": "pass", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    provider = MockProvider([json.dumps(plan), json.dumps(action), json.dumps(evaluation), "ok"])
    harness = Harness(settings=_settings(tmp_path), provider=provider)
    state = harness.run(TaskRequest(session_id="sess-notes", request="Show the real annual publication trend"))
    assert state.status == "PASS", state.error_message

    schema_res = harness.tools.execute(tool="dataset.inspect_schema", args={"dataset_scope": "ecnu"}, run_id="r-notes", stage_id="P02", actor="tester")
    assert schema_res.status == "PASS"
    assert "STRATIFIED SAMPLE" in schema_res.data["dataset_notes"]
    assert schema_res.data["schema"]["publication_year_totals"]["notes"]["complete"] is True
    assert schema_res.data["schema"]["works"]["notes"]["complete"] is False

    planner_prompt = "\n".join(m.content for m in provider.calls[0])
    assert "STRATIFIED SAMPLE" in planner_prompt and "publication_year_totals" in planner_prompt
    data_prompt = "\n".join(m.content for m in provider.calls[1])
    assert "STRATIFIED SAMPLE" in data_prompt and "complete" in data_prompt
    evaluator_prompt = "\n".join(m.content for m in provider.calls[2])
    assert "publication_year_totals" in evaluator_prompt and "sample" in evaluator_prompt.lower()

    query_rec = next(r for r in harness.store.records() if r["kind"] == "query_result")
    qdata = json.loads((harness.store.root / query_rec["relative_path"]).read_text(encoding="utf-8"))
    assert qdata["row_count"] == 8
    assert sum(row["total_works"] for row in qdata["rows"]) == 30381


def test_graph_node_truncation_dropping_edges_is_rejected(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    harness = Harness(settings=s, provider=MockProvider([]))
    pairs = [(21 + i, 21 + (i + 1) % 10) for i in range(10)] + [(21, 23), (24, 26), (1, 2)]
    edge_sql = " UNION ALL ".join(f"SELECT 'n{a}' AS source, 'n{b}' AS target, 3 AS weight" for a, b in pairs)
    step = PlanStep(step_id="s1", capability=Capability.GRAPH_BUILD, instructions="build network")

    unordered_nodes = "SELECT 'n' || i AS node_id, 'L' || i AS label, 'G' AS group FROM range(1, 31) t(i)"
    res = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "node_sql": unordered_nodes, "edge_sql": edge_sql, "max_nodes": 5},
        run_id="r-trunc", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS"
    assert res.data["graph_stats"]["nodes_truncated"] is True
    assert res.data["edge_count"] == 1 and res.data["graph_stats"]["candidate_edges"] == 13
    validated = harness._validate_result(step, res, "r-trunc")
    assert validated.status == "FAIL" and validated.error_code == "GRAPH_TRUNCATION_DROPPED_EDGES"
    assert "max_nodes=5" in validated.error_message and "Order node_sql by connectivity" in validated.error_message

    ordered_nodes = (
        "SELECT 'n' || i AS node_id, 'L' || i AS label, 'G' AS group FROM range(1, 31) t(i) "
        "ORDER BY CASE WHEN i BETWEEN 21 AND 30 THEN 0 ELSE 1 END, i"
    )
    res2 = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "node_sql": ordered_nodes, "edge_sql": edge_sql, "max_nodes": 5},
        run_id="r-trunc2", stage_id="P02", actor="tester",
    )
    assert res2.status == "PASS"
    assert res2.data["edge_count"] >= 4
    assert harness._validate_result(step, res2, "r-trunc2").status == "PASS"


def test_graph_reuse_source_preserves_nodes_edges_and_builds_group_hierarchy(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    harness = Harness(settings=s, provider=MockProvider([]))
    step = PlanStep(step_id="s1", capability=Capability.GRAPH_BUILD, instructions="build network")
    node_sql = "SELECT * FROM (VALUES ('a','A','G1'),('b','B','G1'),('c','C','G2')) AS t(node_id,label,\"group\")"
    edge_sql = "SELECT * FROM (VALUES ('a','b',3.0),('b','c',2.0)) AS t(source,target,weight)"
    first = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "node_sql": node_sql, "edge_sql": edge_sql, "max_nodes": 10},
        run_id="r-g1", stage_id="P02", actor="tester",
    )
    assert first.status == "PASS"
    src_id = first.artifact_id

    second = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "source_graph_artifact_id": src_id, "hierarchy_mode": "group"},
        run_id="r-g2", stage_id="P02", actor="tester",
    )
    assert second.status == "PASS"
    assert [n["id"] for n in second.data["nodes"]] == ["a", "b", "c"]
    assert second.data["edges"] == first.data["edges"]
    h = second.data["hierarchy"]
    hids = {r["node_id"] for r in h}
    assert {"root", "group:G1", "group:G2", "a", "b", "c"} == hids
    assert all((not r["parent"]) or r["parent"] in hids for r in h)
    assert second.data["graph_stats"]["reused_source_graph_artifact_id"] == src_id
    assert harness._validate_result(step, second, "r-g2").status == "PASS"
    rec, _ = store.get(second.artifact_id)
    assert rec["parent_artifact_ids"] == [src_id]

    too_small = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "source_graph_artifact_id": src_id, "max_nodes": 2},
        run_id="r-g3", stage_id="P02", actor="tester",
    )
    assert too_small.status == "FAIL" and "SOURCE_GRAPH_TRUNCATION" in too_small.error_message


def test_hierarchy_sql_keeps_ancestors_and_dangling_parents_are_rejected(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    harness = Harness(settings=s, provider=MockProvider([]))
    step = PlanStep(step_id="s1", capability=Capability.GRAPH_BUILD, instructions="build hierarchy")
    node_sql = "SELECT * FROM (VALUES ('a','A','G1'),('b','B','G1')) AS t(node_id,label,\"group\")"
    edge_sql = "SELECT * FROM (VALUES ('a','b',1.0)) AS t(source,target,weight)"
    hierarchy_sql = (
        "SELECT * FROM (VALUES ('root','',0),('field:G1','root',1),('a','field:G1',2),('b','field:G1',2)) "
        "AS t(node_id,parent,level)"
    )
    res = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "node_sql": node_sql, "edge_sql": edge_sql, "hierarchy_sql": hierarchy_sql, "max_nodes": 10},
        run_id="r-h1", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS"
    hids = {r["node_id"] for r in res.data["hierarchy"]}
    assert {"root", "field:G1", "a", "b"} == hids
    assert res.data["graph_stats"]["hierarchy_rows_dropped"] == 0
    assert harness._validate_result(step, res, "r-h1").status == "PASS"

    dangling = res.model_copy(deep=True)
    dangling.data["hierarchy"] = [{"node_id": "a", "parent": "field:G1", "level": 2}]
    checked = harness._validate_result(step, dangling, "r-h2")
    assert checked.status == "FAIL" and checked.error_code == "HIERARCHY_DANGLING_PARENT"


def test_graph_reuse_source_preserves_nodes_edges_and_builds_group_hierarchy(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    harness = Harness(settings=s, provider=MockProvider([]))
    step = PlanStep(step_id="s1", capability=Capability.GRAPH_BUILD, instructions="build network")
    node_sql = "SELECT * FROM (VALUES ('a','A','G1'),('b','B','G1'),('c','C','G2')) AS t(node_id,label,\"group\")"
    edge_sql = "SELECT * FROM (VALUES ('a','b',3.0),('b','c',2.0)) AS t(source,target,weight)"
    first = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "node_sql": node_sql, "edge_sql": edge_sql, "max_nodes": 10},
        run_id="r-g1", stage_id="P02", actor="tester",
    )
    assert first.status == "PASS"
    src_id = first.artifact_id

    second = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "source_graph_artifact_id": src_id, "hierarchy_mode": "group"},
        run_id="r-g2", stage_id="P02", actor="tester",
    )
    assert second.status == "PASS"
    assert [n["id"] for n in second.data["nodes"]] == ["a", "b", "c"]
    assert second.data["edges"] == first.data["edges"]
    h = second.data["hierarchy"]
    hids = {r["node_id"] for r in h}
    assert {"root", "group:G1", "group:G2", "a", "b", "c"} == hids
    assert all((not r["parent"]) or r["parent"] in hids for r in h)
    assert second.data["graph_stats"]["reused_source_graph_artifact_id"] == src_id
    assert harness._validate_result(step, second, "r-g2").status == "PASS"
    rec, _ = store.get(second.artifact_id)
    assert rec["parent_artifact_ids"] == [src_id]

    too_small = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "source_graph_artifact_id": src_id, "max_nodes": 2},
        run_id="r-g3", stage_id="P02", actor="tester",
    )
    assert too_small.status == "FAIL" and "SOURCE_GRAPH_TRUNCATION" in too_small.error_message


def test_hierarchy_sql_keeps_ancestors_and_dangling_parents_are_rejected(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    harness = Harness(settings=s, provider=MockProvider([]))
    step = PlanStep(step_id="s1", capability=Capability.GRAPH_BUILD, instructions="build hierarchy")
    node_sql = "SELECT * FROM (VALUES ('a','A','G1'),('b','B','G1')) AS t(node_id,label,\"group\")"
    edge_sql = "SELECT * FROM (VALUES ('a','b',1.0)) AS t(source,target,weight)"
    hierarchy_sql = (
        "SELECT * FROM (VALUES ('root','',0),('field:G1','root',1),('a','field:G1',2),('b','field:G1',2)) "
        "AS t(node_id,parent,level)"
    )
    res = runner.execute(
        tool="graph.build",
        args={"dataset_scope": "ecnu", "node_sql": node_sql, "edge_sql": edge_sql, "hierarchy_sql": hierarchy_sql, "max_nodes": 10},
        run_id="r-h1", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS"
    hids = {r["node_id"] for r in res.data["hierarchy"]}
    assert {"root", "field:G1", "a", "b"} == hids
    assert res.data["graph_stats"]["hierarchy_rows_dropped"] == 0
    assert harness._validate_result(step, res, "r-h1").status == "PASS"

    dangling = res.model_copy(deep=True)
    dangling.data["hierarchy"] = [{"node_id": "a", "parent": "field:G1", "level": 2}]
    checked = harness._validate_result(step, dangling, "r-h2")
    assert checked.status == "FAIL" and checked.error_code == "HIERARCHY_DANGLING_PARENT"


def test_browser_render_check_rejects_js_error_and_accepts_drawn_chart(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    harness = Harness(settings=s, provider=MockProvider([]))
    step = PlanStep(step_id="s1", capability=Capability.VIZ_PUBLISH, instructions="chart")

    broken = (
        "<div id='sciflow-visual'><h2>Broken chart with long enough body text for the empty-render rule</h2>"
        "<svg id='c'></svg></div><script>function draw(){return null;} draw().x=1;</script>"
    )
    bad = runner.execute(
        tool="viz.publish",
        args={"title": "broken", "engine": "html_standalone", "content": broken, "libs": ["d3@7.9.0"]},
        run_id="r-bad", stage_id="P02", actor="tester",
    )
    assert bad.status == "PASS"
    checked = harness._validate_result(step, bad, "r-bad")
    assert checked.status == "FAIL" and checked.error_code == "VIZ_RUNTIME_ERROR"
    assert "TypeError" in checked.error_message and "d3.hierarchy" in checked.error_message

    good_html = (
        "<div id='sciflow-visual'><h2>Drawn chart</h2><svg id='c' width='200' height='100'></svg></div>"
        "<script>var s=document.createElementNS('http://www.w3.org/2000/svg','circle');"
        "s.setAttribute('r','10');s.setAttribute('cx','20');s.setAttribute('cy','20');"
        "document.getElementById('c').appendChild(s);</script>"
    )
    good = runner.execute(
        tool="viz.publish",
        args={"title": "good", "engine": "html_standalone", "content": good_html, "libs": ["d3@7.9.0"]},
        run_id="r-good", stage_id="P02", actor="tester",
    )
    assert good.status == "PASS"
    checked_good = harness._validate_result(step, good, "r-good")
    assert checked_good.status == "PASS"
    events = harness.logger.read_events()
    checked_events = [e for e in events if e["event_type"] == "viz.render_checked"]
    assert len(checked_events) >= 2
    assert any(e["status"] == "FAIL" and e["error_code"] == "VIZ_RUNTIME_ERROR" for e in checked_events)


def test_browser_render_check_rejects_js_error_and_accepts_drawn_chart(tmp_path):
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    harness = Harness(settings=s, provider=MockProvider([]))
    step = PlanStep(step_id="s1", capability=Capability.VIZ_PUBLISH, instructions="chart")

    broken = (
        "<div id='sciflow-visual'><h2>Broken chart with long enough body text for the empty-render rule</h2>"
        "<svg id='c'></svg></div><script>function draw(){return null;} draw().x=1;</script>"
    )
    bad = runner.execute(
        tool="viz.publish",
        args={"title": "broken", "engine": "html_standalone", "content": broken, "libs": ["d3@7.9.0"]},
        run_id="r-bad", stage_id="P02", actor="tester",
    )
    assert bad.status == "PASS"
    checked = harness._validate_result(step, bad, "r-bad")
    assert checked.status == "FAIL" and checked.error_code == "VIZ_RUNTIME_ERROR"
    assert "TypeError" in checked.error_message and "d3.hierarchy" in checked.error_message

    good_html = (
        "<div id='sciflow-visual'><h2>Drawn chart</h2><svg id='c' width='200' height='100'></svg></div>"
        "<script>var s=document.createElementNS('http://www.w3.org/2000/svg','circle');"
        "s.setAttribute('r','10');s.setAttribute('cx','20');s.setAttribute('cy','20');"
        "document.getElementById('c').appendChild(s);</script>"
    )
    good = runner.execute(
        tool="viz.publish",
        args={"title": "good", "engine": "html_standalone", "content": good_html, "libs": ["d3@7.9.0"]},
        run_id="r-good", stage_id="P02", actor="tester",
    )
    assert good.status == "PASS"
    checked_good = harness._validate_result(step, good, "r-good")
    assert checked_good.status == "PASS"
    events = harness.logger.read_events()
    checked_events = [e for e in events if e["event_type"] == "viz.render_checked"]
    assert len(checked_events) >= 2
    assert any(e["status"] == "FAIL" and e["error_code"] == "VIZ_RUNTIME_ERROR" for e in checked_events)


def test_artifact_context_delivers_small_query_results_complete_and_flags_truncation(tmp_path):
    """REV-005: bounded previews must not silently truncate small tables the viz agent depends on."""
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    res = runner.execute(
        tool="dataset.query_sql",
        args={"dataset_scope": "sciscinet", "sql": "SELECT PaperID, Year, Team_Size FROM papers LIMIT 240"},
        run_id="r-ctx", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS" and res.data["row_count"] == 240
    harness = Harness(settings=s, provider=MockProvider([]))
    ctx = harness._artifact_context([res.artifact_id])
    entry = next(e for e in ctx if e["artifact_id"] == res.artifact_id)
    assert entry["preview_complete"] is True
    assert len(entry["preview"]) == 240 and entry["row_count"] == 240 and "preview_note" not in entry

    truncated = harness._artifact_context([res.artifact_id], full_rows_limit=100)
    t_entry = next(e for e in truncated if e["artifact_id"] == res.artifact_id)
    assert t_entry["preview_complete"] is False
    assert len(t_entry["preview"]) == 30 and "truncated preview" in t_entry["preview_note"]


def test_viz_inline_data_provenance_rejects_fabricated_values_and_accepts_source_values(tmp_path):
    """REV-005: invented series in inline data arrays must fail; verbatim/rounded source values pass."""
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    res = runner.execute(
        tool="dataset.query_sql",
        args={
            "dataset_scope": "sciscinet",
            "sql": (
                "SELECT 'small' AS label, 39317 AS n, CAST(0.004073481167865594 AS DOUBLE) AS mean_disruption "
                "UNION ALL SELECT 'large', 30986, CAST(-0.000746717407257276 AS DOUBLE)"
            ),
        },
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS"
    qid = res.artifact_id

    good_html = (
        "<div id='sciflow-visual'></div><script>"
        "var M2 = ["
        "{\"label\":\"small\",\"n\":39317,\"mean_disruption\":0.004073481167865594},"
        "{\"label\":\"large\",\"n\":30986,\"mean_disruption\":-0.000746717407257276, \"share\":0.5593}"
        "];</script>"
    )
    # 0.5593 is not in the artifact: must fail rather than accept a hand-computed share
    bad_share = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": good_html, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert bad_share.status == "FAIL" and bad_share.error_code == "VIZ_DATA_UNVERIFIED"
    assert "M2" in bad_share.error_message and "share" not in bad_share.error_message

    good_verbatim = (
        "<div id='sciflow-visual'></div><script>"
        "var M2 = ["
        "{\"label\":\"small\",\"n\":39317,\"mean_disruption\":0.004073481167865594},"
        "{\"label\":\"large\",\"n\":30986,\"mean_disruption\":-0.000746717407257276, \"rounded\":0.0041}"
        "];"
        "</script>"
    )
    ok = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": good_verbatim, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert ok.status == "PASS", ok.error_message
    rec, _ = store.get(ok.artifact_id)
    assert rec["metadata"]["inline_data_arrays_checked"] >= 1
    assert rec["metadata"]["inline_data_provenance_artifact_ids"] == [qid]

    fabricated = (
        "<div id='sciflow-visual'></div><script>"
        "var R4 = ["
        "{\"doctype\":\"article\",\"small_n\":30000,\"small_mean\":0.0045,\"large_n\":25000,\"large_mean\":-0.0008},"
        "{\"doctype\":\"review\",\"small_n\":2000,\"small_mean\":0.002,\"large_n\":1500,\"large_mean\":-0.0005}"
        "];</script>"
    )
    fabricated_res = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": fabricated, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert fabricated_res.status == "FAIL" and fabricated_res.error_code == "VIZ_DATA_UNVERIFIED"
    assert "R4" in fabricated_res.error_message and "8 of 8 numeric" in fabricated_res.error_message

    no_source = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": good_verbatim},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert no_source.status == "FAIL" and no_source.error_code == "VIZ_DATA_UNVERIFIED"

    good_object = (
        "<div id='sciflow-visual'></div><script>"
        "var DATA = {v1: {n: [39317, 30986]}, v2: {small: {n:39317, mean_disruption:0.004073481167865594}}}; "
        "var total = 39317;</script>"
    )
    ok_obj = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": good_object, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert ok_obj.status == "PASS", ok_obj.error_message

    bad_object = (
        "<div id='sciflow-visual'></div><script>"
        "var DATA = {v1: {n: [39317, 30986]}, v2: {small: {n:39317, mean_disruption:0.0045}, "
        "large: {n:30986, mean_disruption:-0.0008}}}; </script>"
    )
    bad_obj = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": bad_object, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert bad_obj.status == "FAIL" and bad_obj.error_code == "VIZ_DATA_UNVERIFIED"
    assert "object 'DATA'" in bad_obj.error_message


def test_artifact_context_delivers_small_query_results_complete_and_flags_truncation(tmp_path):
    """REV-005: bounded previews must not silently truncate small tables the viz agent depends on."""
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    res = runner.execute(
        tool="dataset.query_sql",
        args={"dataset_scope": "sciscinet", "sql": "SELECT PaperID, Year, Team_Size FROM papers LIMIT 240"},
        run_id="r-ctx", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS" and res.data["row_count"] == 240
    harness = Harness(settings=s, provider=MockProvider([]))
    ctx = harness._artifact_context([res.artifact_id])
    entry = next(e for e in ctx if e["artifact_id"] == res.artifact_id)
    assert entry["preview_complete"] is True
    assert len(entry["preview"]) == 240 and entry["row_count"] == 240 and "preview_note" not in entry

    truncated = harness._artifact_context([res.artifact_id], full_rows_limit=100)
    t_entry = next(e for e in truncated if e["artifact_id"] == res.artifact_id)
    assert t_entry["preview_complete"] is False
    assert len(t_entry["preview"]) == 30 and "truncated preview" in t_entry["preview_note"]


def test_viz_inline_data_provenance_rejects_fabricated_values_and_accepts_source_values(tmp_path):
    """REV-005: invented series in inline data arrays must fail; verbatim/rounded source values pass."""
    s = _settings(tmp_path)
    logger = EventLogger(s.runtime_root / "events.jsonl")
    store = ArtifactStore(s.runtime_root / "artifacts")
    runner = ToolRunner(s, store, logger)
    res = runner.execute(
        tool="dataset.query_sql",
        args={
            "dataset_scope": "sciscinet",
            "sql": (
                "SELECT 'small' AS label, 39317 AS n, CAST(0.004073481167865594 AS DOUBLE) AS mean_disruption "
                "UNION ALL SELECT 'large', 30986, CAST(-0.000746717407257276 AS DOUBLE)"
            ),
        },
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert res.status == "PASS"
    qid = res.artifact_id

    good_html = (
        "<div id='sciflow-visual'></div><script>"
        "var M2 = ["
        "{\"label\":\"small\",\"n\":39317,\"mean_disruption\":0.004073481167865594},"
        "{\"label\":\"large\",\"n\":30986,\"mean_disruption\":-0.000746717407257276, \"share\":0.5593}"
        "];</script>"
    )
    # 0.5593 is not in the artifact: must fail rather than accept a hand-computed share
    bad_share = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": good_html, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert bad_share.status == "FAIL" and bad_share.error_code == "VIZ_DATA_UNVERIFIED"
    assert "M2" in bad_share.error_message and "share" not in bad_share.error_message

    good_verbatim = (
        "<div id='sciflow-visual'></div><script>"
        "var M2 = ["
        "{\"label\":\"small\",\"n\":39317,\"mean_disruption\":0.004073481167865594},"
        "{\"label\":\"large\",\"n\":30986,\"mean_disruption\":-0.000746717407257276, \"rounded\":0.0041}"
        "];"
        "</script>"
    )
    ok = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": good_verbatim, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert ok.status == "PASS", ok.error_message
    rec, _ = store.get(ok.artifact_id)
    assert rec["metadata"]["inline_data_arrays_checked"] >= 1
    assert rec["metadata"]["inline_data_provenance_artifact_ids"] == [qid]

    fabricated = (
        "<div id='sciflow-visual'></div><script>"
        "var R4 = ["
        "{\"doctype\":\"article\",\"small_n\":30000,\"small_mean\":0.0045,\"large_n\":25000,\"large_mean\":-0.0008},"
        "{\"doctype\":\"review\",\"small_n\":2000,\"small_mean\":0.002,\"large_n\":1500,\"large_mean\":-0.0005}"
        "];</script>"
    )
    fabricated_res = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": fabricated, "data_artifact_ids": [qid]},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert fabricated_res.status == "FAIL" and fabricated_res.error_code == "VIZ_DATA_UNVERIFIED"
    assert "R4" in fabricated_res.error_message and "8 of 8 numeric" in fabricated_res.error_message

    no_source = runner.execute(
        tool="viz.publish",
        args={"title": "t", "engine": "html_standalone", "content": good_verbatim},
        run_id="r-prov", stage_id="P02", actor="tester",
    )
    assert no_source.status == "FAIL" and no_source.error_code == "VIZ_DATA_UNVERIFIED"


def test_unparseable_role_response_revises_without_aborting_run(tmp_path):
    """A non-JSON/truncated role response must consume a retry and revise, not abort the run."""
    plan = {"goal": "count", "steps": [{"step_id": "s1", "capability": "dataset_query", "instructions": "count works"}]}
    good = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT COUNT(*) AS n FROM works"}, "rationale": "count"}
    evaluation = {"decision": "pass", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    provider = MockProvider([json.dumps(plan), "truncated response without json {", json.dumps(good), json.dumps(evaluation), "ok"])
    harness = Harness(settings=_settings(tmp_path), provider=provider)
    state = harness.run(TaskRequest(session_id="sess-bad-json", request="count works"))
    assert state.status == "PASS", state.error_message
    assert state.attempts["s1"] == 2
    events = harness.logger.read_events()
    assert any(e.get("error_code") == "BAD_ROLE_OUTPUT" and e["event_type"] == "step.revise" for e in events)


def test_unparseable_role_response_revises_without_aborting_run(tmp_path):
    """A non-JSON/truncated role response must consume a retry and revise, not abort the run."""
    plan = {"goal": "count", "steps": [{"step_id": "s1", "capability": "dataset_query", "instructions": "count works"}]}
    good = {"tool": "dataset.query_sql", "args": {"dataset_scope": "ecnu", "sql": "SELECT COUNT(*) AS n FROM works"}, "rationale": "count"}
    evaluation = {"decision": "pass", "criteria": {}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
    provider = MockProvider([json.dumps(plan), "truncated response without json {", json.dumps(good), json.dumps(evaluation), "ok"])
    harness = Harness(settings=_settings(tmp_path), provider=provider)
    state = harness.run(TaskRequest(session_id="sess-bad-json", request="count works"))
    assert state.status == "PASS", state.error_message
    assert state.attempts["s1"] == 2
    events = harness.logger.read_events()
    assert any(e.get("error_code") == "BAD_ROLE_OUTPUT" and e["event_type"] == "step.revise" for e in events)
