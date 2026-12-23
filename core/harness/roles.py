"""Generic role-specific LLM adapters. No case-specific prompt templates."""

from __future__ import annotations

import json
import time
from typing import Any

from core.agent.provider import LLMMessage, LLMProvider, LLMUnavailableError, parse_json_object
from core.observability.events import EventLogger

PROMPT_TEMPLATE_VERSION = "roles-v1"

ROLE_INSTRUCTIONS: dict[str, str] = {
    "data_agent": (
        "You are the Data Agent. Understand the real dataset, select filters/joins/aggregations, "
        "and document provenance. Return ONLY JSON: {\"tool\": \"dataset.inspect_schema\" or "
        "\"dataset.query_sql\", \"args\": {...}, \"rationale\": string}. "
        "Use only the declared tool catalog; never invent data."
    ),
    "analysis_agent": (
        "You are the Analysis Agent. Compute the analysis required by the step using real data only. "
        "Return ONLY JSON: {\"tool\": \"dataset.query_sql\" or \"graph.build\", \"args\": {...}, "
        "\"rationale\": string}. SQL must be a single read-only SELECT/WITH statement. "
        "For graph.build, provide node_sql(node_id,label,group), edge_sql(source,target,weight), "
        "and optional hierarchy_sql(node_id,parent,level)."
    ),
    "visualization_agent": (
        "You are the Visualization Agent. Choose an appropriate algorithmic representation for the "
        "requested analysis and generate a complete, interactive visualization artifact. "
        "Return ONLY JSON: {\"tool\": \"viz.publish\", \"args\": {\"title\": ..., "
        "\"engine\": \"html_standalone\", \"content\": \"<div id='sciflow-visual'>...</div><script>...</script>\", "
        "\"data_artifact_ids\": [...], \"libs\": [...] (optional, e.g. ['d3@7.9.0']), "
        "\"required_interactions\": [...], \"explanation\": string}, \"rationale\": string}.\n"
        "Rules: embed ALL data inline as JSON inside the HTML; NO external URLs, NO script src, "
        "NO fetch/XHR, NO window.top/parent. Implement real interactive controls (hover tooltip, "
        "click/select, zoom or filter). Ground every displayed number in the provided data artifacts. "
        "Select layout algorithms from the catalog or implement them in self-contained JS; "
        "for hierarchical edge bundling use a real hierarchy and bundled cubic/B-spline paths, "
        "not plain curved links."
    ),
    "evaluator_agent": (
        "You are the Evaluator Agent. Judge whether the produced artifacts satisfy the user request "
        "and deterministic validation results. Return ONLY JSON: {\"decision\": \"pass\"|\"revise\"|"
        "\"uncertain\", \"criteria\": {name: bool}, \"evidence_artifact_ids\": [string], "
        "\"revision_instructions\": string, \"uncertainty\": string}. "
        "Do not claim semantic success when data or artifacts are missing."
    ),
    "reporter_agent": (
        "You are the Reporter Agent. Write a concise, evidence-grounded summary of the actual "
        "completed computation and artifacts. State sample sizes, filters, limitations and any "
        "failed or blocked steps honestly. Plain text or Markdown, no fabricated numbers."
    ),
}


class RoleAgent:
    def __init__(self, provider: LLMProvider, logger: EventLogger) -> None:
        self.provider = provider
        self.logger = logger

    def act(
        self,
        *,
        role: str,
        run_id: str,
        actor: str,
        instruction: str,
        context: dict[str, Any],
        attempt: int = 1,
        json_mode: bool = True,
        max_tokens: int = 6000,
    ) -> dict[str, Any] | str:
        system = ROLE_INSTRUCTIONS[role] + "\nTOOL CATALOG:\n" + json.dumps(context.get("catalog", []), ensure_ascii=False)
        user = json.dumps({"instruction": instruction, "context": context}, ensure_ascii=False, default=str)
        messages = [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user)]
        started = time.perf_counter()
        self.logger.emit(
            run_id=run_id, stage_id="P02", event_type="llm.call_started",
            actor=actor, action=f"{role}.act", status="RUNNING", attempt=attempt,
            metadata={"provider": self.provider.name, "model": self.provider.model, "prompt_template_version": PROMPT_TEMPLATE_VERSION, "role": role},
        )
        try:
            resp = self.provider.complete(messages, temperature=0.1, max_tokens=max_tokens, json_mode=json_mode)
        except LLMUnavailableError:
            self.logger.emit(
                run_id=run_id, stage_id="P02", event_type="llm.call_finished",
                actor=actor, action=f"{role}.act", status="BLOCKED", attempt=attempt,
                error_code="BLOCKED_LLM_CREDENTIALS", error_message="real LLM credentials not configured",
            )
            raise
        duration_ms = (time.perf_counter() - started) * 1000
        self.logger.emit(
            run_id=run_id, stage_id="P02", event_type="llm.call_finished",
            actor=actor, action=f"{role}.act", status="PASS", attempt=attempt,
            duration_ms=duration_ms,
            metadata={"provider": resp.provider, "model": resp.model, "usage": resp.usage, "prompt_template_version": PROMPT_TEMPLATE_VERSION, "role": role},
        )
        if not json_mode:
            return resp.content
        return parse_json_object(resp.content)
