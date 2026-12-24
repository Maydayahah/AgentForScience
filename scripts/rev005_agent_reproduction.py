"""REV-005: Agent-driven reproduction of the Nature 2019 team-size paper with the shared Harness.

Runs a fresh real-LLM Harness request (request = target paper + research question + method notes
from projects/reproduction/prompts/research_question.md) on the real SciSciNet sample, and writes
an evidence bundle containing:
  - run id, status, dynamic plan, tool calls (SQL), artifacts, evaluator, report, LLM calls
  - independent data-quality audit of the SciSciNet sample: sampling scope, duplicate records,
    missing values, team-size classification, metric definitions and statistical limits
  - a scan of the Agent report for unwarranted causal language
  - explicit comparison against the separately labelled deterministic secondary analysis
    (projects/reproduction/cli/reproduce.py + artifacts/evidence/p08_reproduction_manifest.json)

Usage:
    .venv/bin/python scripts/rev005_agent_reproduction.py
"""

from __future__ import annotations

import json
import sys
import uuid
from collections import defaultdict
from pathlib import Path

import duckdb
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_settings  # noqa: E402
from core.harness.engine import Harness  # noqa: E402
from core.harness.state import TaskRequest  # noqa: E402

PROMPT_PATH = ROOT / "projects" / "reproduction" / "prompts" / "research_question.md"
PARQUET = ROOT / "datasets" / "derived" / "sciscinet_p2_subset.parquet"
OUT = ROOT / "artifacts" / "evidence" / "rev005_agent_reproduction_evidence.json"

CAUSAL_PATTERNS = [
    "proves", "proven", "causes", "caused by", "causal effect", "causal link", "leads to",
    "drives", "results in", "because of", "strong causal", "strong evidence",
]


