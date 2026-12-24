"""REV-005 evidence check: report numbers vs query artifacts vs independent recomputation vs embedded viz data.

For a completed Harness run on the real SciSciNet sample this script:
  1. independently recomputes the main statistics from datasets/derived/sciscinet_p2_subset.parquet
     (pandas/scipy, independent of the run's SQL): frame size, team-size groups, missingness,
     mean disruption / citations, observation-level percentile ranks, and standard tie-corrected
     Spearman rank correlations (average ranks);
  2. checks that the run's query_result artifacts contain those independently computed values
     (layout-agnostic: matched by metric/section name patterns and numeric value);
  3. validates the visualization artifact's inline numeric data (arrays and nested data objects)
     against its referenced query artifacts (VIZ_DATA_UNVERIFIED guard) and checks that the core
     results are embedded and match the query results;
  4. checks that the key numbers claimed in the Agent report appear as correctly rounded values
     of the independently recomputed results;
  5. records the evaluator decision, run status and all individual check outcomes in a JSON evidence file.

Usage:
    .venv/bin/python scripts/rev005_report_consistency.py \
        --run-id <run_id> --out artifacts/evidence/rev005_report_query_consistency.json
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_settings  # noqa: E402
from core.observability.artifacts import ArtifactStore  # noqa: E402
from core.observability.events import EventLogger  # noqa: E402
from core.tools.catalog import (  # noqa: E402
    _extract_js_arrays,
    _extract_js_objects,
    _number_traceable,
    validate_html_data_provenance,
)

PARQUET = ROOT / "datasets" / "derived" / "sciscinet_p2_subset.parquet"
MANIFEST = ROOT / ".sciflow" / "runtime" / "artifacts" / "manifest.jsonl"
EVIDENCE_IN = ROOT / "artifacts" / "evidence" / "rev005_agent_reproduction_evidence.json"
OUT_DEFAULT = ROOT / "artifacts" / "evidence" / "rev005_report_query_consistency.json"

CAUSAL_PATTERNS = [
    "proves", "proven", "causes", "caused by", "causal effect", "causal link", "leads to",
    "drives", "results in", "because of", "strong causal", "strong evidence",
]


def approx(a: float, b: float, *, rel: float = 1e-6, abs_tol: float = 1e-9) -> bool:
    if a is None or b is None:
        return False
    return math.isclose(float(a), float(b), rel_tol=rel, abs_tol=abs_tol)


def independent_stats() -> dict:
    """Recompute statistics directly from the Parquet sample using pandas/scipy (independent of run SQL)."""
    con = duckdb.connect(":memory:")
    df = con.execute(
        "SELECT Team_Size, Disruption, Citation_Count, C5, C10, Institution_Count, Year, DocType "
        "FROM read_parquet(?)",
        [PARQUET.as_posix()],
    ).df()
    con.close()
    frame = df[
        df["Disruption"].notna()
        & (df["Team_Size"] > 0)
        & df["Year"].notna()
        & df["Citation_Count"].notna()
    ].copy()
    n = len(frame)
    team = frame["Team_Size"].astype(float)

    def pct_rank(series: pd.Series) -> pd.Series:
        ranks = series.rank(method="min", ascending=True)
        return (ranks - 1.0) / (n - 1.0)

    frame["pr_disruption"] = pct_rank(frame["Disruption"].astype(float))
    frame["pr_citation"] = pct_rank(frame["Citation_Count"].astype(float))
    small = frame[team <= 3]
    large = frame[team > 3]

    def bin_label(v: float) -> str:
        if v <= 10:
            return str(float(v))
        return "11+" if v <= 20 else "other"

    frame["team_bin"] = team.map(bin_label)

    def grp(g: pd.DataFrame) -> dict:
        return {
            "n": int(len(g)),
            "mean_disruption": float(g["Disruption"].mean()),
            "median_disruption": float(g["Disruption"].median()),
            "mean_citation_count": float(g["Citation_Count"].mean()),
            "median_citation_count": float(g["Citation_Count"].median()),
            "mean_percentile_rank_disruption": float(g["pr_disruption"].mean()),
            "mean_percentile_rank_citation_count": float(g["pr_citation"].mean()),
            "q25_disruption": float(g["Disruption"].quantile(0.25)),
            "q75_disruption": float(g["Disruption"].quantile(0.75)),
        }

    bins = {}
    for label, g in frame.groupby("team_bin"):
        if label == "other":
            continue
        bins[label] = {
            "n": int(len(g)),
            "mean_disruption": float(g["Disruption"].mean()),
            "mean_citation_count": float(g["Citation_Count"].mean()),
            "mean_pr_disruption": float(g["pr_disruption"].mean()),
            "mean_pr_citation": float(g["pr_citation"].mean()),
        }

    spearman_d = float(stats.spearmanr(team, frame["Disruption"].astype(float)).statistic)
    spearman_c = float(stats.spearmanr(team, frame["Citation_Count"].astype(float)).statistic)
    missing = {
        "C10": int(frame["C10"].isna().sum()),
        "C5": int(frame["C5"].isna().sum()),
        "Institution_Count": int(frame["Institution_Count"].isna().sum()),
    }

    return {
        "n_frame": int(n),
        "rows_parquet_total": int(len(df)),
        "min_year": int(frame["Year"].min()),
        "max_year": int(frame["Year"].max()),
        "distinct_doctype": int(frame["DocType"].nunique()),
        "team_small": grp(small),
        "team_large": grp(large),
        "missing": missing,
        "nonnull": {k: int(n - v) for k, v in missing.items()},
        "bins": bins,
        "spearman": {
            "Team_Size_vs_Disruption": spearman_d,
            "Team_Size_vs_Citation_Count": spearman_c,
        },
        "spearman_method": "scipy.stats.spearmanr (standard tie-corrected Spearman: Pearson correlation of average ranks)",
        "rows_1954_2014": int(((frame["Year"] >= 1954) & (frame["Year"] <= 2014)).sum()),
    }


def load_run(run_id: str) -> dict:
    run_dir = ROOT / ".sciflow" / "runtime" / "artifacts" / run_id
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    manifest = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("relative_path", "").startswith(run_id + "/"):
            manifest[rec["artifact_id"]] = rec
    queries = []
    for aid, rec in manifest.items():
        if rec["kind"] == "query_result":
            obj = json.loads((ROOT / ".sciflow" / "runtime" / "artifacts" / rec["relative_path"]).read_text(encoding="utf-8"))
            queries.append({"artifact_id": aid, "path": rec["relative_path"], "sql": obj.get("sql", ""), "rows": obj.get("rows", [])})
    viz = None
    viz_id = state.get("visualization_artifact_ids", [])[-1] if state.get("visualization_artifact_ids") else None
    if viz_id and viz_id in manifest:
        rec = manifest[viz_id]
        viz = {
            "artifact_id": viz_id,
            "path": rec["relative_path"],
            "parent_artifact_ids": rec.get("parent_artifact_ids", []),
            "metadata": rec.get("metadata", {}),
        }
    return {"state": state, "queries": queries, "viz": viz, "manifest": manifest}


def row_scalars(row: dict) -> list[tuple[str, float]]:
    """Yield (context-string, numeric-value) pairs from a query row in either long or wide layout."""
    out: list[tuple[str, float]] = []
    section = str(row.get("section", ""))
    if "metric" in row and "value" in row:
        value = row.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out.append((f"{section} {row.get('metric', '')}", float(value)))
        return out
    base = " ".join(str(v) for v in row.values() if isinstance(v, str))
    for k, v in row.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append((f"{section} {base} {k}", float(v)))
    return out


def all_scalars(queries: list[dict]) -> list[tuple[str, float, str]]:
    out: list[tuple[str, float, str]] = []
    for q in queries:
        for row in q["rows"]:
            if isinstance(row, dict):
                for ctx, val in row_scalars(row):
                    out.append((ctx, val, q["artifact_id"]))
    return out


def concept_defs(stats_data: dict) -> list[dict]:
    small, large = stats_data["team_small"], stats_data["team_large"]
    return [
        {"name": "frame_n", "regex": r"(?i)(overall_n|total_rows|analysis_frame_rows|frame_n|row_count)", "values": [stats_data["n_frame"]], "required": True},
        {"name": "small_n", "regex": r"(?i)(small.*_n\b|small_n|small.*\bn\b|count_Team_Size_le3|team_size.*le3)", "values": [small["n"]], "required": True},
        {"name": "large_n", "regex": r"(?i)(large.*_n\b|large_n|large.*\bn\b|count_Team_Size_gt3|team_size.*gt3)", "values": [large["n"]], "required": True},
        {"name": "small_mean_disruption", "regex": r"(?i)(small.*mean_?disruption|mean_?disruption.*small|m<=3.*mean_disruption)", "values": [small["mean_disruption"]], "required": True},
        {"name": "large_mean_disruption", "regex": r"(?i)(large.*mean_?disruption|mean_?disruption.*large|m>3.*mean_disruption)", "values": [large["mean_disruption"]], "required": True},
        {"name": "small_mean_citation", "regex": r"(?i)(small.*mean_?citation|mean_?citation.*small|m<=3.*mean_citation)", "values": [small["mean_citation_count"]], "required": True},
        {"name": "large_mean_citation", "regex": r"(?i)(large.*mean_?citation|mean_?citation.*large|m>3.*mean_citation)", "values": [large["mean_citation_count"]], "required": True},
        {"name": "spearman_disruption", "regex": r"(?i)(spearman.*disruption|disruption.*spearman)", "values": [stats_data["spearman"]["Team_Size_vs_Disruption"]], "required": True},
        {"name": "spearman_citation", "regex": r"(?i)(spearman.*citation|citation.*spearman)", "values": [stats_data["spearman"]["Team_Size_vs_Citation_Count"]], "required": True},
        {"name": "C5_missing_or_nonnull", "regex": r"(?i)(^|[^0-9])C5([^0-9]|$)", "values": [stats_data["missing"]["C5"], stats_data["nonnull"]["C5"]], "required": False},
        {"name": "C10_missing_or_nonnull", "regex": r"(?i)(^|[^0-9])C10([^0-9]|$)", "values": [stats_data["missing"]["C10"], stats_data["nonnull"]["C10"]], "required": False},
        {"name": "Institution_missing_or_nonnull", "regex": r"(?i)institution", "values": [stats_data["missing"]["Institution_Count"], stats_data["nonnull"]["Institution_Count"]], "required": False},
    ]


def query_checks(stats_data: dict, queries: list[dict]) -> tuple[dict, list[str]]:
    scalars = all_scalars(queries)
    checks: dict[str, dict] = {}
    problems: list[str] = []
    for c in concept_defs(stats_data):
        hits = []
        for ctx, val, aid in scalars:
            if re.search(c["regex"], ctx) and any(approx(val, target) for target in c["values"]):
                hits.append({"context": ctx, "value": val, "artifact_id": aid[:8]})
                break
        ok = bool(hits) or not c["required"]
        checks[c["name"]] = {"ok": ok, "required": c["required"], "expected": c["values"], "match": hits[:1]}
        if c["required"] and not hits:
            problems.append(f"query artifacts lack independently recomputed {c['name']} ({c['values']})")
    bins = stats_data["bins"]
    if "1.0" in bins:
        target = bins["1.0"]["mean_pr_disruption"]
        hit = next(((ctx, val) for ctx, val, _ in scalars if re.search(r"(?i)1\.0.*mean_percentile|mean_percentile.*1\.0", ctx) and approx(val, target)), None)
        checks["bin_m1_mean_pr_disruption"] = {"ok": bool(hit), "required": False, "expected": [target], "match": [{"context": hit[0], "value": hit[1]}] if hit else []}
    return checks, problems


def viz_data_numbers(html: str) -> tuple[dict[str, int], list[float]]:
    """Extract numeric literals from agent inline arrays and nested data objects (strings stripped)."""
    arrays: dict[str, int] = {}
    numbers: list[float] = []
    for name, raw in _extract_js_arrays(html):
        try:
            parsed = json.loads(raw)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(parsed, list) and parsed and all(isinstance(x, dict) for x in parsed):
            arrays[name] = len(parsed)
            text = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '""', json.dumps(parsed))
            numbers += [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", text)]
    for name, raw in _extract_js_objects(html):
        if "function" in raw or "=>" in raw or "return " in raw:
            continue
        stripped = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '""', raw)
        nums = [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", stripped)]
        if len(nums) < 8:
            continue
        arrays[name] = len(nums)
        numbers += nums
    return arrays, numbers


def viz_checks(viz: dict | None, stats_data: dict) -> tuple[dict, list[str]]:
    out: dict = {}
    problems: list[str] = []
    if not viz:
        return {"ok": False, "error": "no visualization artifact in run"}, ["viz: missing visualization artifact"]
    settings = load_settings()
    logger = EventLogger(settings.runtime_root / "build-events.jsonl")
    store = ArtifactStore(settings.runtime_root / "artifacts", redactor=logger.redactor)
    html = (ROOT / ".sciflow" / "runtime" / "artifacts" / viz["path"]).read_text(encoding="utf-8")
    parents = viz["parent_artifact_ids"]
    try:
        prov = validate_html_data_provenance(html, store, parents)
        out["provenance"] = {"ok": True, **prov}
    except ValueError as exc:
        out["provenance"] = {"ok": False, "error": str(exc)[:2000]}
        problems.append(f"viz provenance: {exc}")
    array_sizes, numbers = viz_data_numbers(html)
    out["data_containers"] = array_sizes
    out["numeric_literals_in_data"] = len(numbers)
    small, large = stats_data["team_small"], stats_data["team_large"]
    targets = [
        ("small_n", small["n"]),
        ("large_n", large["n"]),
        ("small_mean_disruption", small["mean_disruption"]),
        ("large_mean_disruption", large["mean_disruption"]),
        ("small_mean_citation", small["mean_citation_count"]),
        ("large_mean_citation", large["mean_citation_count"]),
    ]
    if "1.0" in stats_data["bins"]:
        targets.append(("bin_m1_mean_pr_disruption", stats_data["bins"]["1.0"]["mean_pr_disruption"]))
    embedded = {}
    for name, target in targets:
        found = any(_number_traceable(leaf, [target]) for leaf in numbers)
        embedded[name] = {"target": target, "present": found}
        if not found:
            problems.append(f"viz: core value {name} ({target}) not embedded in inline data")
    out["core_values_embedded"] = embedded
    out["ok"] = out["provenance"]["ok"] and not problems
    return out, problems


def report_checks(report: str, stats_data: dict) -> tuple[dict, list[str]]:
    text = report.replace("\u2212", "-").replace("\u2013", "-")
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    problems: list[str] = []

    def find_number(values: list[float], *, min_decimals: int = 3) -> dict | None:
        for m in re.finditer(r"(?<![\w.])-?\d+(?:\.\d+)?", text):
            tok = m.group(0)
            dec = len(tok.split(".")[1]) if "." in tok else 0
            for target in values:
                if abs(target) < 1:
                    if dec < min_decimals:
                        continue
                    if approx(float(tok), round(target, dec), rel=0, abs_tol=1e-12):
                        return {"token": tok, "decimals": dec, "target": target}
                else:
                    if "." in tok:
                        if dec >= min_decimals and approx(float(tok), round(target, dec), rel=0, abs_tol=1e-12):
                            return {"token": tok, "decimals": dec, "target": target}
                    elif abs(float(tok) - target) <= 1e-9:
                        return {"token": tok, "decimals": 0, "target": target}
        return None

    small, large = stats_data["team_small"], stats_data["team_large"]
    claims = [
        ("frame_n", [stats_data["n_frame"]], {"min_decimals": 0}, True),
        ("small_n", [small["n"]], {"min_decimals": 0}, True),
        ("large_n", [large["n"]], {"min_decimals": 0}, True),
        ("small_mean_disruption", [small["mean_disruption"]], {"min_decimals": 3}, True),
        ("large_mean_disruption", [large["mean_disruption"]], {"min_decimals": 3}, True),
        ("small_mean_citation", [small["mean_citation_count"]], {"min_decimals": 2}, True),
        ("large_mean_citation", [large["mean_citation_count"]], {"min_decimals": 2}, True),
        ("spearman_disruption", [stats_data["spearman"]["Team_Size_vs_Disruption"]], {"min_decimals": 3}, True),
        ("spearman_citation", [stats_data["spearman"]["Team_Size_vs_Citation_Count"]], {"min_decimals": 3}, True),
        ("C5_missing_or_nonnull", [stats_data["missing"]["C5"], stats_data["nonnull"]["C5"]], {"min_decimals": 0}, False),
        ("C10_missing_or_nonnull", [stats_data["missing"]["C10"], stats_data["nonnull"]["C10"]], {"min_decimals": 0}, False),
        ("Institution_missing_or_nonnull", [stats_data["missing"]["Institution_Count"], stats_data["nonnull"]["Institution_Count"]], {"min_decimals": 0}, False),
    ]
    out: dict[str, dict] = {}
    for name, values, kw, required in claims:
        hit = find_number(values, **kw)
        out[name] = {"required": required, "targets": [round(float(v), 8) for v in values], "found": hit is not None, "match": hit}
        if required and hit is None:
            problems.append(f"report missing/incorrect claim {name} (~{values})")
    causal_hits = [p for p in CAUSAL_PATTERNS if p in text.lower()]
    out["causal_hits"] = causal_hits
    if causal_hits:
        problems.append(f"report causal language: {causal_hits}")
    out["ok"] = not problems
    return out, problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    args = ap.parse_args()
    run_id = args.run_id
    if not run_id:
        ev = json.loads(EVIDENCE_IN.read_text(encoding="utf-8"))
        run_id = ev["run_id"]
    loaded = load_run(run_id)
    state = loaded["state"]
    stats_data = independent_stats()
    q_checks, q_problems = query_checks(stats_data, loaded["queries"])
    v_checks, v_problems = viz_checks(loaded["viz"], stats_data)
    r_checks, r_problems = report_checks(str(state.get("report", "")), stats_data)
    evaluator = state.get("evaluator") or {}
    all_problems = [f"query: {p}" for p in q_problems] + [f"viz: {p}" for p in v_problems] + [f"report: {p}" for p in r_problems]
    overall = (
        state.get("status") == "PASS"
        and evaluator.get("decision") == "pass"
        and not all_problems
    )
    result = {
        "run_id": run_id,
        "checked_at_utc": pd.Timestamp.now("UTC").isoformat(),
        "overall_pass": overall,
        "run_status": state.get("status"),
        "evaluator_decision": evaluator.get("decision"),
        "problems": all_problems,
        "checks": {
            "run_status_PASS": state.get("status") == "PASS",
            "evaluator_pass": evaluator.get("decision") == "pass",
            "query_artifacts_match_independent_recompute": not q_problems,
            "viz_inline_data_provenance_and_core_values": not v_problems,
            "report_claims_match_independent_recompute": not r_problems,
        },
        "evidence_artifact_ids": {
            "queries": [q["artifact_id"] for q in loaded["queries"]],
            "viz": loaded["viz"]["artifact_id"] if loaded["viz"] else None,
            "viz_parents": loaded["viz"]["parent_artifact_ids"] if loaded["viz"] else [],
        },
        "independent_recomputation": {
            "source": "datasets/derived/sciscinet_p2_subset.parquet (pandas/scipy, independent of run SQL)",
            "spearman_method": stats_data["spearman_method"],
            "n_frame": stats_data["n_frame"],
            "rows_parquet_total": stats_data["rows_parquet_total"],
            "min_year": stats_data["min_year"],
            "max_year": stats_data["max_year"],
            "distinct_doctype": stats_data["distinct_doctype"],
            "team_small": stats_data["team_small"],
            "team_large": stats_data["team_large"],
            "missing": stats_data["missing"],
            "nonnull": stats_data["nonnull"],
            "spearman": stats_data["spearman"],
            "bin_m1": stats_data["bins"].get("1.0"),
            "rows_1954_2014": stats_data["rows_1954_2014"],
        },
        "query_artifact_checks": q_checks,
        "viz_artifact_checks": v_checks,
        "report_claim_checks": r_checks,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RUN {run_id} status={result['run_status']} evaluator={result['evaluator_decision']} OVERALL_PASS={overall}")
    for p in all_problems[:30]:
        print(" -", p[:320])
    print("WROTE", out)
    return 0 if overall else 1


if __name__ == "__main__":
    raise SystemExit(main())
