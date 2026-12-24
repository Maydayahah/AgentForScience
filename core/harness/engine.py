"""Generic dynamic harness: plan -> schedule -> observe -> validate -> revise -> report."""

from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any

from core.agent.provider import LLMProvider, LLMUnavailableError
from core.config import Settings
from core.harness.planner import PlannerAgent
from core.harness.roles import RoleAgent
from core.harness.state import (
    Capability,
    EvaluationResult,
    Plan,
    RunState,
    TaskRequest,
    ToolResult,
)
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger
from core.tools.catalog import ToolRunner

CAPABILITY_ROLE: dict[Capability, tuple[str, set[str]]] = {
    Capability.DATASET_INSPECT: ("data_agent", {"dataset.inspect_schema", "catalog.capabilities"}),
    Capability.DATASET_QUERY: ("data_agent", {"dataset.query_sql", "dataset.inspect_schema"}),
    Capability.ANALYSIS_COMPUTE: ("analysis_agent", {"dataset.query_sql", "graph.build", "code.execute_untrusted"}),
    Capability.GRAPH_BUILD: ("analysis_agent", {"graph.build", "dataset.query_sql"}),
    Capability.VIZ_PUBLISH: ("visualization_agent", {"viz.publish", "artifact.inspect"}),
    Capability.ARTIFACT_INSPECT: ("data_agent", {"artifact.inspect"}),
    Capability.EVALUATE: ("evaluator_agent", set()),
    Capability.REPORT: ("reporter_agent", set()),
}


_SQL_ARG_KEYS = ("sql", "node_sql", "edge_sql", "hierarchy_sql")
_SQL_ERROR_CODES = {
    "BinderException", "CatalogException", "ParserException", "SyntaxException",
    "InvalidInputException", "ConversionException", "NotImplementedException",
}
_SQL_ERROR_MARKERS = ("binder error", "catalog error", "parser error", "syntax error", "referenced column", "does not exist")


def canonical_sql(sql: str) -> str:
    """Normalize SQL text for duplicate-failure detection (comments/whitespace/case)."""
    text = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    text = re.sub(r"--[^\n]*", " ", text)
    return re.sub(r"\s+", " ", text).strip().rstrip(";").lower()


def sql_args(args: dict[str, Any]) -> dict[str, str]:
    return {k: args[k] for k in _SQL_ARG_KEYS if isinstance(args.get(k), str) and args[k].strip()}


def sql_signature(sql_map: dict[str, str]) -> tuple[tuple[str, str], ...]:
    return tuple(sorted((k, canonical_sql(v)) for k, v in sql_map.items()))


def build_schema_hint(sql_map: dict[str, str], schema: dict[str, Any], error_code: str, error_message: str) -> dict[str, Any] | None:
    """Generic schema-grounded revision hint for failed SQL: referenced tables + all available columns."""
    if not sql_map or not schema:
        return None
    code = (error_code or "").strip()
    message_l = (error_message or "").lower()
    if code not in _SQL_ERROR_CODES and not any(m in message_l for m in _SQL_ERROR_MARKERS):
        return None
    joined = "\n".join(sql_map.values())
    referenced = [
        t for t in sorted(schema.keys())
        if re.search(r"(?i)(?<![A-Za-z0-9_])" + re.escape(t) + r"(?![A-Za-z0-9_])", joined)
    ]
    tables = referenced or sorted(schema.keys())
    hint: dict[str, Any] = {
        "error_code": code,
        "referenced_tables": referenced,
        "tables": {t: {"row_count": schema[t].get("row_count"), "columns": schema[t].get("columns", [])} for t in tables},
        "available_tables": sorted(schema.keys()),
        "guidance": "Rewrite the query using ONLY columns listed under tables[].columns (or candidate_bindings if valid). Do not reuse the failed SQL or a semantically equivalent query.",
    }
    match = re.search(r"Candidate bindings:\s*(.+)", error_message or "")
    if match:
        hint["candidate_bindings"] = match.group(1)[:300]
    return hint


