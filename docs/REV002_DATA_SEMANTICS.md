# REV-002 — Data semantics: real annual totals vs. the stratified sample

Status: **PASS (data + agent-awareness mechanism); end-to-end question verified in REV-003 / T-REV-003-01.** Human review: `HUMAN_REVIEW_PENDING`.

## Problem

`datasets/derived/ecnu_subset.duckdb` `works` is a stratified sample: the first 120 works per publication year (2015–2022) in `publication_date:desc` order. `SELECT publication_year, COUNT(*) FROM works GROUP BY 1` returns **120 for every year by construction**. A previous real LLM run plotted those 120s as "annual publication counts" and the evaluator flagged them as suspicious (see `docs/REAL_LLM_EVIDENCE.md`, run `0acad5af…`). Sample counts must never be presented as ECNU's real annual publication output.

## What changed

1. **Real annual totals acquired (complete counts, not the sample).**
   - OpenAlex `GET /works?filter=institutions.ror:https://ror.org/02n96ep67,publication_year:2015-2022&group_by=publication_year` → 8 yearly counts; same filter with `type:article` for journal articles.
   - Stored in `datasets/derived/ecnu_subset.duckdb` table `publication_year_totals(publication_year, total_works, journal_articles, retrieved_utc, source)`.
   - Script: `datasets/scripts/fetch_openalex_annual_totals.py` (live fetch with 429 retry/backoff, or `--raw-total/--raw-articles` to rebuild deterministically from saved raw API responses).
   - Manifest + raw response hashes: `artifacts/evidence/rev002_openalex_annual_totals.json`, raw responses `artifacts/evidence/raw/rev002_openalex_total_grouped.json` and `..._articles_grouped.json`.
   - Integrity checks: grouped sums equal OpenAlex `meta.count` (30,381 all works; 23,884 journal articles); all 8 years present; totals > sample by ~25–45×.

| Year | total_works (all types) | journal_articles (type=article) | sample `works` rows (for contrast) |
|---|---|---|---|
| 2015 | 2,536 | 2,046 | 120 |
| 2016 | 2,592 | 2,052 | 120 |
| 2017 | 2,965 | 2,370 | 120 |
| 2018 | 3,302 | 2,612 | 120 |
| 2019 | 4,035 | 3,169 | 120 |
| 2020 | 4,468 | 3,466 | 120 |
| 2021 | 5,060 | 3,951 | 120 |
| 2022 | 5,423 | 4,218 | 120 |

   - Honest note: a later live re-fetch in the same session hit HTTP 429 (shared free OpenAlex daily budget), so the table was built from the raw responses saved earlier the same session; the manifest records `mode: from_saved_raw_responses` and the SHA256 of both raw files.

2. **Generic dataset scope metadata (not specific to one question).**
   - New tracked files `datasets/metadata/ecnu.json` and `datasets/metadata/sciscinet.json`: `dataset_notes` + per-table `notes` (`complete` true/false, `description`, `use_for`, `caveats`).
   - `ToolRunner.inspect_schema` merges these notes into each table entry and returns `dataset_notes`; the schema artifact stays a `{table: …}` JSON map (backwards compatible) with notes in artifact metadata.
   - `Harness` forwards `dataset_notes` and annotated `schema` to the planner, every role step context, the evaluator and the reporter; prompt template versions bumped (`planner-v2`, `roles-v2`).
   - Planner/data/evaluator role instructions now state the rule generically: sample tables (`complete=false`) describe the sample only and must not be reported as population totals; population-level totals/trends must use tables marked `complete=true`. The evaluator is told to return `revise` when sample counts are presented as totals.

3. **Tests.** `tests/unit/test_harness.py::test_dataset_scope_notes_guidance_reaches_planner_and_roles` verifies notes are exposed, reach planner/data/evaluator prompts, and that a totals query really returns 8 rows summing to 30,381. Full suite: **26 passed**.

## Limits

- OpenAlex counts are snapshot-dependent and include all indexed work types in `total_works`; `journal_articles` is provided as a stricter alternative.
- The sample remains unchanged and is still the right source for co-authorship/field network analyses (its caveats are now explicit to the Agent).
- Live re-fetch verification of the same numbers was blocked by an OpenAlex 429; reproducibility relies on the committed raw grouped responses and script.

## Evidence

- `artifacts/evidence/rev002_openalex_annual_totals.json`, `artifacts/evidence/raw/rev002_openalex_*.json`
- `docs/DATA_PROVENANCE.md` (updated),
- End-to-end trend chart produced by the real Agent from the exact REV-003 prompt #1 is recorded in `docs/REV003_THREE_VIZ.md`.
