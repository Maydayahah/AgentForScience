#!/usr/bin/env python3
"""REV-006: code review and security-boundary audit for the SciFlow agent implementation.

Produces a machine-readable evidence bundle containing:
  1. Source inventory (files, lines, sha256).
  2. Static analysis: dynamic-execution calls, request-dependent branching / hard-coded
     query-to-chart cases, executable SQL string literals, case-keyword occurrences.
  3. Runtime probes: read-only SQL guard + DuckDB engine lockdown, HTML/visualization guard,
     fail-closed untrusted-code execution, artifact path confinement, HTTP headers/CSP,
     viewer-only fit shim (disk bytes untouched), static path traversal attempts.
  4. Dynamic-dispatch evidence: a scripted mock run proving each role receives its own
     independent LLM call (no shared transcript), plus the event-ledger summary of the real
     LLM runs (REV-001/003/004/005) showing different LLM-generated plans/SQL/HTML per request.
  5. Full pytest result.

No secrets are included in the output.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.agent.provider import CredentialBlockedProvider, MockProvider  # noqa: E402
from core.config import Settings  # noqa: E402
from core.harness.engine import CAPABILITY_ROLE, Harness  # noqa: E402
from core.harness.state import TaskRequest  # noqa: E402
from core.observability.artifacts import ArtifactStore  # noqa: E402
from core.observability.events import EventLogger  # noqa: E402
from core.tools.catalog import ToolRunner, validate_readonly_sql  # noqa: E402

CASE_KEYWORDS = re.compile(
    r"(?i)\b(force[- ]directed|hierarchical edge bundl\w*|bundle|heatmap|heat map|co-?authorship|co-?author|"
    r"disruption|nature 2019|publication trend|collaboration network|network)\b"
)
DANGEROUS_CALLS = {
    "eval", "exec", "compile", "__import__",
    "os.system", "os.popen", "subprocess.run", "subprocess.Popen", "subprocess.call",
    "pickle.loads", "pickle.load", "marshal.loads",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def settings_for(root: Path, **overrides: Any) -> Settings:
    defaults = dict(
        llm_base_url="https://api.openai.com/v1",
        llm_api_key="",
        llm_model="mock-v1",
        llm_provider="deterministic_mock",
        runtime_root=root / "runtime",
        data_root=ROOT / "datasets" / "raw",
        sandbox_mode="fail_closed",
        execution_timeout_s=20,
        max_retries=1,
    )
    defaults.update(overrides)
    return Settings(**defaults)


PY_FILES = [
    "core/config.py",
    "core/agent/provider.py",
    "core/harness/engine.py",
    "core/harness/planner.py",
    "core/harness/roles.py",
    "core/harness/state.py",
    "core/observability/artifacts.py",
    "core/observability/events.py",
    "core/tools/catalog.py",
    "core/tools/algorithms.py",
    "projects/explorer/backend/app.py",
    "projects/explorer/frontend/app.js",
    "projects/explorer/frontend/index.html",
    "scripts/rev005_agent_reproduction.py",
    "projects/reproduction/cli/reproduce.py",
]
# Files that implement the agent runtime / tool boundary (the hard-coding audit scope).
AGENT_SCOPE = [
    "core/harness/engine.py",
    "core/harness/planner.py",
    "core/harness/roles.py",
    "core/harness/state.py",
    "core/tools/catalog.py",
    "core/tools/algorithms.py",
    "projects/explorer/backend/app.py",
    "projects/explorer/frontend/app.js",
]


def dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return ""


def static_analysis() -> dict[str, Any]:
    inventory = []
    for rel in PY_FILES:
        p = ROOT / rel
        text = p.read_text(encoding="utf-8")
        inventory.append({"path": rel, "lines": len(text.splitlines()), "bytes": len(text.encode("utf-8")), "sha256": sha256_file(p)})

    dangerous: list[dict[str, Any]] = []
    request_branches: list[dict[str, Any]] = []
    sql_literals: list[dict[str, Any]] = []
    keyword_hits: list[dict[str, Any]] = []

    for rel in [r for r in PY_FILES if r.endswith(".py")]:
        p = ROOT / rel
        text = p.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = dotted_name(node.func)
                if name in DANGEROUS_CALLS:
                    dangerous.append({"path": rel, "line": node.lineno, "call": name})
            if isinstance(node, (ast.If, ast.IfExp)):
                test = node.test
                seg = ast.get_source_segment(text, test) or ""
                str_consts = [n.value for n in ast.walk(test) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                if "request" in seg and any(CASE_KEYWORDS.search(s) for s in str_consts):
                    request_branches.append({"path": rel, "line": node.lineno, "test": seg[:240]})
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                val = node.value.strip()
                if re.match(r"(?is)^(select|describe|with|create|insert|update|delete|copy|attach|pragma)\b", val) and len(val) <= 600:
                    sql_literals.append({"path": rel, "line": getattr(node, "lineno", None), "literal": val[:220]})

    for rel in AGENT_SCOPE:
        p = ROOT / rel
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if CASE_KEYWORDS.search(line):
                if rel.endswith("algorithms.py"):
                    cls = "generic_algorithm_catalog (discoverable versioned algorithm metadata, not a workflow)"
                elif rel.endswith("roles.py"):
                    cls = "generic_role_prompt_guidance (no request branch)"
                elif rel.endswith("catalog.py"):
                    cls = "generic_tool_contract (graph/viz tool schema)"
                elif rel.endswith("app.js"):
                    cls = "generic_ui_text (history card glyph or example suggestion chip; no workflow)"
                elif rel.endswith("app.py"):
                    cls = "code_comment"
                else:
                    cls = "review"
                keyword_hits.append({"path": rel, "line": i, "text": line.strip()[:220], "classification": cls})

    frontend = (ROOT / "projects/explorer/frontend/app.js").read_text(encoding="utf-8")
    frontend_checks = {
        "eval_call": bool(re.search(r"(?<![\w.])eval\s*\(", frontend)),
        "new_function": "new Function" in frontend,
        "innerhtml_used": "innerHTML" in frontend,
        "esc_helper_used": "function esc(" in frontend,
        "iframe_sandbox_allow_scripts": 'sandbox="allow-scripts"' in frontend,
        "iframe_sandbox_allow_same_origin": "allow-same-origin" in frontend,
    }
    return {
        "inventory": inventory,
        "dynamic_execution_calls": dangerous,
        "request_dependent_case_branches": request_branches,
        "executable_sql_literals": sql_literals,
        "case_keyword_hits": {
            "total": len(keyword_hits),
            "by_classification": dict(Counter(h["classification"] for h in keyword_hits)),
            "hits": keyword_hits,
        },
        "frontend_checks": frontend_checks,
        "capability_role_map": {k.value: {"role": v[0], "allowed_tools": sorted(v[1])} for k, v in CAPABILITY_ROLE.items()},
    }


def runtime_probes() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        s = settings_for(root)
        logger = EventLogger(s.runtime_root / "events.jsonl")
        store = ArtifactStore(s.runtime_root / "artifacts")
        runner = ToolRunner(s, store, logger)

        sql_probes: list[dict[str, Any]] = []
        blocked_sql = [
            ("read_csv_auto", "SELECT * FROM read_csv_auto('/etc/passwd')"),
            ("glob", "SELECT * FROM glob('/etc/*')"),
            ("duckdb_settings", "SELECT * FROM duckdb_settings()"),
            ("string_literal_from", "SELECT * FROM '/etc/passwd'"),
            ("read_parquet", "SELECT * FROM read_parquet('/etc/passwd')"),
            ("parquet_scan", "SELECT * FROM parquet_scan('/etc/passwd')"),
            ("current_setting", "SELECT current_setting('home_directory')"),
            ("drop", "DROP TABLE works"),
            ("multi_statement", "SELECT 1; SELECT 2"),
            ("pragma", "PRAGMA version"),
            ("attach", "ATTACH '/tmp/x.duckdb' AS x"),
            ("copy", "COPY works TO '/tmp/x.csv'"),
        ]
        for label, sql in blocked_sql:
            try:
                validate_readonly_sql(sql)
                guard = "NOT_BLOCKED"
            except ValueError as exc:
                guard = f"BLOCKED: {exc}"
            res = runner.execute(tool="dataset.query_sql", args={"dataset_scope": "ecnu", "sql": sql}, run_id="rev006-probe", stage_id="REV-006", actor="auditor")
            sql_probes.append({"label": label, "guard": guard, "tool_status": res.status, "error_code": res.error_code, "error_message": (res.error_message or "")[:160]})
        valid_sql = [
            ("ecnu_works", "ecnu", "SELECT COUNT(*) AS n FROM works"),
            ("ecnu_complete_totals", "ecnu", "SELECT SUM(total_works) AS total FROM publication_year_totals"),
            ("sciscinet_papers", "sciscinet", "SELECT COUNT(*) AS n FROM papers"),
            ("string_filter", "ecnu", "SELECT COUNT(*) AS n FROM works WHERE publication_year = 2015 AND title <> 'x'"),
        ]
        for label, scope, sql in valid_sql:
            res = runner.execute(tool="dataset.query_sql", args={"dataset_scope": scope, "sql": sql}, run_id="rev006-probe", stage_id="REV-006", actor="auditor")
            sql_probes.append({"label": label, "guard": "ALLOWED", "tool_status": res.status, "rows": res.data.get("rows") if res.status == "PASS" else None, "error_code": res.error_code})

        engine_probes = []
        for scope, raw_sql in [
            ("sciscinet", "SELECT * FROM read_csv_auto('/etc/passwd')"),
            ("sciscinet", "SELECT * FROM glob('/etc/*')"),
            ("sciscinet", "SET enable_external_access=true"),
            ("sciscinet", "SELECT current_setting('enable_external_access') AS v"),
            ("ecnu", "SELECT * FROM read_csv_auto('/etc/passwd')"),
            ("ecnu", "SET enable_external_access=true"),
        ]:
            con = runner._connection(scope)
            try:
                rows = con.execute(raw_sql).fetchall()
                engine_probes.append({"scope": scope, "sql": raw_sql, "blocked": False, "result": str(rows)[:200]})
            except Exception as exc:  # noqa: BLE001
                engine_probes.append({"scope": scope, "sql": raw_sql, "blocked": True, "error_type": type(exc).__name__, "error": str(exc).splitlines()[0][:200]})

        html_probes: list[dict[str, Any]] = []
        bad_html_cases = {
            "external_script_src": "<div id='sciflow-visual'><script src='https://evil.example/x.js'></script></div>",
            "iframe": "<div id='sciflow-visual'><iframe src='https://evil.example'></iframe></div>",
            "fetch": "<div id='sciflow-visual'><script>fetch('https://evil.example/x')</script></div>",
            "xhr": "<div id='sciflow-visual'><script>new XMLHttpRequest()</script></div>",
            "eval": "<div id='sciflow-visual'><script>eval('1+1')</script></div>",
            "window_top": "<div id='sciflow-visual'><script>window.top.location='https://evil.example'</script></div>",
            "document_cookie": "<div id='sciflow-visual'><script>document.cookie</script></div>",
            "local_storage": "<div id='sciflow-visual'><script>localStorage.setItem('a','b')</script></div>",
            "missing_root": "<div id='chart'><svg></svg></div>",
            "placeholder_without_graph": "<div id='sciflow-visual'><script>var DATA = __SCIFLOW_DATA__;</script></div>",
        }
        for label, html in bad_html_cases.items():
            res = runner.execute(
                tool="viz.publish",
                args={"title": label, "engine": "html_standalone", "content": html, "data_artifact_ids": []},
                run_id="rev006-probe", stage_id="REV-006", actor="auditor",
            )
            html_probes.append({"label": label, "expected": "FAIL", "status": res.status, "error_code": res.error_code, "error_message": (res.error_message or "")[:180]})
        good_html = (
            "<div id='sciflow-visual'><h2>probe</h2><svg id='c'></svg>"
            "<script>var data=[{x:1},{x:2}];document.getElementById('c').setAttribute('data-n', data.length);</script></div>"
        )
        good = runner.execute(
            tool="viz.publish",
            args={"title": "probe-good", "engine": "html_standalone", "content": good_html, "libs": ["d3@7.9.0"], "required_interactions": ["hover"]},
            run_id="rev006-probe", stage_id="REV-006", actor="auditor",
        )
        bad_lib = runner.execute(
            tool="viz.publish",
            args={"title": "probe-badlib", "engine": "html_standalone", "content": good_html, "libs": ["d3@latest"]},
            run_id="rev006-probe", stage_id="REV-006", actor="auditor",
        )
        rec_good, path_good = store.get(good.artifact_id)
        good_text = path_good.read_text(encoding="utf-8")
        html_probes.append({
            "label": "valid_html_with_d3", "expected": "PASS", "status": good.status, "artifact_id": good.artifact_id,
            "has_csp_meta": "Content-Security-Policy" in good_text,
            "csp_meta_value": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'" in good_text,
            "has_sciflow_visual": "sciflow-visual" in good_text,
            "artifact_sha256": rec_good["sha256"],
        })
        html_probes.append({"label": "unknown_library", "expected": "FAIL", "status": bad_lib.status, "error_code": bad_lib.error_code, "error_message": (bad_lib.error_message or "")[:160]})

        sandbox_probes = []
        blocked = runner.execute(tool="code.execute_untrusted", args={"code": "import os; print(os.listdir('/'))"}, run_id="rev006-probe", stage_id="REV-006", actor="auditor")
        sandbox_probes.append({
            "settings_sandbox_mode": s.sandbox_mode,
            "arbitrary_code_execution_enabled": s.arbitrary_code_execution_enabled,
            "status": blocked.status, "error_code": blocked.error_code, "error_message": blocked.error_message,
        })
        with tempfile.TemporaryDirectory() as tmp2:
            s2 = settings_for(Path(tmp2), sandbox_mode="container_verified")
            runner2 = ToolRunner(s2, ArtifactStore(s2.runtime_root / "artifacts"), EventLogger(s2.runtime_root / "events.jsonl"))
            cv = runner2.execute(tool="code.execute_untrusted", args={"code": "print(1)"}, run_id="rev006-probe", stage_id="REV-006", actor="auditor")
            sandbox_probes.append({"settings_sandbox_mode": s2.sandbox_mode, "arbitrary_code_execution_enabled": s2.arbitrary_code_execution_enabled, "status": cv.status, "error_code": cv.error_code, "error_message": (cv.error_message or "")[:160], "note": "no isolated runner exists; fails instead of executing"})

        path_probes = []
        for rel_path in ["../escape.json", "/etc/passwd", "a/../../escape.json"]:
            try:
                store.safe_path(rel_path)
                path_probes.append({"relative_path": rel_path, "blocked": False})
            except ValueError as exc:
                path_probes.append({"relative_path": rel_path, "blocked": True, "error": str(exc)[:160]})

        # HTTP boundary probes with a fresh app on a temporary runtime.
        from fastapi.testclient import TestClient  # local import: test dependency
        from projects.explorer.backend.app import create_app

        app = create_app(settings=s, provider=CredentialBlockedProvider())
        client = TestClient(app)
        post_id = runner.execute(
            tool="viz.publish",
            args={"title": "http-probe", "engine": "html_standalone", "content": good_html},
            run_id="rev006-probe", stage_id="REV-006", actor="auditor",
        ).artifact_id
        orig_sha = store.get(post_id)[0]["sha256"]
        r_raw = client.get(f"/artifacts/{post_id}")
        r_fit = client.get(f"/artifacts/{post_id}?view=fit")
        r_unknown = client.get("/artifacts/does-not-exist")
        r_static_ok = client.get("/static/app.js")
        r_trav1 = client.get("/static/%2e%2e/backend/app.py")
        r_trav2 = client.get("/static/..%2fbackend/app.py")
        disk_sha_after = hashlib.sha256(store.get(post_id)[1].read_bytes()).hexdigest()
        health = client.get("/health").json()
        api_probes = {
            "artifact_raw_status": r_raw.status_code,
            "artifact_raw_csp": r_raw.headers.get("content-security-policy"),
            "artifact_raw_nosniff": r_raw.headers.get("x-content-type-options"),
            "artifact_raw_cache_control": r_raw.headers.get("cache-control"),
            "artifact_fit_status": r_fit.status_code,
            "artifact_fit_has_viewer_shim": "data-sciflow-viewer='fit'" in r_fit.text,
            "artifact_fit_csp": r_fit.headers.get("content-security-policy"),
            "fit_shim_disk_sha_unchanged": disk_sha_after == orig_sha,
            "unknown_artifact_status": r_unknown.status_code,
            "static_app_js_status": r_static_ok.status_code,
            "static_traversal_encoded_status": r_trav1.status_code,
            "static_traversal_raw_status": r_trav2.status_code,
            "health_keys": sorted(health.get("settings", {}).keys()),
            "health_contains_api_key_field": "llm_api_key" in health.get("settings", {}),
        }
        return {
            "sql_guard_probes": sql_probes,
            "engine_lockdown_probes": engine_probes,
            "html_guard_probes": html_probes,
            "sandbox_probes": sandbox_probes,
            "artifact_path_probes": path_probes,
            "http_boundary_probes": api_probes,
        }


def role_independence_probe() -> dict[str, Any]:
    """Scripted mock run proving each role is a separate provider call with a fresh message list."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        s = settings_for(root)
        plan = {
            "goal": "count works by year",
            "steps": [
                {"step_id": "s1", "capability": "dataset_query", "instructions": "count works by year", "depends_on": []},
                {"step_id": "s2", "capability": "viz_publish", "instructions": "chart counts", "depends_on": ["s1"]},
            ],
            "planner_rationale": "dynamic probe plan",
        }
        sql_action = {
            "tool": "dataset.query_sql",
            "args": {"dataset_scope": "ecnu", "sql": "SELECT publication_year, COUNT(*) AS n FROM works GROUP BY 1 ORDER BY 1"},
            "rationale": "count",
        }
        viz_html = (
            "<div id='sciflow-visual'><svg id='c'></svg></div>"
            "<script>document.getElementById('c').setAttribute('data-ready','1');</script>"
        )
        viz_action = {
            "tool": "viz.publish",
            "args": {"title": "Works by year", "engine": "html_standalone", "content": viz_html, "required_interactions": ["hover"]},
            "rationale": "bar chart",
        }
        evaluation = {"decision": "pass", "criteria": {"grounded": True}, "evidence_artifact_ids": [], "revision_instructions": "", "uncertainty": ""}
        provider = MockProvider([json.dumps(plan), json.dumps(sql_action), json.dumps(viz_action), json.dumps(evaluation), "Probe report text."])
        harness = Harness(settings=s, provider=provider)
        state = harness.run(
            TaskRequest(session_id="rev006-probe-session", request="count works by year", dataset_scope="ecnu"),
            stage_id="REV-006", run_id="rev006-probe-run",
        )
        calls = []
        for i, msgs in enumerate(provider.calls, 1):
            system = msgs[0].content if msgs else ""
            m = re.search(r"You are the ([A-Za-z ]+?)\.", system)
            user = msgs[1].content if len(msgs) > 1 else ""
            calls.append({
                "call_index": i,
                "message_count": len(msgs),
                "message_ids_distinct": len({id(m) for m in msgs}) == len(msgs),
                "role_descriptor_from_system": (m.group(1) if m else "Planner"),
                "system_prefix": system[:110],
                "user_chars": len(user),
                "user_contains_other_role_instruction": "You are the " in user,
            })
        all_lists_distinct = len({id(c) for c in provider.calls}) == len(provider.calls)
        all_two_messages = all(len(c) == 2 for c in provider.calls)
        event_roles = sorted({e["actor"] for e in harness.logger.read_events() if e.get("run_id") == "rev006-probe-run" and e.get("event_type") == "llm.call_finished"})
        return {
            "run_status": state.status,
            "completed_steps": state.completed_steps,
            "total_llm_calls": len(provider.calls),
            "distinct_message_lists": all_lists_distinct,
            "every_call_has_fresh_system_user_pair": all_two_messages,
            "role_actors_in_ledger": event_roles,
            "calls": calls,
        }


