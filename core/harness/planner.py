"""Dynamic LLM planner with generic capability vocabulary and DAG validation."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from typing import Any

from core.agent.provider import (
    LLMMessage,
    LLMProvider,
    LLMUnavailableError,
    parse_json_object,
)
from core.harness.state import Plan, validate_plan
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger

PROMPT_TEMPLATE_VERSION = "planner-v6"


class PlannerAgent:
    def __init__(self, provider: LLMProvider, store: ArtifactStore, logger: EventLogger) -> None:
        self.provider = provider
        self.store = store
        self.logger = logger

    def plan(
        self,
        *,
        request: str,
        dataset_scope: str,
        schema_summary: dict[str, Any],
        catalog: list[dict[str, Any]],
        run_id: str,
        prior_context: dict[str, Any] | None = None,
        prior_artifact_ids: list[str] | None = None,
        dataset_notes: str = "",
    ) -> tuple[Plan, str]:
        system = (
            "You are the Planner role of a generalizable scientific multi-agent harness.\n"
            "Build a dynamic directed acyclic plan (DAG) tailored to the user's analytical request "
            "and the real dataset schema below. Choose capabilities and steps freely; do NOT assume "
            "a fixed pipeline, and do NOT hardcode chart types or question-specific branches.\n"
            "Allowed capabilities: dataset_inspect, dataset_query, analysis_compute, graph_build, "
            "viz_publish, artifact_inspect, evaluate, report.\n"
            "Output ONLY a JSON object: {\"goal\": string, \"steps\": [{\"step_id\": string, "
            "\"capability\": one of the allowed capabilities, \"instructions\": string, "
            "\"depends_on\": [step_id,...], \"expected_artifact_types\": [string,...], "
            "\"validation\": string}], \"constraints\": object, \"budget\": object, "
            "\"planner_rationale\": string}.\n"
            "Use 2-6 steps. Every step must be executable with the declared tool catalog. "
            "Capability semantics: dataset_inspect only calls dataset.inspect_schema (table/column inventory, row counts, samples) "
            "and cannot run custom aggregates; every coverage, correlation, robustness or threshold table must be requested from "
            "a dataset_query step. Assign each table mentioned in a step's validation to a capability that can produce it, and "
            "tell roles to return all requested tables (multiple sections via UNION ALL if needed), so every planned artifact is verifiable. "
            "Never rely on arbitrary generated code: code.execute_untrusted is fail-closed unavailable (no verified sandbox), so do NOT "
            "plan analysis_compute steps that ask a role to pass whole query tables inline into code, write Python, or estimate CIs/correlations "
            "outside SQL. Differences, shares, percentile ranks, medians, confidence intervals, rank correlations and robustness tables must "
            "each be produced by a dataset_query step whose read-only SQL runs on the real dataset (it is fine to re-query the dataset). "
            "Prefer only capabilities dataset_inspect, dataset_query, graph_build, viz_publish and report in plans. "
            "If the user asks to modify a previous result, reference prior artifacts in instructions. "
            "When the user asks to reorganize or restyle the same network/data already shown in a prior artifact, plan a "
            "step that reuses the prior graph_data artifact via graph.build source_graph_artifact_id (with "
            "hierarchy_mode='group' if a hierarchy is needed) instead of recomputing a different graph; state the prior "
            "graph artifact id in the step instructions.\n"
            "TOOL CATALOG:\n" + json.dumps(catalog, ensure_ascii=False)
            + "\nDATASET SCHEMA (" + dataset_scope + "):\n" + json.dumps(schema_summary, ensure_ascii=False)[:8000]
            + ("\nPRIOR CONTEXT:\n" + json.dumps(prior_context, ensure_ascii=False)[:4000] if prior_context else "")
            + ("\nDATASET SCOPE NOTES (authoritative provenance and caveats - the plan MUST respect them):\n" + dataset_notes[:3000] if dataset_notes else "")
        )
        messages = [LLMMessage(role="system", content=system), LLMMessage(role="user", content=request)]
        last_error = ""
        for attempt in range(1, 3):
            started = time.perf_counter()
            self.logger.emit(
                run_id=run_id, stage_id="P02", event_type="llm.call_started",
                actor="planner_agent", action="generate_plan", status="RUNNING", attempt=attempt,
                metadata={"provider": self.provider.name, "model": self.provider.model, "prompt_template_version": PROMPT_TEMPLATE_VERSION},
            )
            try:
                resp = self.provider.complete(messages, temperature=0.1, max_tokens=4096, json_mode=True)
                duration_ms = (time.perf_counter() - started) * 1000
                planner_response_artifact = None
                try:
                    clean_content = self.logger.redactor.redact(resp.content)
                    planner_response_artifact = self.store.put(
                        kind="llm_response",
                        relative_path=f"{run_id}/llm/planner_{attempt}_{uuid.uuid4().hex[:8]}.json",
                        content=json.dumps({
                            "role": "planner_agent", "attempt": attempt, "provider": resp.provider,
                            "model": resp.model, "usage": resp.usage, "content": clean_content,
                        }, ensure_ascii=False).encode("utf-8"),
                        content_type="application/json", producer="planner_agent",
                        metadata={"role": "planner_agent", "attempt": attempt, "prompt_template_version": PROMPT_TEMPLATE_VERSION},
                    )["artifact_id"]
                except Exception:  # noqa: BLE001 - evidence persistence must not break planning
                    planner_response_artifact = None
                self.logger.emit(
                    run_id=run_id, stage_id="P02", event_type="llm.call_finished",
                    actor="planner_agent", action="generate_plan", status="PASS", attempt=attempt,
                    duration_ms=duration_ms,
                    output_artifact_ids=[planner_response_artifact] if planner_response_artifact else [],
                    metadata={"provider": resp.provider, "model": resp.model, "usage": resp.usage, "prompt_template_version": PROMPT_TEMPLATE_VERSION,
                              "response_artifact_id": planner_response_artifact,
                              "response_sha256": hashlib.sha256(resp.content.encode("utf-8")).hexdigest()},
                )
                obj = parse_json_object(resp.content)
                plan = Plan.model_validate(obj)
                validate_plan(plan)
                plan_bytes = json.dumps(plan.model_dump(), sort_keys=True, ensure_ascii=False).encode("utf-8")
                rec = self.store.put(
                    kind="plan", relative_path=f"{run_id}/plan_v{plan.version}.json",
                    content=plan_bytes, content_type="application/json", producer="planner_agent",
                    parent_artifact_ids=list(dict.fromkeys(prior_artifact_ids or [])),
                    metadata={"provider": resp.provider, "model": resp.model, "prompt_template_version": PROMPT_TEMPLATE_VERSION,
                              "used_prior_artifacts": bool(prior_artifact_ids)},
                )
                return plan, rec["artifact_id"]
            except LLMUnavailableError:
                self.logger.emit(
                    run_id=run_id, stage_id="P02", event_type="llm.call_finished",
                    actor="planner_agent", action="generate_plan", status="BLOCKED", attempt=attempt,
                    error_code="BLOCKED_LLM_CREDENTIALS",
                    error_message="real LLM credentials not configured",
                )
                raise
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
                self.logger.emit(
                    run_id=run_id, stage_id="P02", event_type="plan.validation_failed",
                    actor="planner_agent", action="generate_plan", status="FAIL", attempt=attempt,
                    error_code="INVALID_PLAN", error_message=last_error,
                )
                messages.append(LLMMessage(role="user", content=f"Your previous plan was invalid: {last_error}. Return a corrected JSON plan only."))
        raise ValueError(f"planner exhausted revisions: {last_error}")
