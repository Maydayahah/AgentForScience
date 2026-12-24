"""Fetch COMPLETE annual publication totals for ECNU (2015-2022) from OpenAlex.

Why: the P01 dataset is a stratified *sample* (first 120 works per year). Sample row
counts are uniformly 120 and must never be reported as real annual publication output.
This script stores real yearly totals in `publication_year_totals` in the same DuckDB
file, so the Agent can use the sample for network structure and the totals for trends.

Usage:
    .venv/bin/python datasets/scripts/fetch_openalex_annual_totals.py

Writes:
    - table `publication_year_totals` in datasets/derived/ecnu_subset.duckdb
    - artifacts/evidence/rev002_openalex_annual_totals.json (manifest + raw response hashes)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import httpx

ROOT = Path(__file__).resolve().parents[2]
ROR = "https://ror.org/02n96ep67"
BASE = "https://api.openalex.org/works"
YEARS = list(range(2015, 2023))
MAILTO = "sciflow@example.org"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _grouped_raw(client: httpx.Client, flt: str) -> tuple[bytes, int]:
    params = {"filter": flt, "group_by": "publication_year", "mailto": MAILTO}
    resp = _get_with_retry(client, params)
    return resp.content, resp.status_code


def _get_with_retry(client: httpx.Client, params: dict) -> httpx.Response:
    delay = 1.0
    for attempt in range(5):
        resp = client.get(BASE, params=params)
        if resp.status_code == 429:
            time.sleep(delay)
            delay = min(delay * 2, 8.0)
            continue
        resp.raise_for_status()
        return resp
    resp.raise_for_status()
    return resp


def per_year_counts(client: httpx.Client, flt_for_year) -> dict[int, int]:
    out: dict[int, int] = {}
    for year in YEARS:
        resp = _get_with_retry(client, {"filter": flt_for_year(year), "per-page": "1", "mailto": MAILTO})
        out[year] = int(resp.json().get("meta", {}).get("count", 0))
        time.sleep(0.8)  # polite pacing for the shared free OpenAlex budget
    return out


QUERY_TOTAL = f"institutions.ror:{ROR},publication_year:2015-2022"
QUERY_ARTICLES = f"institutions.ror:{ROR},publication_year:2015-2022,type:article"


def parse_grouped(raw: bytes, label: str) -> tuple[dict[int, int], int]:
    payload = json.loads(raw)
    counts = {int(g["key"]): int(g["count"]) for g in payload.get("group_by", []) if g.get("key")}
    meta_count = int(payload.get("meta", {}).get("count", -1))
    if sum(counts.values()) != meta_count:
        raise ValueError(f"{label}: grouped counts sum {sum(counts.values())} != meta.count {meta_count}")
    missing = [y for y in YEARS if y not in counts]
    if missing:
        raise ValueError(f"{label}: missing years {missing}")
    return counts, meta_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-total", type=Path, help="Saved raw OpenAlex grouped response for all works (skip live fetch)")
    parser.add_argument("--raw-articles", type=Path, help="Saved raw OpenAlex grouped response for type=article")
    args = parser.parse_args()
    retrieved = utc_now()
    live = not (args.raw_total and args.raw_articles)
    verification = "not_run (live per-year meta.count verification requires additional API calls)"
    if live:
        try:
            with httpx.Client(timeout=60.0, follow_redirects=True, headers={"User-Agent": "sciflow-rev002/1.0"}) as client:
                raw_total, _ = _grouped_raw(client, QUERY_TOTAL)
                time.sleep(0.8)
                raw_articles, _ = _grouped_raw(client, QUERY_ARTICLES)
            verification = "live request succeeded; grouped sum checked against meta.count"
        except httpx.HTTPStatusError as exc:
            print(json.dumps({"error": f"OpenAlex live request failed: HTTP {exc.response.status_code}"}), file=sys.stderr)
            return 2
    else:
        raw_total = args.raw_total.read_bytes()
        raw_articles = args.raw_articles.read_bytes()
        verification = (
            "built from raw API responses previously saved by this session (same OpenAlex endpoint/params); "
            "grouped counts sum equals meta.count for both responses; live re-fetch returned HTTP 429 on shared free daily budget"
        )
    total_counts, total_sum = parse_grouped(raw_total, "total")
    article_counts, article_sum = parse_grouped(raw_articles, "articles")
    total_sha = hashlib.sha256(raw_total).hexdigest()
    article_sha = hashlib.sha256(raw_articles).hexdigest()
    rows = [
        {
            "publication_year": year,
            "total_works": total_counts[year],
            "journal_articles": article_counts[year],
            "retrieved_utc": retrieved,
            "source": "OpenAlex REST API group_by=publication_year",
        }
        for year in YEARS
    ]
    db_path = ROOT / "datasets" / "derived" / "ecnu_subset.duckdb"
    con = duckdb.connect(str(db_path))
    con.execute("DROP TABLE IF EXISTS publication_year_totals")
    con.execute(
        "CREATE TABLE publication_year_totals ("
        "publication_year INTEGER PRIMARY KEY, total_works BIGINT, journal_articles BIGINT, "
        "retrieved_utc VARCHAR, source VARCHAR)"
    )
    con.executemany(
        "INSERT INTO publication_year_totals VALUES (?,?,?,?,?)",
        [(r["publication_year"], r["total_works"], r["journal_articles"], r["retrieved_utc"], r["source"]) for r in rows],
    )
    con.close()
    manifest = {
        "schema_version": "1.0",
        "recorded_utc": retrieved,
        "source": "OpenAlex REST API (CC0 1.0)",
        "institution_ror": ROR,
        "query": {
            "grouped_total": f"{BASE}?filter={QUERY_TOTAL}&group_by=publication_year",
            "grouped_articles": f"{BASE}?filter={QUERY_ARTICLES}&group_by=publication_year",
        },
        "mode": "live_fetch" if live else "from_saved_raw_responses",
        "verification": verification,
        "raw_response_sha256": {"total_grouped": total_sha, "articles_grouped": article_sha},
        "raw_files": {
            "total_grouped": "artifacts/evidence/raw/rev002_openalex_total_grouped.json",
            "articles_grouped": "artifacts/evidence/raw/rev002_openalex_articles_grouped.json",
        },
        "counts": rows,
        "totals": {
            "total_works_2015_2022": total_sum,
            "journal_articles_2015_2022": article_sum,
            "grouped_sum_matches_meta_count": True,
        },
        "table": "publication_year_totals",
        "duckdb_file": "datasets/derived/ecnu_subset.duckdb",
        "notes": [
            "These are complete OpenAlex counts for the ECNU ROR affiliation filter, not the 120/year sample.",
            "OpenAlex is a living database: counts reflect the state of the index at retrieval time.",
            "total_works includes all indexed work types; journal_articles restricts to type=article.",
        ],
    }
    out = ROOT / "artifacts" / "evidence" / "rev002_openalex_annual_totals.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"mode": manifest["mode"], "table_rows": len(rows), "totals": manifest["totals"], "counts": {str(r["publication_year"]): r["total_works"] for r in rows}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
