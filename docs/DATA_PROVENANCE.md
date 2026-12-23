# Data Provenance

All data used in demos is **real**, fetched from public APIs/archives. No synthetic data is used as empirical evidence. Synthetic fixtures (if any) are labeled and used only in unit tests.

## Dataset A — Project 1: OpenAlex ECNU stratified subset

- **Source:** OpenAlex REST API, `https://api.openalex.org/works`
- **Institution:** East China Normal University, ROR `https://ror.org/02n96ep67` (OpenAlex `I66867065`, verified via `GET /institutions?search=East China Normal University`)
- **Filter:** `institutions.ror:https://ror.org/02n96ep67,publication_year:2015-2022`
- **Sampling:** stratified by year — first 120 works per year in `publication_date:desc` order (`page=1`, `per-page=120`), 8 API calls. Cursor paging requires a free OpenAlex API key, so no key was used and page pagination was chosen.
- **Retrieved (UTC):** see `artifacts/evidence/p01_openalex_manifest.json`
- **License:** OpenAlex data is CC0 1.0.
- **Raw file (ignored):** `datasets/raw/openalex/ecnu_works_2015_2022.jsonl` (SHA256 recorded in manifest)
- **Normalized DB (ignored):** `datasets/derived/ecnu_subset.duckdb`
- **Counts:** 960 works (120 per year, 2015–2022), 5,393 authorships, 4,360 distinct authors, 15,081 concept assignments, 42,674 referenced-work IDs, 7,746 institution links.
- **Derived graph views (documented rules):**
  - `coauthor_edges` (18,392 undirected edges): derived from real shared works; `weight` = number of shared works in the subset; `years` = publication years of those works.
  - `author_primary_field`: author → level-0 OpenAlex concept with maximum summed concept `score` across that author's works in the subset (ties broken by concept ID descending). This is an explicit primary assignment because an author can have multiple field memberships; no fabricated hierarchy.
  - `work_references`: directed work → external `referenced_works` IDs (real OpenAlex IDs; external works are not materialized, so induced-subgraph citation metrics are **not** computed on this subset).
- **Bias / limits:** first 120 works per year ordered by publication date desc is a date-biased slice within each year, not a uniform random sample; concept assignments are OpenAlex algorithmic classifications; ECNU-only coauthorship excludes external collaborators' non-ECNU works.

## Dataset B — Project 2: SciSciNet v1 precomputed metrics range sample

- **Source:** `SciSciNet_Papers.tsv` from `Northwestern-CSSI/sciscinet-v1` on Hugging Face:
  `https://huggingface.co/datasets/Northwestern-CSSI/sciscinet-v1/resolve/main/SciSciNet_Papers.tsv`
- **Upstream:** SciSciNet v1 data paper DOI `https://doi.org/10.6084/m9.figshare.c.6076908.v1`; descriptor https://pmc.ncbi.nlm.nih.gov/articles/PMC10235093/
- **Full file size:** 17,596,049,767 bytes (~17.6 GB). **Not downloaded in full.**
- **Sampling:** deterministic uniform byte-range sample — 24 ranges × 1,048,576 bytes each; only complete lines parsed; rows retained when `Disruption`, `Team_Size`, `Year`, `Citation_Count` are present and `Team_Size > 0`.
- **Retrieved (UTC):** see `artifacts/evidence/p01_sciscinet_manifest.json`
- **License / redistribution:** SciSciNet v1 upstream terms apply (CC BY 4.0 per dataset descriptor); only small derived numerical summaries and reproducible scripts are committed to Git, not raw TSV/Parquet.
- **Raw file (ignored):** `datasets/raw/sciscinet/sciscinet_papers_rangesample.tsv`
- **Derived (ignored):** `datasets/derived/sciscinet_p2_subset.parquet`
- **Counts:** 70,303 real papers, years 1876–2022, columns `PaperID, DOI, DocType, Year, Date, Citation_Count, Reference_Count, Team_Size, Institution_Count, Disruption, C10, C5`.
- **Metric definition:** `Disruption` is the **precomputed** Wu et al. disruption score in SciSciNet v1 (based on forward/backward citation neighborhoods in the full MAG-derived SciSciNet citation graph, commonly a 10-year citation window). This project uses it as a **secondary analysis of precomputed metrics**, NOT a recomputation from the ECNU induced subgraph. The byte-range sample is not a weighted random sample of all papers; results are documented as a partial independent replication, not exact numerical reproduction of the Nature paper.