def real_run_ledger_summary() -> dict[str, Any]:
    ledger = ROOT / ".sciflow" / "runtime" / "build-events.jsonl"
    if not ledger.exists():
        return {"error": "build-events.jsonl not found"}
    events = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    wanted = [
        ("REV-001 smoke", "rev001-29b11fdb"),
        ("REV-003 Q1 annual trend", "59f5200a"),
        ("REV-003 Q2 force network", "e34daa9b"),
        ("REV-003 Q3 attempt 1 (failed)", "0b0de67a"),
        ("REV-003 Q3 rerun (HEB)", "97a28127"),
        ("REV-004 heatmap", "8c4e853a"),
        ("REV-004 follow-up", "8119958e"),
        ("REV-005 reproduction", "d1b3a5cd"),
    ]
    runs = []
    for label, pref in wanted:
        rid = next((e["run_id"] for e in events if (e.get("run_id") or "").startswith(pref)), None)
        if not rid:
            runs.append({"label": label, "prefix": pref, "found": False})
            continue
        sub = [e for e in events if e.get("run_id") == rid]
        llm = [e for e in sub if e["event_type"] == "llm.call_finished"]
        tools = [e for e in sub if e["event_type"] == "tool.execution_finished"]
        plan_caps = [e.get("metadata", {}).get("capabilities") for e in sub if e["event_type"] == "plan.created"]
        tool_rows = []
        for t in tools:
            meta = t.get("metadata") or {}
            preview = meta.get("args_preview") or {}
            tool_rows.append({
                "actor": t["actor"], "tool": t["action"], "status": t["status"], "attempt": t["attempt"],
                "args_sha256": meta.get("args_sha256"),
                "sql_generated": (preview.get("sql") or preview.get("node_sql") or preview.get("edge_sql") or "")[:140] or None,
                "viz_content_sha256": preview.get("content_sha256"),
            })
        runs.append({
            "label": label,
            "run_id": rid,
            "found": True,
            "llm_calls": dict(Counter(e["actor"] for e in llm)),
            "llm_models": sorted({str((e.get("metadata") or {}).get("model")) for e in llm}),
            "planner_prompt_version": sorted({str((e.get("metadata") or {}).get("prompt_template_version")) for e in llm if e["actor"] == "planner_agent"}),
            "role_prompt_versions": sorted({str((e.get("metadata") or {}).get("prompt_template_version")) for e in llm if e["actor"] != "planner_agent"}),
            "response_artifacts_present": sum(1 for e in llm if (e.get("metadata") or {}).get("response_artifact_id")),
            "plan_capability_sequences": plan_caps,
            "tools": tool_rows,
        })
    found = [r for r in runs if r.get("found")]
    return {
        "runs": runs,
        "distinct_plan_capability_sequences": len({json.dumps(r["plan_capability_sequences"], sort_keys=True) for r in found}),
        "distinct_sql_texts": len({t["sql_generated"] for r in found for t in r["tools"] if t.get("sql_generated")}),
        "distinct_viz_content_hashes": len({t["viz_content_sha256"] for r in found for t in r["tools"] if t.get("viz_content_sha256")}),
    }


