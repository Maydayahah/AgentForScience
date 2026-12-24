"""Read-only forensic audit of a persisted SciFlow run.

Checks:
- run state, failed/blocked/completed steps and per-attempt tool events (SQL args when logged)
- artifact hash integrity
- independent DuckDB validation of graph edges / embedded HTML edges against author_stats.primary_field
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".sciflow" / "runtime"
ARTIFACTS = RUNTIME / "artifacts"


def load_events(run_id: str) -> list[dict[str, Any]]:
    path = RUNTIME / "build-events.jsonl"
    return [e for e in (json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()) if e.get("run_id") == run_id]


def load_state(run_id: str) -> dict[str, Any]:
    return json.loads((ARTIFACTS / run_id / "state.json").read_text(encoding="utf-8"))


def schema_columns(con: duckdb.DuckDBPyConnection) -> dict[str, dict[str, Any]]:
    out = {}
    for (t,) in con.execute("SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall():
        cols = con.execute(f"DESCRIBE SELECT * FROM {t}").fetchall()
        n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        out[t] = {"row_count": n, "columns": [{"name": c[0], "type": c[1]} for c in cols]}
    return out


def extract_embedded_edges(html: str) -> list[tuple[str, str]]:
    pat = re.compile(r'\{\s*"source"\s*:\s*"([^"]+)"\s*,\s*"target"\s*:\s*"([^"]+)"')
    return [(m.group(1), m.group(2)) for m in pat.finditer(html)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    run_id = args.run_id
    state = load_state(run_id)
    events = load_events(run_id)
    con = duckdb.connect(str(ROOT / "datasets" / "derived" / "ecnu_subset.duckdb"), read_only=True)
    schema = schema_columns(con)

    attempts: dict[str, list[dict[str, Any]]] = {}
    tool_calls: list[dict[str, Any]] = []
    sql_args_by_attempt: dict[str, dict[str, Any]] = {}
    started_meta: dict[tuple[str, str, int], dict[str, Any]] = {}
    for e in events:
        if e["event_type"] == "tool.execution_started":
            key = f"{e['actor']}:{e['action']}:attempt={e['attempt']}"
            sql_args_by_attempt[key] = (e.get("metadata") or {}).get("args_preview")
            started_meta[(e["actor"], e["action"], e["attempt"])] = e.get("metadata") or {}
        if e["event_type"] == "tool.execution_finished":
            meta_in = started_meta.get((e["actor"], e["action"], e["attempt"]), {})
            tool_calls.append({
                "actor": e["actor"], "tool": e["action"], "attempt": e["attempt"],
                "status": e["status"], "error_code": e.get("error_code"),
                "error_message": e.get("error_message"),
                "args_sha256": meta_in.get("args_sha256"),
                "args_preview": (e.get("metadata") or {}).get("args_preview") or meta_in.get("args_preview"),
            })
        if e["event_type"] in {"step.revise", "step.exhausted", "step.duplicate_failure", "step.blocked_by_dependency", "step.completed"}:
            attempts.setdefault(e["action"], []).append({
                "event_type": e["event_type"], "status": e["status"], "attempt": e["attempt"],
                "error_code": e.get("error_code"), "error_message": e.get("error_message"),
                "metadata": e.get("metadata") or {},
            })

    # Artifact hash integrity
    manifest = {}
    for line in (ARTIFACTS / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            manifest[r["artifact_id"]] = r
    artifact_checks = []
    for aid in state.get("artifact_ids", []):
        rec = manifest.get(aid)
        if not rec:
            artifact_checks.append({"artifact_id": aid, "present": False})
            continue
        p = ARTIFACTS / rec["relative_path"]
        import hashlib
        actual_sha = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
        artifact_checks.append({
            "artifact_id": aid, "kind": rec["kind"], "relative_path": rec["relative_path"],
            "manifest_size": rec["size_bytes"], "actual_size": p.stat().st_size if p.exists() else None,
            "hash_verified": actual_sha == rec["sha256"],
            "manifest_sha256": rec["sha256"], "actual_sha256": actual_sha,
        })

    # Graph validation
    graph_checks = None
    graph_rec = next((r for r in manifest.values() if r["artifact_id"] in state.get("artifact_ids", []) and r["kind"] == "graph_data"), None)
    if graph_rec:
        g = json.loads((ARTIFACTS / graph_rec["relative_path"]).read_text(encoding="utf-8"))
        fields = dict(con.execute("SELECT author_id, primary_field FROM author_stats").fetchall())
        same, diff, missing = 0, 0, 0
        for e in g["edges"]:
            fa, fb = fields.get(e["source"]), fields.get(e["target"])
            if fa is None or fb is None:
                missing += 1
            elif fa == fb:
                same += 1
            else:
                diff += 1
        truth_cross = con.execute(
            "SELECT e.author_a, e.author_b, e.weight FROM coauthor_edges e "
            "JOIN author_stats a ON a.author_id=e.author_a JOIN author_stats b ON b.author_id=e.author_b "
            "WHERE a.primary_field <> b.primary_field"
        ).fetchall()
        truth_pairs = {frozenset((a, b)) for a, b, _ in truth_cross}
        graph_pairs = {frozenset((e["source"], e["target"])) for e in g["edges"]}
        node_group_mismatch = sum(1 for n in g["nodes"] if fields.get(n["id"]) != n["group"])
        graph_checks = {
            "artifact_id": graph_rec["artifact_id"], "relative_path": graph_rec["relative_path"],
            "node_count": len(g["nodes"]), "edge_count": len(g["edges"]), "hierarchy_edges": len(g.get("hierarchy", [])),
            "edges_total_in_db": con.execute("SELECT COUNT(*) FROM coauthor_edges").fetchone()[0],
            "cross_field_edges_total_in_db": len(truth_cross),
            "edges_cross_field": diff, "edges_same_field_violations": same, "edges_missing_author": missing,
            "nodes_group_mismatch": node_group_mismatch,
            "graph_edges_subset_of_true_cross_field": graph_pairs.issubset(truth_pairs),
            "graph_edges_missing_vs_full_cross_field": len(truth_pairs - graph_pairs),
            "graph_data": g,
        }

    # Embedded HTML validation
    viz_checks = None
    viz_rec = next((r for r in manifest.values() if r["artifact_id"] in state.get("artifact_ids", []) and r["kind"] == "visualization"), None)
    if viz_rec:
        html = (ARTIFACTS / viz_rec["relative_path"]).read_text(encoding="utf-8")
        fields = dict(con.execute("SELECT author_id, primary_field FROM author_stats").fetchall())
        emb = extract_embedded_edges(html)
        same = sum(1 for a, b in emb if fields.get(a) is not None and fields.get(a) == fields.get(b))
        missing = sum(1 for a, b in emb if a not in fields or b not in fields)
        viz_checks = {
            "artifact_id": viz_rec["artifact_id"], "relative_path": viz_rec["relative_path"],
            "size_bytes": viz_rec["size_bytes"],
            "embedded_edge_objects_detected": len(emb),
            "embedded_edges_same_field_violations": same,
            "embedded_edges_missing_author": missing,
            "embedded_pairs_subset_of_graph": (set(map(frozenset, emb)).issubset(set(map(frozenset, [(e["source"], e["target"]) for e in graph_checks["graph_data"]["edges"]]))) if graph_checks and emb else None),
            "graph_edges_not_embedded": (len(graph_checks["graph_data"]["edges"]) - len(emb)) if graph_checks and emb else None,
            "graph_node_ids_found_in_html": sum(1 for n in graph_checks["graph_data"]["nodes"] if n["id"] in html) if graph_checks else None,
            "metadata_title": viz_rec.get("metadata", {}).get("title"),
            "metadata_explanation": (viz_rec.get("metadata", {}).get("explanation") or "")[:600],
        }

    out = {
        "run_id": run_id, "request": state["request"], "dataset_scope": state["dataset_scope"],
        "status": state["status"], "error_code": state.get("error_code"), "error_message": state.get("error_message"),
        "parent_run_id": state.get("parent_run_id"), "prior_artifact_ids": state.get("prior_artifact_ids"),
        "completed_steps": state.get("completed_steps"), "failed_steps": state.get("failed_steps", []),
        "blocked_steps": state.get("blocked_steps", {}), "attempts": state.get("attempts"),
        "plan": state.get("plan"), "evaluator": state.get("evaluator"), "report": state.get("report"),
        "database_schema": schema,
        "tool_calls": tool_calls,
        "step_events": attempts,
        "artifact_integrity": artifact_checks,
        "graph_validation": graph_checks,
        "visualization_validation": viz_checks,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    printable = json.loads(json.dumps(out, ensure_ascii=False, default=str))
    if printable.get("graph_validation"):
        printable["graph_validation"].pop("graph_data", None)
    print(json.dumps({k: v for k, v in printable.items() if k not in {"plan", "database_schema", "step_events"}}, ensure_ascii=False, indent=1)[:6000])


if __name__ == "__main__":
    main()
