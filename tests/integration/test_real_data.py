"""P01 integration checks on real downloaded data (not synthetic)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def test_openalex_ecnu_real_subset_integrity():
    manifest_path = ROOT / "artifacts" / "evidence" / "p01_openalex_manifest.json"
    assert manifest_path.exists(), "P01 OpenAlex fetch has not been run"
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_path = ROOT / m["raw_file"]
    assert raw_path.exists()
    assert hashlib.sha256(raw_path.read_bytes()).hexdigest() == m["raw_sha256"]

    db_path = ROOT / m["duckdb_file"]
    con = duckdb.connect(str(db_path), read_only=True)
    n_works = con.execute("SELECT COUNT(*) FROM works").fetchone()[0]
    years = {r[0] for r in con.execute("SELECT DISTINCT publication_year FROM works").fetchall()}
    n_authors = con.execute("SELECT COUNT(DISTINCT author_id) FROM work_authors").fetchone()[0]
    n_edges = con.execute("SELECT COUNT(*) FROM coauthor_edges").fetchone()[0]
    n_fields = con.execute("SELECT COUNT(*) FROM author_primary_field").fetchone()[0]
    # Every coauthor edge endpoint must be a real author in the subset.
    orphan = con.execute(
        "SELECT COUNT(*) FROM coauthor_edges e "
        "WHERE e.author_a NOT IN (SELECT author_id FROM author_primary_field) "
        "OR e.author_b NOT IN (SELECT author_id FROM author_primary_field)"
    ).fetchone()[0]
    con.close()

    assert n_works == m["row_counts"]["works"] and n_works > 0
    assert n_authors == m["distinct_authors"] and n_authors > 0
    assert years == {2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022}
    assert n_edges > 0 and n_fields == n_authors
    assert orphan == 0


def test_sciscinet_real_subset_integrity():
    manifest_path = ROOT / "artifacts" / "evidence" / "p01_sciscinet_manifest.json"
    assert manifest_path.exists(), "P01 SciSciNet fetch has not been run"
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_path = ROOT / m["raw_file"]
    parquet_path = ROOT / m["parquet_file"]
    assert raw_path.exists() and parquet_path.exists()
    assert hashlib.sha256(raw_path.read_bytes()).hexdigest() == m["raw_sha256"]
    df = pd.read_parquet(parquet_path)
    assert len(df) > 0 and len(df) == m["valid_rows"]
    assert {"Disruption", "Team_Size", "Citation_Count", "Year"}.issubset(df.columns)
    assert df["Disruption"].notna().all() and df["Team_Size"].notna().all()
    assert (df["Team_Size"] > 0).all()