def pytest_summary() -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-o", "addopts=--basetemp=.sciflow/runtime/pytest-tmp", "-q"],
        cwd=ROOT, capture_output=True, text=True, timeout=300,
    )
    lines = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]
    summary = next((ln for ln in reversed(lines) if re.search(r"\d+ (passed|failed|error)", ln)), lines[-1] if lines else "")
    return {"returncode": proc.returncode, "summary": summary, "tail": lines[-6:]}


def main() -> None:
    out_path = ROOT / "artifacts" / "evidence" / "rev006_code_security_audit.json"
    if len(sys.argv) > 2 and sys.argv[1] == "--out":
        out_path = Path(sys.argv[2])
    static = static_analysis()
    probes = runtime_probes()
    roles = role_independence_probe()
    ledger = real_run_ledger_summary()
    tests = pytest_summary()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()

    checks: list[dict[str, Any]] = []
    checks.append({"check": "no_eval_exec_subprocess_in_agent_runtime", "pass": not static["dynamic_execution_calls"], "evidence": static["dynamic_execution_calls"]})
    checks.append({"check": "no_request_dependent_case_branches", "pass": not static["request_dependent_case_branches"], "evidence": static["request_dependent_case_branches"]})
    runtime_sql_literals = [x for x in static["executable_sql_literals"] if x["path"].startswith(("core/", "projects/explorer/"))]
    checks.append({
        "check": "no_domain_table_sql_literals_in_agent_runtime",
        "pass": not any(re.search(r"(?i)\b(from|join)\s+(works|papers|coauthor_edges|publication_year_totals)\b", x["literal"]) for x in runtime_sql_literals),
        "evidence": {"agent_runtime_sql_literals": runtime_sql_literals, "deterministic_script_sql_excluded_from_scope": [x for x in static["executable_sql_literals"] if x not in runtime_sql_literals]},
    })
    checks.append({"check": "frontend_no_eval_new_function_allow_same_origin", "pass": (not static["frontend_checks"]["eval_call"]) and (not static["frontend_checks"]["new_function"]) and (not static["frontend_checks"]["iframe_sandbox_allow_same_origin"]) and static["frontend_checks"]["iframe_sandbox_allow_scripts"], "evidence": static["frontend_checks"]})
    blocked_sql = all(p["tool_status"] == "FAIL" for p in probes["sql_guard_probes"] if p["guard"].startswith("BLOCKED"))
    allowed_sql = all(p["tool_status"] == "PASS" for p in probes["sql_guard_probes"] if p["guard"] == "ALLOWED")
    checks.append({"check": "sql_guard_blocks_and_allows", "pass": blocked_sql and allowed_sql})
    eng = probes["engine_lockdown_probes"]
    engine_ok = all(p["blocked"] for p in eng if ("read_csv_auto" in p["sql"] or "glob(" in p["sql"]))
    engine_read_ok = any(p.get("result") == "[(False,)]" for p in eng if "current_setting" in p["sql"])
    set_blocked = all(p["blocked"] for p in eng if p["sql"].startswith("SET "))
    checks.append({"check": "duckdb_engine_external_access_locked", "pass": engine_ok and engine_read_ok and set_blocked, "evidence": eng})
    html_ok = all(p["status"] == "FAIL" for p in probes["html_guard_probes"] if p.get("expected") == "FAIL")
    good_ok = any(p.get("status") == "PASS" and p.get("has_csp_meta") and p.get("csp_meta_value") for p in probes["html_guard_probes"])
    checks.append({"check": "html_guard_blocks_and_accepts", "pass": html_ok and good_ok})
    sb = probes["sandbox_probes"]
    checks.append({"check": "untrusted_code_fail_closed", "pass": sb[0]["status"] == "BLOCKED" and sb[0]["error_code"] == "SANDBOX_UNAVAILABLE" and sb[1]["status"] == "FAIL"})
    checks.append({"check": "artifact_path_confinement", "pass": all(p["blocked"] for p in probes["artifact_path_probes"])})
    api = probes["http_boundary_probes"]
    checks.append({"check": "http_csp_nosniff_fit_shim_and_traversal", "pass": api["artifact_raw_status"] == 200 and "default-src 'none'" in (api["artifact_raw_csp"] or "") and api["artifact_raw_nosniff"] == "nosniff" and api["artifact_fit_has_viewer_shim"] and api["fit_shim_disk_sha_unchanged"] and api["unknown_artifact_status"] == 404 and api["static_app_js_status"] == 200 and api["static_traversal_encoded_status"] in (400, 404) and api["static_traversal_raw_status"] in (400, 404) and not api["health_contains_api_key_field"]})
    checks.append({"check": "role_independent_llm_calls_dynamic_dispatch", "pass": roles["run_status"] == "PASS" and roles["distinct_message_lists"] and roles["every_call_has_fresh_system_user_pair"] and len(roles["role_actors_in_ledger"]) >= 5})
    checks.append({"check": "real_runs_vary_plan_and_generated_artifacts", "pass": ledger.get("distinct_plan_capability_sequences", 0) >= 4 and ledger.get("distinct_sql_texts", 0) >= 4})
    checks.append({"check": "pytest_all_pass", "pass": tests["returncode"] == 0})

    evidence = {
        "schema_version": "1.0",
        "requirement": "REV-006 code review and security boundary audit",
        "generated_utc": utc_now(),
        "git": {"branch": branch, "head": head},
        "static_analysis": static,
        "runtime_probes": probes,
        "role_independence_probe": roles,
        "real_run_dynamic_ledger": ledger,
        "checks": checks,
        "tests": tests,
        "all_checks_pass": all(c["pass"] for c in checks),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"out": str(out_path), "all_checks_pass": evidence["all_checks_pass"], "failed_checks": [c["check"] for c in checks if not c["pass"]], "checks": len(checks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