def topological_order(plan: Plan) -> list[Any]:
    remaining = {s.step_id: s for s in plan.steps}
    deps = {s.step_id: set(s.depends_on) for s in plan.steps}
    ordered = []
    while remaining:
        ready = sorted(sid for sid, d in deps.items() if not d)
        if not ready:
            raise ValueError("dependency cycle in plan")
        for sid in ready:
            ordered.append(remaining[sid])
            del remaining[sid]
            del deps[sid]
        for d in deps.values():
            d.difference_update(ready)
    return ordered


class Harness:
    def __init__(self, settings: Settings | None = None, provider: LLMProvider | None = None) -> None:
        from core.config import load_settings
        from core.agent.provider import get_provider

        self.settings = settings or load_settings()
        self.provider = provider or get_provider(self.settings)
        self.logger = EventLogger(self.settings.runtime_root / "build-events.jsonl")
        self.store = ArtifactStore(self.settings.runtime_root / "artifacts", redactor=self.logger.redactor)
        self.tools = ToolRunner(self.settings, self.store, self.logger)
        self.planner = PlannerAgent(self.provider, self.store, self.logger)
        self.roles = RoleAgent(self.provider, self.logger, store=self.store)

    def _artifact_context(
        self, artifact_ids: list[str], max_rows: int = 30,
        full_rows_limit: int = 400, full_rows_chars: int = 45000,
    ) -> list[dict[str, Any]]:
        """Build bounded artifact context; small query results are delivered complete and marked preview_complete."""
        out: list[dict[str, Any]] = []
        for aid in artifact_ids[-10:]:
            try:
                rec, path = self.store.get(aid)
            except KeyError:
                continue
            entry: dict[str, Any] = {
                "artifact_id": aid, "kind": rec["kind"], "metadata": rec.get("metadata", {}),
                "sha256": rec["sha256"], "size_bytes": rec["size_bytes"],
            }
            if rec["content_type"] == "application/json" and rec["kind"] in {"query_result", "graph_data", "schema"}:
                try:
                    obj = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(obj, dict):
                        if "rows" in obj:
                            rows = obj["rows"] if isinstance(obj["rows"], list) else []
                            total = obj.get("row_count")
                            total_n = int(total) if isinstance(total, (int, float)) else len(rows)
                            entry["columns"] = obj.get("columns")
                            entry["row_count"] = total if total is not None else len(rows)
                            complete = False
                            if total_n <= full_rows_limit and len(rows) >= total_n:
                                try:
                                    compact = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
                                except Exception:  # noqa: BLE001
                                    compact = ""
                                complete = len(compact) <= full_rows_chars
                            if complete:
                                entry["preview"] = rows
                                entry["preview_complete"] = True
                            else:
                                entry["preview"] = rows[:max_rows]
                                entry["preview_complete"] = False
                                entry["preview_note"] = (
                                    f"truncated preview: showing first {min(max_rows, len(rows))} of {total_n} rows. "
                                    "Never infer, interpolate or fabricate the omitted rows; use dataset.query_sql to produce a bounded/aggregated table."
                                )
                        elif "nodes" in obj:
                            entry["node_count"] = obj.get("node_count")
                            entry["edge_count"] = obj.get("edge_count")
                            entry["preview_nodes"] = obj["nodes"][:max_rows]
                            entry["preview_edges"] = obj["edges"][:max_rows]
                            entry["preview_hierarchy"] = obj.get("hierarchy", [])[:max_rows]
                        else:
                            entry["keys"] = list(obj.keys())[:20]
                except Exception:  # noqa: BLE001
                    pass
            out.append(entry)
        return out

    def _validate_result(self, step: Any, result: ToolResult, run_id: str) -> ToolResult:
        if result.status != "PASS":
            return result
        if step.capability == Capability.DATASET_QUERY:
            if result.tool != "dataset.query_sql":
                return ToolResult(
                    status="FAIL", tool=result.tool, error_code="CAPABILITY_TOOL_MISMATCH",
                    error_message=f"step capability dataset_query requires dataset.query_sql but agent called {result.tool}",
                )
            rows = result.data.get("row_count")
            if rows is None:
                return ToolResult(status="FAIL", tool=result.tool, error_code="MISSING_ROWS", error_message="query result lacks row_count")
        elif step.capability == Capability.GRAPH_BUILD:
            if result.data.get("node_count", 0) < 2 or result.data.get("edge_count", 0) < 1:
                return ToolResult(status="FAIL", tool=result.tool, error_code="EMPTY_GRAPH", error_message="graph requires >=2 nodes and >=1 edge")
            stats = result.data.get("graph_stats") or {}
            candidates = int(stats.get("candidate_edges", 0) or 0)
            kept = int(result.data.get("edge_count", 0) or 0)
            if stats.get("nodes_truncated") and candidates >= 10 and kept < max(2, 0.1 * candidates):
                dropped = int(stats.get("edges_dropped_by_node_filter", 0) or 0)
                return ToolResult(
                    status="FAIL", tool=result.tool, error_code="GRAPH_TRUNCATION_DROPPED_EDGES",
                    error_message=(
                        f"node_sql returned {stats.get('node_rows_returned')} rows but max_nodes={stats.get('max_nodes')} "
                        f"kept the first {stats.get('nodes_kept')} nodes, dropping {dropped} of {candidates} candidate edges "
                        f"(only {kept} edges remain). Order node_sql by connectivity (for example degree descending) so the "
                        f"capped node set keeps the best-connected nodes, or restrict edge_sql to the same node subset, "
                        f"or raise max_nodes (<=300) when the node list is bounded; then rebuild the graph."
                    ),
                )
            hierarchy_rows = result.data.get("hierarchy") or []
            if hierarchy_rows:
                h_ids = {str(h.get("node_id")) for h in hierarchy_rows}
                n_ids = {str(n.get("id")) for n in (result.data.get("nodes") or [])}
                dangling = [h for h in hierarchy_rows if h.get("parent") and str(h.get("parent")) not in h_ids and str(h.get("parent")) not in n_ids]
                if dangling:
                    return ToolResult(
                        status="FAIL", tool=result.tool, error_code="HIERARCHY_DANGLING_PARENT",
                        error_message=(
                            f"hierarchy has {len(dangling)} row(s) whose parent is neither a hierarchy row nor a node "
                            f"(e.g. {dangling[0]}); include the ancestor rows (root/group) in hierarchy_sql, or use "
                            f"hierarchy_mode='group' to derive root -> group -> node from node.group."
                        ),
                    )
        elif step.capability == Capability.VIZ_PUBLISH:
            if not result.artifact_id or not self.store.verify(result.artifact_id):
                return ToolResult(status="FAIL", tool=result.tool, error_code="BAD_VIZ_ARTIFACT", error_message="visualization artifact missing or hash mismatch")
            _, path = self.store.get(result.artifact_id)
            text = path.read_text(encoding="utf-8")
            if "sciflow-visual" not in text or "Content-Security-Policy" not in text:
                return ToolResult(status="FAIL", tool=result.tool, error_code="BAD_VIZ_CONTRACT", error_message="visualization lacks root or CSP")
            if self.settings.browser_render_check:
                from core.tools.render_check import check_html_render, render_failure

                probe = check_html_render(path)
                failure = render_failure(probe)
                self.logger.emit(
                    run_id=run_id, stage_id="P02", event_type="viz.render_checked",
                    actor="harness", action="viz.publish", status="FAIL" if failure else "PASS",
                    error_code=failure[0] if failure else None,
                    error_message=(failure[1][:400] if failure else ""),
                    metadata={
                        "artifact_id": result.artifact_id,
                        "probe_available": bool(probe.get("available")),
                        "probe_reason": probe.get("reason"),
                        "errors": probe.get("errors"),
                        "svg_count": probe.get("svg_count"),
                        "mark_count": probe.get("mark_count"),
                        "body_text_len": probe.get("body_text_len"),
                    },
                )
                if failure:
                    return ToolResult(status="FAIL", tool=result.tool, error_code=failure[0], error_message=failure[1])
        return result

    def run(self, request: TaskRequest, stage_id: str = "P02", run_id: str | None = None) -> RunState:
        run_id = run_id or str(uuid.uuid4())
        state = RunState(
            run_id=run_id, session_id=request.session_id, request=request.request,
            dataset_scope=request.dataset_scope, parent_run_id=request.parent_run_id,
            prior_artifact_ids=request.prior_artifact_ids,
        )
        started = time.perf_counter()
        self.logger.emit(
            run_id=run_id, stage_id=stage_id, event_type="run.started",
            actor="harness", action="run", status="RUNNING",
            metadata={"request": request.request, "dataset_scope": request.dataset_scope, "parent_run_id": request.parent_run_id},
        )
        # A follow-up run's explicit inputs are recorded as artifact parents (real lineage, not just a label).
        prior_ids = list(dict.fromkeys(a for a in request.prior_artifact_ids if isinstance(a, str) and a))
        req_rec = self.store.put(
            kind="request", relative_path=f"{run_id}/request.json",
            content=request.model_dump_json(indent=2).encode("utf-8"),
            content_type="application/json", producer="harness",
            parent_artifact_ids=prior_ids,
            metadata={"parent_run_id": request.parent_run_id, "prior_artifact_ids": prior_ids},
        )
        state.artifact_ids.append(req_rec["artifact_id"])

        try:
            schema_result = self.tools.execute(
                tool="dataset.inspect_schema", args={"dataset_scope": request.dataset_scope},
                run_id=run_id, stage_id=stage_id, actor="data_agent",
            )
            if schema_result.status != "PASS":
                raise RuntimeError(f"schema inspection failed: {schema_result.error_message}")
            state.artifact_ids.append(schema_result.artifact_id)
            schema_summary = schema_result.data.get("schema", {})
            compact_schema: dict[str, Any] = {}
            for t, v in schema_summary.items():
                entry: dict[str, Any] = {"row_count": v["row_count"], "columns": [c["name"] for c in v["columns"]]}
                if v.get("notes"):
                    entry["notes"] = v["notes"]
                compact_schema[t] = entry
            dataset_notes = str(schema_result.data.get("dataset_notes", "") or "")

            prior_context = None
            if request.prior_artifact_ids:
                prior_context = {"prior_artifacts": self._artifact_context(request.prior_artifact_ids)}
            plan, plan_artifact_id = self.planner.plan(
                request=request.request, dataset_scope=request.dataset_scope,
                schema_summary=compact_schema, catalog=self.tools.catalog(),
                run_id=run_id, prior_context=prior_context, prior_artifact_ids=prior_ids,
                dataset_notes=dataset_notes,
            )
            state.plan = plan
            state.plan_version = plan.version
            state.artifact_ids.append(plan_artifact_id)
            self.logger.emit(
                run_id=run_id, stage_id=stage_id, event_type="plan.created",
                actor="planner_agent", action="publish_plan", status="PASS",
                output_artifact_ids=[plan_artifact_id],
                metadata={"plan_version": plan.version, "step_count": len(plan.steps), "capabilities": [s.capability.value for s in plan.steps]},
            )

            catalog = self.tools.catalog()
            failed_steps: set[str] = set()
            for step in topological_order(plan):
                if step.capability in {Capability.EVALUATE, Capability.REPORT}:
                    continue
                role, allowed = CAPABILITY_ROLE[step.capability]
                broken_deps = [d for d in step.depends_on if d in failed_steps or d in state.blocked_steps]
                if broken_deps:
                    reason = f"dependency failed or blocked: {', '.join(broken_deps)}"
                    state.blocked_steps[step.step_id] = reason
                    self.logger.emit(
                        run_id=run_id, stage_id=stage_id, event_type="step.blocked_by_dependency",
                        actor=role, action=step.step_id, status="SKIPPED",
                        error_code="DEPENDENCY_FAILED", error_message=reason,
                        metadata={"depends_on": step.depends_on, "broken_dependencies": broken_deps},
                    )
                    continue
                state.attempts[step.step_id] = 0
                context = {
                    "catalog": catalog,
                    "dataset_scope": request.dataset_scope,
                    "dataset_notes": dataset_notes,
                    "schema": compact_schema,
                    "artifacts": self._artifact_context(state.artifact_ids),
                    "prior_artifacts": self._artifact_context(request.prior_artifact_ids) if request.prior_artifact_ids else [],
                    "user_request": request.request,
                    "step_instructions": step.instructions,
                    "validation": step.validation,
                }
                last_result: ToolResult | None = None
                last_error: str | None = None
                schema_hint: dict[str, Any] | None = None
                attempt_history: list[dict[str, Any]] = []
                failed_sql_signatures: dict[tuple[tuple[str, str], ...], int] = {}
                for attempt in range(1, self.settings.max_retries + 2):
                    state.attempts[step.step_id] = attempt
                    context["last_error"] = last_error
                    context["retry_feedback"] = {
                        "attempt": attempt,
                        "previous_attempts": attempt_history[-4:],
                        "last_error": last_error,
                        "schema_hint": schema_hint,
                        "must_change_query": bool(attempt_history),
                        "rule": "Do not repeat a previously failed tool call or a semantically equivalent SQL query. Use previous_attempts and schema_hint to make a genuinely revised attempt.",
                    }
                    try:
                        action = self.roles.act(
                            role=role, run_id=run_id, actor=role,
                            instruction=step.instructions, context=context, attempt=attempt,
                            max_tokens=16000 if step.capability == Capability.VIZ_PUBLISH else 4000,
                        )
                    except ValueError as exc:
                        # Unparseable/truncated role output (or empty response) must revise in-loop instead of aborting the run.
                        last_error = (
                            f"BAD_ROLE_OUTPUT: response was not a valid JSON object ({type(exc).__name__}: {str(exc)[:200]}). "
                            "Return ONLY one compact JSON object: a 'tool' field, an 'args' object, and a short 'rationale'. "
                            "Keep the args concise. "
                            "Use dataset.query_sql for computations (code.execute_untrusted is fail-closed unavailable) and do not inline long code."
                        )
                        attempt_history.append({
                            "attempt": attempt, "tool": None, "status": "FAIL",
                            "error_code": "BAD_ROLE_OUTPUT", "error_message": last_error[:600],
                        })
                        self.logger.emit(
                            run_id=run_id, stage_id=stage_id, event_type="step.revise", actor=role,
                            action=step.step_id, status="FAIL", attempt=attempt,
                            error_code="BAD_ROLE_OUTPUT", error_message=last_error[:600],
                        )
                        continue
                    if not isinstance(action, dict) or "tool" not in action or "args" not in action:
                        last_error = "role response missing tool/args JSON keys"
                        attempt_history.append({"attempt": attempt, "tool": None, "status": "FAIL", "error_code": "BAD_ROLE_OUTPUT", "error_message": last_error})
                        self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.revise", actor=role, action=step.step_id, status="FAIL", attempt=attempt, error_code="BAD_ROLE_OUTPUT", error_message=last_error)
                        continue
                    tool = str(action["tool"])
                    args = action["args"] if isinstance(action["args"], dict) else {}
                    if tool not in allowed:
                        msg = f"tool '{tool}' is not allowed for capability '{step.capability.value}'"
                        last_error = msg
                        attempt_history.append({"attempt": attempt, "tool": tool, "status": "FAIL", "error_code": "TOOL_NOT_ALLOWED", "error_message": msg})
                        self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="tool.rejected", actor=role, action=tool, status="FAIL", attempt=attempt, error_code="TOOL_NOT_ALLOWED", error_message=msg)
                        continue
                    sql_map = sql_args(args)
                    if sql_map:
                        signature = sql_signature(sql_map)
                        if signature in failed_sql_signatures:
                            prev_attempt = failed_sql_signatures[signature]
                            msg = (
                                f"DUPLICATE_FAILED_QUERY: proposed SQL is identical after normalization to failed attempt {prev_attempt}. "
                                f"Previous error: {(last_error or 'see previous_attempts')[:600]}. Produce a genuinely revised query."
                            )
                            last_result = ToolResult(status="FAIL", tool=tool, error_code="DUPLICATE_FAILED_QUERY", error_message=msg, summary="duplicate failed SQL skipped")
                            last_error = msg
                            attempt_history.append({"attempt": attempt, "tool": tool, "sql": {k: v[:4000] for k, v in sql_map.items()}, "status": "FAIL", "error_code": "DUPLICATE_FAILED_QUERY", "error_message": msg, "duplicate_of_attempt": prev_attempt})
                            self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.duplicate_failure", actor=role, action=step.step_id, status="FAIL", attempt=attempt, error_code="DUPLICATE_FAILED_QUERY", error_message=msg, metadata={"duplicate_of_attempt": prev_attempt, "sql": {k: v[:4000] for k, v in sql_map.items()}})
                            continue
                    result = self.tools.execute(tool=tool, args=args, run_id=run_id, stage_id=stage_id, actor=role, attempt=attempt)
                    result = self._validate_result(step, result, run_id)
                    if result.status == "PASS":
                        if result.artifact_id and result.artifact_id not in state.artifact_ids:
                            state.artifact_ids.append(result.artifact_id)
                        if step.capability == Capability.VIZ_PUBLISH and result.artifact_id:
                            state.visualization_artifact_ids.append(result.artifact_id)
                        state.completed_steps.append(step.step_id)
                        self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.completed", actor=role, action=step.step_id, status="PASS", attempt=attempt, input_artifact_ids=state.artifact_ids[:-1], output_artifact_ids=[result.artifact_id] if result.artifact_id else [])
                        last_result = result
                        break
                    if sql_map:
                        failed_sql_signatures[sql_signature(sql_map)] = attempt
                    schema_hint = build_schema_hint(sql_map, compact_schema, result.error_code or "", result.error_message or "")
                    history_entry: dict[str, Any] = {
                        "attempt": attempt, "tool": tool, "status": "FAIL",
                        "error_code": result.error_code,
                        "error_message": (result.error_message or "")[:1500],
                    }
                    if sql_map:
                        history_entry["sql"] = {k: v[:4000] for k, v in sql_map.items()}
                    if isinstance(action.get("rationale"), str) and action["rationale"]:
                        history_entry["rationale"] = action["rationale"][:600]
                    attempt_history.append(history_entry)
                    last_error = f"{result.error_code}: {result.error_message}"
                    context["last_error"] = last_error
                    self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.revise", actor=role, action=step.step_id, status="FAIL" if result.status == "FAIL" else "BLOCKED", attempt=attempt, error_code=result.error_code, error_message=result.error_message)
                    last_result = result
                else:
                    state.failed_steps.append(step.step_id)
                    failed_steps.add(step.step_id)
                    exhausted_code = last_result.error_code if last_result else "RETRY_EXHAUSTED"
                    exhausted_msg = last_result.error_message if last_result else "step exhausted retries"
                    self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.exhausted", actor=role, action=step.step_id, status="FAIL", attempt=state.attempts[step.step_id], error_code=exhausted_code, error_message=exhausted_msg,
                                     metadata={"attempts": state.attempts[step.step_id], "failed_queries": [h.get("sql") for h in attempt_history if h.get("sql")]})
                    if state.error_code is None:
                        state.error_code = exhausted_code
                        state.error_message = exhausted_msg

            # Deterministic evaluation + optional LLM evaluator role
            executable_steps = [
                s.step_id for s in state.plan.steps
                if s.capability not in {Capability.EVALUATE, Capability.REPORT}
            ]
            deterministic_criteria = {
                "plan_executed": bool(executable_steps) and all(sid in state.completed_steps for sid in executable_steps),
                "artifacts_produced": len(state.artifact_ids) > 2,
                "no_unrecovered_error": state.error_code is None and not state.blocked_steps,
            }
            evidence = list(state.artifact_ids)
            decision = "pass" if all(deterministic_criteria.values()) else ("revise" if state.error_code else "uncertain")
            uncertainty = ""
            if self.provider.name != "blocked_no_credentials":
                try:
                    ev = self.roles.act(
                        role="evaluator_agent", run_id=run_id, actor="evaluator_agent",
                        instruction="Evaluate whether the user request was satisfied by the produced artifacts.",
                        context={
                            "user_request": request.request, "plan": state.plan.model_dump(),
                            "criteria": deterministic_criteria, "artifacts": self._artifact_context(state.artifact_ids),
                            "prior_artifacts": self._artifact_context(request.prior_artifact_ids) if request.prior_artifact_ids else [],
                            "dataset_notes": dataset_notes, "schema": compact_schema,
                            "failed_steps": state.failed_steps, "blocked_steps": state.blocked_steps,
                        },
                        attempt=1, max_tokens=1600,
                    )
                    if isinstance(ev, dict) and ev.get("decision") in {"pass", "revise", "uncertain"}:
                        decision = str(ev["decision"])
                        uncertainty = str(ev.get("uncertainty", ""))
                except (LLMUnavailableError, ValueError) as exc:
                    uncertainty = f"evaluator_llm_unavailable: {type(exc).__name__}"
            state.evaluator = EvaluationResult(
                decision=decision, criteria=deterministic_criteria,
                evidence_artifact_ids=evidence, uncertainty=uncertainty,
            )

            state.status = "PASS" if state.error_code is None and decision == "pass" else ("PARTIAL" if state.completed_steps else "FAIL")
            if self.provider.name == "blocked_no_credentials":
                state.report = "Deterministic summary: LLM credentials are not configured; no analysis was run."
            elif state.error_code is not None or state.blocked_steps:
                lines = [
                    f"PARTIAL RESULT (unrecovered error). Run status: {state.status}.",
                    f"Failed step(s): {', '.join(state.failed_steps) or 'none'}.",
                    f"Blocked dependent step(s) not executed: {json.dumps(state.blocked_steps, ensure_ascii=False) if state.blocked_steps else 'none'}.",
                    f"Completed step(s): {', '.join(state.completed_steps) or 'none'}.",
                    f"First error: {state.error_code}: {(state.error_message or '')[:800]}",
                    "Downstream steps that depend on a failed/blocked step were skipped; no substituted or fabricated results are reported. See the event trace for every executed SQL statement and tool result.",
                ]
                state.report = "\n".join(lines)
            else:
                try:
                    state.report = str(self.roles.act(
                        role="reporter_agent", run_id=run_id, actor="reporter_agent",
                        instruction="Summarize the actual completed analysis, artifacts, sample sizes and limitations.",
                        context={"user_request": request.request, "artifacts": self._artifact_context(state.artifact_ids), "evaluation": state.evaluator.model_dump(), "dataset_notes": dataset_notes},
                        attempt=1, json_mode=False, max_tokens=1200,
                    ))
                except LLMUnavailableError:
                    state.report = "Reporter unavailable: LLM credentials missing."

        except LLMUnavailableError as exc:
            state.status = "BLOCKED"
            state.error_code = "BLOCKED_LLM_CREDENTIALS"
            state.error_message = str(exc)
        except Exception as exc:  # noqa: BLE001
            state.status = "FAIL"
            state.error_code = type(exc).__name__
            state.error_message = str(exc)[:400]
            self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="run.error", actor="harness", action="run", status="FAIL", error_code=state.error_code, error_message=state.error_message)

        duration_ms = (time.perf_counter() - started) * 1000
        self.store.put(
            kind="run_state", relative_path=f"{run_id}/state.json",
            content=state.model_dump_json(indent=2).encode("utf-8"),
            content_type="application/json", producer="harness",
            metadata={"status": state.status, "duration_ms": round(duration_ms, 2)},
        )
        self.logger.emit(
            run_id=run_id, stage_id=stage_id, event_type="run.finished",
            actor="harness", action="run", status=state.status, duration_ms=duration_ms,
            output_artifact_ids=state.artifact_ids,
            error_code=state.error_code, error_message=state.error_message,
            metadata={"completed_steps": state.completed_steps, "visualizations": state.visualization_artifact_ids},
        )
        return state
