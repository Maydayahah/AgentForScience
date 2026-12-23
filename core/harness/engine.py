"""Generic dynamic harness: plan -> schedule -> observe -> validate -> revise -> report."""

from __future__ import annotations

import json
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
        self.roles = RoleAgent(self.provider, self.logger)

    def _artifact_context(self, artifact_ids: list[str], max_rows: int = 30) -> list[dict[str, Any]]:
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
                            entry["columns"] = obj.get("columns")
                            entry["row_count"] = obj.get("row_count")
                            entry["preview"] = obj["rows"][:max_rows]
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
            rows = result.data.get("row_count")
            if rows is None:
                return ToolResult(status="FAIL", tool=result.tool, error_code="MISSING_ROWS", error_message="query result lacks row_count")
        elif step.capability == Capability.GRAPH_BUILD:
            if result.data.get("node_count", 0) < 2 or result.data.get("edge_count", 0) < 1:
                return ToolResult(status="FAIL", tool=result.tool, error_code="EMPTY_GRAPH", error_message="graph requires >=2 nodes and >=1 edge")
        elif step.capability == Capability.VIZ_PUBLISH:
            if not result.artifact_id or not self.store.verify(result.artifact_id):
                return ToolResult(status="FAIL", tool=result.tool, error_code="BAD_VIZ_ARTIFACT", error_message="visualization artifact missing or hash mismatch")
            _, path = self.store.get(result.artifact_id)
            text = path.read_text(encoding="utf-8")
            if "sciflow-visual" not in text or "Content-Security-Policy" not in text:
                return ToolResult(status="FAIL", tool=result.tool, error_code="BAD_VIZ_CONTRACT", error_message="visualization lacks root or CSP")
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
        req_rec = self.store.put(
            kind="request", relative_path=f"{run_id}/request.json",
            content=request.model_dump_json(indent=2).encode("utf-8"),
            content_type="application/json", producer="harness",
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
            compact_schema = {
                t: {"row_count": v["row_count"], "columns": [c["name"] for c in v["columns"]]}
                for t, v in schema_summary.items()
            }

            prior_context = None
            if request.prior_artifact_ids:
                prior_context = {"prior_artifacts": self._artifact_context(request.prior_artifact_ids)}
            plan, plan_artifact_id = self.planner.plan(
                request=request.request, dataset_scope=request.dataset_scope,
                schema_summary=compact_schema, catalog=self.tools.catalog(),
                run_id=run_id, prior_context=prior_context,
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
            for step in topological_order(plan):
                if step.capability in {Capability.EVALUATE, Capability.REPORT}:
                    continue
                role, allowed = CAPABILITY_ROLE[step.capability]
                state.attempts[step.step_id] = 0
                context = {
                    "catalog": catalog,
                    "dataset_scope": request.dataset_scope,
                    "schema": compact_schema,
                    "artifacts": self._artifact_context(state.artifact_ids),
                    "user_request": request.request,
                    "step_instructions": step.instructions,
                    "validation": step.validation,
                }
                last_result: ToolResult | None = None
                for attempt in range(1, self.settings.max_retries + 2):
                    state.attempts[step.step_id] = attempt
                    action = self.roles.act(
                        role=role, run_id=run_id, actor=role,
                        instruction=step.instructions, context=context, attempt=attempt,
                        max_tokens=16000 if step.capability == Capability.VIZ_PUBLISH else 4000,
                    )
                    if not isinstance(action, dict) or "tool" not in action or "args" not in action:
                        context["last_error"] = "role response missing tool/args JSON keys"
                        self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.revise", actor=role, action=step.step_id, status="FAIL", attempt=attempt, error_code="BAD_ROLE_OUTPUT")
                        continue
                    tool = str(action["tool"])
                    args = action["args"] if isinstance(action["args"], dict) else {}
                    if tool not in allowed:
                        msg = f"tool '{tool}' is not allowed for capability '{step.capability.value}'"
                        self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="tool.rejected", actor=role, action=tool, status="FAIL", attempt=attempt, error_code="TOOL_NOT_ALLOWED", error_message=msg)
                        context["last_error"] = msg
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
                    context["last_error"] = f"{result.error_code}: {result.error_message}"
                    self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.revise", actor=role, action=step.step_id, status="FAIL" if result.status == "FAIL" else "BLOCKED", attempt=attempt, error_code=result.error_code, error_message=result.error_message)
                    last_result = result
                else:
                    self.logger.emit(run_id=run_id, stage_id=stage_id, event_type="step.exhausted", actor=role, action=step.step_id, status="FAIL", attempt=state.attempts[step.step_id], error_code=last_result.error_code if last_result else "RETRY_EXHAUSTED", error_message=last_result.error_message if last_result else "")
                    state.error_code = last_result.error_code if last_result else "RETRY_EXHAUSTED"
                    state.error_message = last_result.error_message if last_result else "step exhausted retries"

            # Deterministic evaluation + optional LLM evaluator role
            deterministic_criteria = {
                "plan_executed": len(state.completed_steps) >= max(1, len(state.plan.steps) - 2),
                "artifacts_produced": len(state.artifact_ids) > 2,
                "no_unrecovered_error": state.error_code is None,
            }
            evidence = list(state.artifact_ids)
            decision = "pass" if all(deterministic_criteria.values()) else ("revise" if state.error_code else "uncertain")
            uncertainty = ""
            if self.provider.name != "blocked_no_credentials":
                try:
                    ev = self.roles.act(
                        role="evaluator_agent", run_id=run_id, actor="evaluator_agent",
                        instruction="Evaluate whether the user request was satisfied by the produced artifacts.",
                        context={"user_request": request.request, "plan": state.plan.model_dump(), "criteria": deterministic_criteria, "artifacts": self._artifact_context(state.artifact_ids)},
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

            if self.provider.name != "blocked_no_credentials" and state.error_code is None:
                try:
                    state.report = str(self.roles.act(
                        role="reporter_agent", run_id=run_id, actor="reporter_agent",
                        instruction="Summarize the actual completed analysis, artifacts, sample sizes and limitations.",
                        context={"user_request": request.request, "artifacts": self._artifact_context(state.artifact_ids), "evaluation": state.evaluator.model_dump()},
                        attempt=1, json_mode=False, max_tokens=1200,
                    ))
                except LLMUnavailableError:
                    state.report = "Reporter unavailable: LLM credentials missing."
            else:
                state.report = "Deterministic summary: LLM roles blocked or unavailable; see artifact manifests and event trace."

            state.status = "PASS" if state.error_code is None and decision == "pass" else ("PARTIAL" if state.completed_steps else "FAIL")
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
