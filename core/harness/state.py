"""Typed structured contracts for the generic harness (no case-specific fields)."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Capability(str, Enum):
    DATASET_INSPECT = "dataset_inspect"
    DATASET_QUERY = "dataset_query"
    ANALYSIS_COMPUTE = "analysis_compute"
    GRAPH_BUILD = "graph_build"
    VIZ_PUBLISH = "viz_publish"
    ARTIFACT_INSPECT = "artifact_inspect"
    EVALUATE = "evaluate"
    REPORT = "report"


class PlanStep(BaseModel):
    step_id: str
    capability: Capability
    instructions: str
    depends_on: list[str] = Field(default_factory=list)
    expected_artifact_types: list[str] = Field(default_factory=list)
    validation: str = ""


class Plan(BaseModel):
    goal: str
    steps: list[PlanStep]
    constraints: dict[str, Any] = Field(default_factory=dict)
    budget: dict[str, Any] = Field(default_factory=dict)
    version: int = 1
    planner_rationale: str = ""


class TaskRequest(BaseModel):
    session_id: str
    request: str
    dataset_scope: str = "ecnu"
    parent_run_id: str | None = None
    prior_artifact_ids: list[str] = Field(default_factory=list)
    constraints: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    status: Literal["PASS", "FAIL", "BLOCKED"]
    tool: str
    artifact_id: str | None = None
    summary: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    duration_ms: float = 0.0


class EvaluationResult(BaseModel):
    decision: Literal["pass", "revise", "uncertain"]
    criteria: dict[str, bool] = Field(default_factory=dict)
    evidence_artifact_ids: list[str] = Field(default_factory=list)
    revision_instructions: str = ""
    uncertainty: str = ""


class VisualizationArtifact(BaseModel):
    schema_version: str = "1.0"
    run_id: str
    artifact_id: str
    title: str
    media_type: str = "text/html"
    engine: str
    data_artifact_ids: list[str] = Field(default_factory=list)
    code_artifact_id: str | None = None
    required_interactions: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    content_hash: str


class RunState(BaseModel):
    run_id: str
    session_id: str
    request: str
    dataset_scope: str
    parent_run_id: str | None = None
    prior_artifact_ids: list[str] = Field(default_factory=list)
    status: Literal["RUNNING", "PASS", "PARTIAL", "FAIL", "BLOCKED"] = "RUNNING"
    plan: Plan | None = None
    plan_version: int = 0
    completed_steps: list[str] = Field(default_factory=list)
    failed_steps: list[str] = Field(default_factory=list)
    blocked_steps: dict[str, str] = Field(default_factory=dict)
    attempts: dict[str, int] = Field(default_factory=dict)
    artifact_ids: list[str] = Field(default_factory=list)
    visualization_artifact_ids: list[str] = Field(default_factory=list)
    evaluator: EvaluationResult | None = None
    report: str = ""
    error_code: str | None = None
    error_message: str | None = None


def validate_plan(plan: Plan, *, max_steps: int = 12) -> None:
    """Validate DAG structure and allowed capabilities; raises ValueError on invalid plan."""
    if not plan.steps:
        raise ValueError("plan has no steps")
    if len(plan.steps) > max_steps:
        raise ValueError(f"plan exceeds max_steps={max_steps}")
    ids = [s.step_id for s in plan.steps]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate step_id in plan")
    id_set = set(ids)
    for step in plan.steps:
        if step.depends_on and any(dep not in id_set for dep in step.depends_on):
            raise ValueError(f"step {step.step_id} has unknown dependency")
        if step.step_id in step.depends_on:
            raise ValueError(f"step {step.step_id} depends on itself")
    # Cycle check (Kahn's algorithm)
    remaining = {s.step_id: set(s.depends_on) for s in plan.steps}
    ordered: list[str] = []
    while remaining:
        ready = [sid for sid, deps in remaining.items() if not deps]
        if not ready:
            raise ValueError("plan contains a dependency cycle")
        for sid in ready:
            ordered.append(sid)
            del remaining[sid]
        for deps in remaining.values():
            deps.difference_update(ready)