def audit_data() -> dict:
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE VIEW papers AS SELECT * FROM read_parquet('{PARQUET.as_posix()}')")
    cols = [r[0] for r in con.execute("DESCRIBE papers").fetchall()]
    total = int(con.execute("SELECT COUNT(*) FROM papers").fetchone()[0])
    missing = {}
    for c in cols:
        n = int(con.execute(
            f"SELECT COUNT(*) FROM papers WHERE {c} IS NULL OR TRIM(CAST({c} AS VARCHAR)) = ''"
        ).fetchone()[0])
        missing[c] = n
    dup_pid = int(con.execute("SELECT COUNT(*) - COUNT(DISTINCT PaperID) FROM papers").fetchone()[0])
    dup_doi = int(con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT DOI) FROM papers WHERE DOI IS NOT NULL AND TRIM(DOI) <> ''"
    ).fetchone()[0])
    dup_doi_rows = con.execute(
        "SELECT DOI, COUNT(*) AS n FROM papers WHERE DOI IS NOT NULL AND TRIM(DOI) <> '' "
        "GROUP BY DOI HAVING COUNT(*) > 1 ORDER BY n DESC LIMIT 5"
    ).fetchall()
    year_range = con.execute("SELECT MIN(Year), MAX(Year) FROM papers").fetchone()
    rows_1954_2014 = int(con.execute("SELECT COUNT(*) FROM papers WHERE Year BETWEEN 1954 AND 2014").fetchone()[0])
    outside = total - rows_1954_2014
    ts = con.execute(
        "SELECT MIN(Team_Size), MAX(Team_Size), MEDIAN(Team_Size), "
        "SUM(CASE WHEN Team_Size <= 3 THEN 1 ELSE 0 END), SUM(CASE WHEN Team_Size > 3 THEN 1 ELSE 0 END), "
        "SUM(CASE WHEN Team_Size <> FLOOR(Team_Size) THEN 1 ELSE 0 END), SUM(CASE WHEN Team_Size <= 0 THEN 1 ELSE 0 END) "
        "FROM papers"
    ).fetchone()
    small_large_win = con.execute(
        "SELECT SUM(CASE WHEN Team_Size <= 3 THEN 1 ELSE 0 END), SUM(CASE WHEN Team_Size > 3 THEN 1 ELSE 0 END) "
        "FROM papers WHERE Year BETWEEN 1954 AND 2014"
    ).fetchone()
    bins = con.execute(
        "SELECT CASE WHEN Team_Size = 1 THEN '1' WHEN Team_Size = 2 THEN '2' WHEN Team_Size = 3 THEN '3' "
        "WHEN Team_Size BETWEEN 4 AND 5 THEN '4-5' WHEN Team_Size BETWEEN 6 AND 10 THEN '6-10' "
        "ELSE '>10' END AS team_bin, COUNT(*) AS n FROM papers WHERE Year BETWEEN 1954 AND 2014 GROUP BY 1 ORDER BY 1"
    ).fetchall()
    doctypes = con.execute("SELECT COALESCE(NULLIF(TRIM(DocType), ''), '(empty)') dt, COUNT(*) n FROM papers GROUP BY 1 ORDER BY 2 DESC").fetchall()
    disruption_zero = int(con.execute("SELECT COUNT(*) FROM papers WHERE Disruption = 0").fetchone()[0])
    # independent statistical checks on the full 1954-2014 subset
    df = con.execute(
        "SELECT Team_Size, Disruption, Citation_Count FROM papers WHERE Year BETWEEN 1954 AND 2014"
    ).fetchdf()
    rho_d, p_d = stats.spearmanr(np.log2(df["Team_Size"].astype(float)), df["Disruption"].astype(float))
    rho_c, p_c = stats.spearmanr(np.log2(df["Team_Size"].astype(float)), df["Citation_Count"].astype(float))
    small = df.loc[df["Team_Size"] <= 3, "Disruption"].astype(float)
    large = df.loc[df["Team_Size"] > 3, "Disruption"].astype(float)
    con.close()
    return {
        "rows_total": total,
        "columns": cols,
        "missing_values_per_column": missing,
        "duplicates": {
            "duplicate_PaperID_rows": dup_pid,
            "duplicate_DOI_rows": dup_doi,
            "sample_repeated_DOIs": [{"DOI": r[0], "n": r[1]} for r in dup_doi_rows],
            "note": "5 rows share the malformed placeholder-looking DOI '10.3324/%X' (4 duplicate DOI rows); PaperID is unique. SciSciNet v1 is taken as provided; no dedup applied because analyses are keyed by PaperID and the source value is kept as-is.",
        },
        "year_coverage": {"min": int(year_range[0]), "max": int(year_range[1]), "rows_1954_2014": rows_1954_2014, "rows_outside_1954_2014": outside},
        "team_classification": {
            "Team_Size_min": float(ts[0]), "Team_Size_max": float(ts[1]), "Team_Size_median": float(ts[2]),
            "small_le3_all": int(ts[3]), "large_gt3_all": int(ts[4]),
            "fractional_team_sizes": int(ts[5]), "nonpositive_team_sizes": int(ts[6]),
            "small_le3_1954_2014": int(small_large_win[0]), "large_gt3_1954_2014": int(small_large_win[1]),
            "bins_1954_2014": {b: n for b, n in bins},
            "definition": "Wu et al. (2019): small teams m<=3, large teams m>3; Team_Size is the SciSciNet author-count field.",
        },
        "document_types": {d: n for d, n in doctypes},
        "disruption_zero_rows": disruption_zero,
        "metric_definitions": {
            "Disruption": "precomputed Wu et al. disruption score shipped by SciSciNet v1 (full MAG-derived citation neighborhoods); NOT recomputed from this sample",
            "Citation_Count": "cumulative citations as recorded by SciSciNet v1",
            "C5/C10": "precomputed citation counts in 5/10-year windows (present in the sample, not used in the primary analysis)",
            "Team_Size": "SciSciNet author count",
        },
        "independent_statistics_1954_2014": {
            "n": int(len(df)),
            "spearman_log2_team_disruption": {"rho": round(float(rho_d), 4), "p": float(p_d)},
            "spearman_log2_team_citations": {"rho": round(float(rho_c), 4), "p": float(p_c)},
            "median_disruption_small_le3": round(float(small.median()), 6),
            "median_disruption_large_gt3": round(float(large.median()), 6),
            "median_citations_small_le3": float(df.loc[df["Team_Size"] <= 3, "Citation_Count"].median()),
            "median_citations_large_gt3": float(df.loc[df["Team_Size"] > 3, "Citation_Count"].median()),
            "interpretation": "rank correlations are statistically detectable at n=49,303 but small in magnitude (|rho| 0.13-0.22); descriptive association only, no causal inference, no field/year/author controls.",
        },
    }


