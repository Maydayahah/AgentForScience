# Datasets — Real Public Data (documented subsets)

All empirical analysis in this repository uses **real** public data (OpenAlex and SciSciNet v1). Raw and large derived files are kept under `datasets/raw/` and `datasets/derived/` (gitignored); curated manifests and provenance are tracked under `artifacts/evidence/` and `docs/DATA_PROVENANCE.md`. Synthetic data is used only in unit tests, never as evidence.

## Scripts

| Script | Purpose | Command |
|---|---|---|
| `scripts/fetch_openalex_ecnu.py` | Fetch ECNU works 2015–2022 stratified by year (first 120/year by `publication_date:desc`), normalize into `derived/ecnu_subset.duckdb` tables `works`, `authorships`, `authors` | `.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120` |
| `scripts/fetch_openalex_annual_totals.py` | Fetch/rebuild **complete** OpenAlex annual counts for ECNU 2015–2022 (`publication_year_totals`: all works + journal articles). Supports `--raw-total` / `--raw-articles` to rebuild from saved raw responses when the live API budget is exhausted | `.venv/bin/python datasets/scripts/fetch_openalex_annual_totals.py` (or with `--raw-total artifacts/evidence/raw/... --raw-articles ...`) |
| `scripts/build_graph_views.py` | Derive documented graph views in `ecnu_subset.duckdb`: `coauthor_edges` (18,392 undirected edges from shared works), `author_primary_field` (deterministic primary field assignment), `work_references` | `.venv/bin/python datasets/scripts/build_graph_views.py` |
| `scripts/fetch_sciscinet_subset.py` | Fetch SciSciNet v1 `SciSciNet_Papers.tsv` **deterministic byte-range sample** (default 24 × 1 MiB ranges, complete lines only) and materialize `papers` table/parquet (70,303 rows, 1876–2022) | `.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576` |

## Scope metadata (`metadata/`)

- `metadata/ecnu.json` — `dataset_notes` (provenance, bias, completeness rules) and per-table notes (`publication_year_totals` complete=true; `works` and sample-derived tables complete=false). `dataset.inspect_schema` attaches these notes and the harness forwards them to the planner, role agents and evaluator.
- `metadata/sciscinet.json` — marks `papers` as a deterministic byte-range sample with precomputed `Disruption`; not a uniform random sample and not recomputed from citation neighborhoods.

## Key facts

- **OpenAlex ECNU subset:** 960 works (120/year, 2015–2022), 5,393 authorships, 4,360 distinct authors, 15,081 concept assignments, 42,674 referenced-work IDs; strata are date-biased within each year (not uniform random).
- **OpenAlex complete annual totals:** 30,381 works all types (2,536→5,423 over 2015–2022); 23,884 journal articles (`type=article`).
- **SciSciNet v1 sample:** 70,303 papers, 1876–2022 (49,303 in 1954–2014), 24 × 1 MiB byte ranges from the 17.6 GB TSV; `Team_Size` 1–2935 (median 3); small m≤3: 39,317, large m>3: 30,986; `Disruption` precomputed (Wu/Wang/Evans); missing DOI 2,776, DocType 4,614, Institution_Count 16,136, C5 14,064, C10 29,332.
- Full provenance, URLs, hashes and bias notes: `../docs/DATA_PROVENANCE.md`; manifests: `../artifacts/evidence/p01_openalex_manifest.json`, `p01_sciscinet_manifest.json`, `p01_graph_views.json`, `rev002_openalex_annual_totals.json`.
