"""Generic role-specific LLM adapters. No case-specific prompt templates."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from typing import Any

from core.agent.provider import LLMMessage, LLMProvider, LLMUnavailableError, parse_json_object
from core.observability.events import EventLogger

PROMPT_TEMPLATE_VERSION = "roles-v4"

ROLE_INSTRUCTIONS: dict[str, str] = {
    "data_agent": (
        "You are the Data Agent. Understand the real dataset, select filters/joins/aggregations, "
        "and document provenance. Return ONLY JSON: {\"tool\": \"dataset.inspect_schema\" or "
        "\"dataset.query_sql\", \"args\": {...}, \"rationale\": string}. "
        "Use only the declared tool catalog; never invent data. "
        "Read dataset_notes and every table's notes[].complete/notes[].caveats before choosing a table: "
        "when a table is marked as a sample (complete=false), its row counts describe the sample only and must "
        "never be presented as population totals; for population-level totals/trends use the table whose notes "
        "mark it complete=true (for example a totals/aggregate table). State the chosen table and filters in rationale."
    ),
    "analysis_agent": (
        "You are the Analysis Agent. Compute the analysis required by the step using real data only. "
        "Return ONLY JSON: {\"tool\": \"dataset.query_sql\" or \"graph.build\", \"args\": {...}, "
        "\"rationale\": string}. SQL must be a single read-only SELECT/WITH statement. "
        "For graph.build, provide node_sql(node_id,label,group), edge_sql(source,target,weight), "
        "and optional hierarchy_sql(node_id,parent,level). "
        "Respect dataset_notes: use sample tables only for within-sample analyses (networks, field composition) "
        "and complete/totals tables for population-level statistics; never relabel sample counts as totals. "
        "When a step reorganizes or restyles an existing graph without changing its data (the same network/nodes/edges), "
        "call graph.build with source_graph_artifact_id set to that graph_data artifact id (found in artifact metadata, "
        "e.g. validated_graph_artifact_id) and omit node_sql/edge_sql, so nodes and edges are preserved exactly; add "
        "hierarchy_mode='group' to derive a root -> group -> node hierarchy from node.group. Do not recompute a "
        "different graph when the request refers to the same network."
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
        "When you reference a graph_data artifact, prefer writing the data expression as "
        "\"var DATA = __SCIFLOW_DATA__;\" (the tool replaces __SCIFLOW_DATA__ with the exact referenced "
        "graph JSON containing nodes/edges/hierarchy). If you inline data manually it must match the "
        "referenced graph artifact exactly: same node ids, labels, groups, edges and weights; otherwise "
        "viz.publish fails with VIZ_DATA_MISMATCH and you must revise. "
        "Select layout algorithms from the catalog or implement them in self-contained JS; "
        "for hierarchical edge bundling use a real hierarchy and bundled cubic/B-spline paths, "
        "not plain curved links. "
        "d3 runtime rules: d3.cluster(), d3.tree(), d3.pack(), d3.partition() and d3.treemap() require a "
        "d3.hierarchy node, not a plain nested object - always call layout(d3.hierarchy(rootObj, function(d){return d.children;})) "
        "or a d3.stratify() result; passing a plain object throws a TypeError at runtime and leaves the chart empty. "
        "Ensure every helper, variable and DOM id referenced in the script exists and the script executes without "
        "exceptions before declaring the visualization done. "
        "d3 runtime rules: d3.cluster(), d3.tree(), d3.pack(), d3.partition() and d3.treemap() require a "
        "d3.hierarchy node, not a plain nested object - always call layout(d3.hierarchy(rootObj, function(d){return d.children;})) "
        "or a d3.stratify() result; passing a plain object throws a TypeError at runtime and leaves the chart empty. "
        "Ensure every helper, variable and DOM id referenced in the script exists and the script executes without "
        "exceptions before declaring the visualization done. "
        "Layout: the artifact is shown inside a resizable pane, not a full browser page. Set "
        "html,body{margin:0;height:100%;overflow:hidden}, make the #sciflow-visual root fill the "
        "viewport (width:100%;height:100%;display:flex;flex-direction:column), measure the chart "
        "container with clientWidth/clientHeight, give SVGs a viewBox with width/height 100% and "
        "preserveAspectRatio='xMidYMid meet', and redraw on resize (ResizeObserver or window resize) "
        "so titles, axes, labels and network nodes are never clipped and no internal page scroll is needed."
    ),
    "evaluator_agent": (
        "You are the Evaluator Agent. Judge whether the produced artifacts satisfy the user request "
        "and deterministic validation results. Return ONLY JSON: {\"decision\": \"pass\"|\"revise\"|"
        "\"uncertain\", \"criteria\": {name: bool}, \"evidence_artifact_ids\": [string], "
        "\"revision_instructions\": string, \"uncertainty\": string}. "
        "Do not claim semantic success when data or artifacts are missing. Use dataset_notes and schema notes: "
        "if a result or chart presents counts from a table documented as a sample (complete=false) as if they were "
        "population totals, return decision 'revise' and explain. When the request refers to prior results "
        "(prior_artifacts present), check that the new artifacts actually reuse the referenced data: compare graph "
        "node_count/edge_count and query row counts with the prior artifacts (source_graph_artifact_id / "
        "reused_source_graph_artifact_id). For artifacts too large to read in full, rely on validated manifest "
        "metadata (embedded_nodes, embedded_edges, validated_graph_artifact_id, reused_source_graph_artifact_id, "
        "required_interactions) and tool validation results; return 'revise' only for a concrete mismatch or missing "
        "requirement, and always give actionable revision_instructions when decision is 'revise'."
    ),
    "reporter_agent": (
        "You are the Reporter Agent. Write a concise, evidence-grounded summary of the actual "
        "completed computation and artifacts. State sample sizes, filters, limitations and any "
        "failed or blocked steps honestly, and follow dataset_notes caveats (e.g. sampled vs complete totals). "
        "Plain text or Markdown, no fabricated numbers."
    ),
}


class RoleAgent:
    def __init__(self, provider: LLMProvider, logger: EventLogger, store: Any | None = None) -> None:
        self.provider = provider
        self.logger = logger
        self.store = store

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
        response_artifact_id = None
        if self.store is not None:
            try:
                clean_content = self.logger.redactor.redact(resp.content)
                rec = self.store.put(
                    kind="llm_response",
                    relative_path=f"{run_id}/llm/{role}_{attempt}_{uuid.uuid4().hex[:8]}.json",
                    content=json.dumps({
                        "role": role, "attempt": attempt, "provider": resp.provider, "model": resp.model,
                        "usage": resp.usage, "content": clean_content,
                    }, ensure_ascii=False).encode("utf-8"),
                    content_type="application/json", producer=actor,
                    metadata={"role": role, "attempt": attempt, "prompt_template_version": PROMPT_TEMPLATE_VERSION, "content_chars": len(resp.content)},
                )
                response_artifact_id = rec["artifact_id"]
            except Exception:  # noqa: BLE001 - evidence persistence must not break the run
                response_artifact_id = None
        self.logger.emit(
            run_id=run_id, stage_id="P02", event_type="llm.call_finished",
            actor=actor, action=f"{role}.act", status="PASS", attempt=attempt,
            duration_ms=duration_ms,
            output_artifact_ids=[response_artifact_id] if response_artifact_id else [],
            metadata={"provider": resp.provider, "model": resp.model, "usage": resp.usage, "prompt_template_version": PROMPT_TEMPLATE_VERSION, "role": role,
                      "response_artifact_id": response_artifact_id, "response_sha256": hashlib.sha256(resp.content.encode("utf-8")).hexdigest()},
        )
        if not json_mode:
            return resp.content
        return parse_json_object(resp.content)
