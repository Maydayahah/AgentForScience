"""Build documented real graph views from the ECNU OpenAlex DuckDB subset.

- coauthor_edges: undirected collaboration counts derived from real co-authorships.
- author_primary_field: primary level-0 concept by summed concept score across an author's works.
  Multiple memberships are resolved by this explicit deterministic rule (ties by concept_id).
- author_stats / field_stats: aggregation for filtering and hierarchy.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> int:
    db_path = ROOT / "datasets" / "derived" / "ecnu_subset.duckdb"
    con = duckdb.connect(str(db_path))
    authors = con.execute("SELECT work_id, author_id, author_name FROM work_authors").fetchall()
    concepts = con.execute(
        "SELECT wa.author_id, wc.concept_id, wc.concept_name, wc.score "
        "FROM work_authors wa JOIN work_concepts wc ON wa.work_id = wc.work_id "
        "WHERE wc.level = 0 AND wc.score IS NOT NULL"
    ).fetchall()
    years = con.execute("SELECT work_id, publication_year FROM works").fetchall()
    year_by_work = dict(years)

    pair_counts: Counter[tuple[str, str]] = Counter()
    pair_years: dict[tuple[str, str], set[int]] = defaultdict(set)
    author_works: dict[str, set[str]] = defaultdict(set)
    author_names: dict[str, str] = {}
    for work_id, author_id, author_name in authors:
        author_works[author_id].add(work_id)
        if author_name:
            author_names[author_id] = author_name
    # Single pass grouped by work
    by_work: dict[str, list[str]] = defaultdict(list)
    for work_id, author_id, author_name in authors:
        by_work[work_id].append(author_id)
    for work_id, author_ids in by_work.items():
        unique_ids = sorted(set(author_ids))
        yr = year_by_work.get(work_id)
        for i in range(len(unique_ids)):
            for j in range(i + 1, len(unique_ids)):
                pair = (unique_ids[i], unique_ids[j])
                pair_counts[pair] += 1
                if yr is not None:
                    pair_years[pair].add(yr)

    score_by_author: dict[str, dict[tuple[str, str], float]] = defaultdict(lambda: defaultdict(float))
    for author_id, concept_id, concept_name, score in concepts:
        score_by_author[author_id][(concept_id, concept_name)] += float(score)

    primary_rows = []
    for author_id in sorted(author_works):
        if not score_by_author[author_id]:
            primary_rows.append((author_id, None, "Unclassified", 0.0))
            continue
        (cid, cname), best = max(
            score_by_author[author_id].items(), key=lambda kv: (kv[1], kv[0][0])
        )
        primary_rows.append((author_id, cid, cname, round(best, 4)))

    con.execute("DROP TABLE IF EXISTS coauthor_edges")
    con.execute("CREATE TABLE coauthor_edges (author_a VARCHAR, author_b VARCHAR, weight INTEGER, years VARCHAR)")
    con.executemany(
        "INSERT INTO coauthor_edges VALUES (?,?,?,?)",
        [(a, b, w, ",".join(str(y) for y in sorted(pair_years[(a, b)]))) for (a, b), w in pair_counts.items()],
    )
    con.execute("DROP TABLE IF EXISTS author_primary_field")
    con.execute("CREATE TABLE author_primary_field (author_id VARCHAR, concept_id VARCHAR, field_name VARCHAR, total_score DOUBLE)")
    con.executemany("INSERT INTO author_primary_field VALUES (?,?,?,?)", primary_rows)
    con.execute("DROP TABLE IF EXISTS author_stats")
    con.execute("CREATE TABLE author_stats (author_id VARCHAR, author_name VARCHAR, publication_count INTEGER, primary_field VARCHAR)")
    con.executemany(
        "INSERT INTO author_stats VALUES (?,?,?,?)",
        [(aid, author_names.get(aid), len(ws), next((f for a, _, f, _ in primary_rows if a == aid), "Unclassified")) for aid, ws in sorted(author_works.items())],
    )
    con.execute("DROP TABLE IF EXISTS field_stats")
    con.execute("CREATE TABLE field_stats (field_name VARCHAR, author_count INTEGER, publication_count INTEGER)")
    field_authors: Counter[str] = Counter(f for _, _, f, _ in primary_rows)
    field_works: dict[str, set[str]] = defaultdict(set)
    author_to_field = {aid: f for aid, _, f, _ in primary_rows}
    for aid, ws in author_works.items():
        field_works[author_to_field.get(aid, "Unclassified")].update(ws)
    con.executemany(
        "INSERT INTO field_stats VALUES (?,?,?)",
        [(f, c, len(field_works[f])) for f, c in field_authors.most_common()],
    )
    con.close()

    summary = {
        "authors": len(author_works),
        "coauthor_edges": len(pair_counts),
        "fields": len(field_authors),
        "top_fields": field_authors.most_common(15),
        "hierarchy_rule": "author -> primary level-0 OpenAlex concept by max summed concept score; ties broken by concept_id descending",
    }
    out = ROOT / "artifacts" / "evidence" / "p01_graph_views.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
