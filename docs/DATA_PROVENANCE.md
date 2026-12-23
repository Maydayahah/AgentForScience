# Data Provenance

## P00 status
No scientific dataset acquired yet. Environment probe confirmed OpenAlex API reachable (`https://api.openalex.org/works`, HTTP 200, real records returned).

## Planned (P01)
- Source: OpenAlex REST API (`https://api.openalex.org/`) — open, CC0 licensed.
- P1 compact real subset: East China Normal University (ECNU) publications with authorships, institutions, concepts/fields, referenced_works, citation counts, year.
- P2 subset: SciSciNet / OpenAlex paper-level disruption-related fields if available; otherwise documented partial replication with explicit metric/window differences.
- All fetch queries, filters, retrieval timestamps, seeds, row counts, schema, missingness and SHA256 will be recorded here and in `artifacts/evidence/`.
