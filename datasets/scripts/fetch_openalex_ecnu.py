"""Fetch a deterministic, small, real OpenAlex subset for East China Normal University.

Usage:
    .venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --max-works 800

Writes ignored raw JSONL and a DuckDB database with normalized tables.
All filters, query, timestamps, counts and hashes are recorded in a JSON manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.observability.events import EventLogger, utc_now

EINSTEIN_ROR = "https://ror.org/02n96ep67"  # East China Normal University (verified via OpenAlex institutions API)
OPENALEX_BASE = "https://api.openalex.org/works"
SELECT_FIELDS = ",".join(
    [
        "id",
        "doi",
        "title",
        "publication_year",
        "publication_date",
        "type",
        "cited_by_count",
        "authorships",
        "concepts",
        "referenced_works",
        "primary_location",
    ]
)


def fetch_works(per_year: int, years: range = range(2015, 2023), mailto: str = "sciflow@example.org") -> tuple[list[dict], dict]:
    """Stratified by publication year: first `per_year` works per year, deterministic sort."""
    works: list[dict] = []
    api_calls = 0
    year_totals: dict[str, int] = {}
    with httpx.Client(timeout=45.0, follow_redirects=True) as client:
        for year in years:
            params = {
                "filter": f"institutions.ror:{EINSTEIN_ROR},publication_year:{year}",
                "select": SELECT_FIELDS,
                "sort": "publication_date:desc",
                "per-page": str(min(per_year, 200)),
                "page": "1",
                "mailto": mailto,
            }
            resp = client.get(OPENALEX_BASE, params=params)
            resp.raise_for_status()
            payload = resp.json()
            api_calls += 1
            batch = payload.get("results", [])
            works.extend(batch[:per_year])
            year_totals[str(year)] = int(payload.get("meta", {}).get("count", 0))
    return works, {
        "api_calls": api_calls,
        "pagination": "page=1 per year (cursor paging requires an OpenAlex API key)",
        "sampling": f"stratified: first {per_year} works per year in publication_date:desc order",
        "total_available_per_year": year_totals,
        "total_available": sum(year_totals.values()),
    }


def normalize(works: list[dict]) -> dict[str, list[dict]]:
    works_rows = []
    author_rows = []
    concept_rows = []
    ref_rows = []
    institution_rows = []
    for w in works:
        wid = w["id"].rsplit("/", 1)[-1]
        works_rows.append(
            {
                "work_id": wid,
                "openalex_id": w["id"],
                "doi": w.get("doi"),
                "title": w.get("title"),
                "publication_year": w.get("publication_year"),
                "publication_date": w.get("publication_date"),
                "doc_type": w.get("type"),
                "cited_by_count": w.get("cited_by_count"),
                "primary_source": (w.get("primary_location") or {}).get("source", {}) or {},
            }
        )
        for pos, a in enumerate(w.get("authorships") or []):
            author = a.get("author") or {}
            aid = (author.get("id") or "").rsplit("/", 1)[-1] or None
            if not aid:
                continue
            author_rows.append(
                {
                    "work_id": wid,
                    "author_id": aid,
                    "author_name": author.get("display_name"),
                    "author_position": pos,
                    "is_corresponding": a.get("is_corresponding"),
                }
            )
            for inst in a.get("institutions") or []:
                iid = (inst.get("id") or "").rsplit("/", 1)[-1] or None
                if not iid:
                    continue
                institution_rows.append(
                    {
                        "work_id": wid,
                        "author_id": aid,
                        "institution_id": iid,
                        "institution_name": inst.get("display_name"),
                        "country_code": inst.get("country_code"),
                        "ror": inst.get("ror"),
                    }
                )
        for c in w.get("concepts") or []:
            cid = (c.get("id") or "").rsplit("/", 1)[-1] or None
            if not cid:
                continue
            concept_rows.append(
                {
                    "work_id": wid,
                    "concept_id": cid,
                    "concept_name": c.get("display_name"),
                    "score": c.get("score"),
                    "level": c.get("level"),
                }
            )
        for ref in w.get("referenced_works") or []:
            ref_rows.append({"work_id": wid, "ref_openalex_id": ref})
    return {
        "works": works_rows,
        "work_authors": author_rows,
        "work_concepts": concept_rows,
        "work_references": ref_rows,
        "work_institutions": institution_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-year", type=int, default=120)
    args = parser.parse_args()

    settings = load_settings()
    logger = EventLogger(settings.runtime_root / "build-events.jsonl")
    run_id = "p01-openalex-ecnu"
    started = time.time()
    logger.emit(
        run_id=run_id,
        stage_id="P01",
        event_type="fetch.start",
        actor="data_agent",
        action="fetch_openalex_ecnu_subset",
        status="RUNNING",
        metadata={"ror": EINSTEIN_ROR, "per_year": args.per_year, "years": "2015-2022"},
    )

    works, fetch_meta = fetch_works(args.per_year)
    raw_dir = settings.data_root / "openalex"
    derived_dir = settings.data_root.parent / "derived"
    raw_dir.mkdir(parents=True, exist_ok=True)
    derived_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / "ecnu_works_2015_2022.jsonl"
    raw_bytes = "\n".join(json.dumps(w, ensure_ascii=False, separators=(",", ":")) for w in works).encode("utf-8")
    with raw_path.open("wb") as fh:
        fh.write(raw_bytes)
        fh.flush()
        import os

        os.fsync(fh.fileno())

    tables = normalize(works)
    db_path = derived_dir / "ecnu_subset.duckdb"
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    con.execute("CREATE TABLE works (work_id VARCHAR PRIMARY KEY, openalex_id VARCHAR, doi VARCHAR, title VARCHAR, publication_year INTEGER, publication_date VARCHAR, doc_type VARCHAR, cited_by_count INTEGER, primary_source JSON)")
    con.executemany(
        "INSERT INTO works VALUES (?,?,?,?,?,?,?,?,?)",
        [
            (
                r["work_id"], r["openalex_id"], r["doi"], r["title"], r["publication_year"],
                r["publication_date"], r["doc_type"], r["cited_by_count"],
                json.dumps(r["primary_source"], ensure_ascii=False),
            )
            for r in tables["works"]
        ],
    )
    con.execute("CREATE TABLE work_authors (work_id VARCHAR, author_id VARCHAR, author_name VARCHAR, author_position INTEGER, is_corresponding BOOLEAN)")
    con.executemany("INSERT INTO work_authors VALUES (?,?,?,?,?)", [(r["work_id"], r["author_id"], r["author_name"], r["author_position"], r["is_corresponding"]) for r in tables["work_authors"]])
    con.execute("CREATE TABLE work_concepts (work_id VARCHAR, concept_id VARCHAR, concept_name VARCHAR, score DOUBLE, level INTEGER)")
    con.executemany("INSERT INTO work_concepts VALUES (?,?,?,?,?)", [(r["work_id"], r["concept_id"], r["concept_name"], r["score"], r["level"]) for r in tables["work_concepts"]])
    con.execute("CREATE TABLE work_references (work_id VARCHAR, ref_openalex_id VARCHAR)")
    con.executemany("INSERT INTO work_references VALUES (?,?)", [(r["work_id"], r["ref_openalex_id"]) for r in tables["work_references"]])
    con.execute("CREATE TABLE work_institutions (work_id VARCHAR, author_id VARCHAR, institution_id VARCHAR, institution_name VARCHAR, country_code VARCHAR, ror VARCHAR)")
    con.executemany("INSERT INTO work_institutions VALUES (?,?,?,?,?,?)", [(r["work_id"], r["author_id"], r["institution_id"], r["institution_name"], r["country_code"], r["ror"]) for r in tables["work_institutions"]])
    con.close()

    years = Counter(r["publication_year"] for r in tables["works"])
    authors = set(r["author_id"] for r in tables["work_authors"])
    concepts = Counter(r["concept_name"] for r in tables["work_concepts"] if r["level"] == 0)
    report = {
        "schema_version": "1.0",
        "run_id": run_id,
        "retrieved_utc": utc_now(),
        "source": "OpenAlex REST API",
        "source_url": OPENALEX_BASE,
        "institution_ror": EINSTEIN_ROR,
        "filter": "institutions.ror:https://ror.org/02n96ep67,publication_year:2015-2022",
        "sort": "publication_date:desc (page=1 per year, no API key required)",
        "license": "CC0 1.0 (OpenAlex)",
        "fetch_meta": fetch_meta,
        "raw_file": str(raw_path.relative_to(ROOT)),
        "raw_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "raw_bytes": len(raw_bytes),
        "duckdb_file": str(db_path.relative_to(ROOT)),
        "row_counts": {k: len(v) for k, v in tables.items()},
        "distinct_authors": len(authors),
        "year_counts": dict(sorted((str(k), v) for k, v in years.items())),
        "top_level0_concepts": concepts.most_common(20),
        "missingness": {
            "title_null": sum(1 for r in tables["works"] if not r["title"]),
            "doi_null": sum(1 for r in tables["works"] if not r["doi"]),
            "cited_by_count_null": sum(1 for r in tables["works"] if r["cited_by_count"] is None),
        },
        "duration_s": round(time.time() - started, 2),
    }
    report_path = ROOT / "artifacts" / "evidence" / "p01_openalex_manifest.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.emit(
        run_id=run_id,
        stage_id="P01",
        event_type="fetch.finished",
        actor="data_agent",
        action="fetch_openalex_ecnu_subset",
        status="PASS" if len(works) > 0 else "FAIL",
        duration_ms=(time.time() - started) * 1000,
        metadata={"works": len(works), "row_counts": report["row_counts"], "raw_sha256": report["raw_sha256"]},
    )
    print(json.dumps({"works": len(works), "row_counts": report["row_counts"], "distinct_authors": len(authors), "manifest": str(report_path)}))
    return 0 if len(works) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