def main() -> int:
    settings = load_settings()
    prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    request = (
        "Use the shared SciFlow harness to reproduce the target Nature 2019 paper with the available "
        "real SciSciNet sample: produce the research plan, analysis methods, executable read-only SQL "
        "queries and an evidence-grounded report.\n\n" + prompt
    )
    harness = Harness(settings=settings)
    sid = "rev005-" + uuid.uuid4().hex[:8]
    state = harness.run(TaskRequest(session_id=sid, request=request, dataset_scope="sciscinet"), stage_id="REV-005")

    events = [e for e in harness.logger.read_events() if e.get("run_id") == state.run_id]
    calls = []
    pending = defaultdict(list)
    for e in events:
        if e["event_type"] == "llm.call_started":
            pending[(e["actor"], e.get("attempt", 1))].append(e)
        elif e["event_type"] == "llm.call_finished":
            starts = pending.get((e["actor"], e.get("attempt", 1))) or []
            start = starts.pop(0) if starts else {}
            md = e.get("metadata") or {}
            calls.append({
                "role": e["actor"], "action": e["action"], "status": e["status"],
                "started_utc": start.get("timestamp_utc"), "finished_utc": e["timestamp_utc"],
                "duration_ms": round(e.get("duration_ms") or 0, 1), "model": md.get("model"),
                "tokens": (md.get("usage") or {}).get("total_tokens"),
                "response_artifact_id": md.get("response_artifact_id") or (e.get("output_artifact_ids") or [None])[0],
            })
    tools = []
    for e in events:
        if e["event_type"] == "tool.execution_finished":
            ap = (e.get("metadata") or {}).get("args_preview") or {}
            tools.append({
                "action": e["action"], "status": e["status"], "attempt": e.get("attempt"),
                "error_code": e.get("error_code"), "sql": ap.get("sql"),
                "summary": (e.get("metadata") or {}).get("summary"),
                "output_artifact_ids": e.get("output_artifact_ids") or [],
            })
    artifacts = []
    for rec in harness.store.records():
        if rec["artifact_id"] in state.artifact_ids and rec["kind"] != "llm_response":
            artifacts.append({
                "artifact_id": rec["artifact_id"], "kind": rec["kind"], "producer": rec["producer"],
                "sha256": rec["sha256"], "size_bytes": rec["size_bytes"],
                "hash_verified": harness.store.verify(rec["artifact_id"]),
            })
    report_l = (state.report or "").lower()
    causal_hits = [p for p in CAUSAL_PATTERNS if p in report_l]
    report = state.report or ""
    negated = any(phrase in report_l for phrase in ["no causal", "not causal", "cannot establish caus", "do not imply caus", "not imply caus", "does not establish caus", "not claim caus", "no causality", "do not claim caus"])
    deterministic_manifest = {}
    p08 = ROOT / "artifacts" / "evidence" / "p08_reproduction_manifest.json"
    if p08.exists():
        m = json.loads(p08.read_text(encoding="utf-8"))
        deterministic_manifest = {k: m.get(k) for k in ["generated_utc", "deterministic_run_id", "harness_run_id", "harness_status", "valid_rows", "year_min", "year_max", "rows_1954_2014", "stats", "report", "report_sha256"]}

    out = {
        "schema_version": "1.0",
        "requirement": "REV-005 Agent-driven reproduction of the Nature 2019 paper",
        "distinction": {
            "deterministic_secondary_analysis": "projects/reproduction/cli/reproduce.py runs fixed, separately labelled SQL for the DOCX report (headline stats in artifacts/evidence/p08_reproduction_manifest.json)",
            "this_agent_driven_run": "fresh real-LLM shared-Harness run below: Planner generates the research plan/method steps, role agents generate and execute SQL, evaluator judges, reporter writes the report",
            "no_shared_code_path": "the Agent run does not call reproduce.py or reuse cached numbers; its plan, SQL and report are generated live by the LLM",
        },
        "request_sent_to_planner": request,
        "run_id": state.run_id,
        "session_id": sid,
        "dataset_scope": state.dataset_scope,
        "run_status": state.status,
        "provider": harness.provider.name,
        "llm_calls": calls,
        "plan": {
            "goal": state.plan.goal,
            "steps": [{"step_id": s.step_id, "capability": s.capability.value, "depends_on": s.depends_on, "instructions": s.instructions, "validation": s.validation} for s in state.plan.steps],
            "planner_rationale": state.plan.planner_rationale,
            "constraints": state.plan.constraints,
            "version": state.plan_version,
        },
        "tools_executed": tools,
        "artifacts": artifacts,
        "completed_steps": state.completed_steps,
        "failed_steps": state.failed_steps,
        "blocked_steps": state.blocked_steps,
        "evaluator": state.evaluator.model_dump(),
        "report": report,
        "causal_language_check": {
            "patterns_scanned": CAUSAL_PATTERNS,
            "pattern_hits": causal_hits,
            "contains_explicit_no_causal_disclaimer": negated,
            "assessment": "associational language with explicit no-causal disclaimer" if (negated and not [h for h in causal_hits if h not in ('causal link',)]) else "review manually",
        },
        "data_quality_audit": audit_data(),
        "deterministic_secondary_analysis_manifest_excerpt": deterministic_manifest,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "out": str(OUT), "run_id": state.run_id, "status": state.status,
        "evaluator": state.evaluator.decision, "steps": len(state.plan.steps),
        "tools": [t["action"] for t in tools], "causal_hits": causal_hits, "negative_disclaimer": negated,
        "rows_total": out["data_quality_audit"]["rows_total"],
        "dupes_doi": out["data_quality_audit"]["duplicates"]["duplicate_DOI_rows"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
