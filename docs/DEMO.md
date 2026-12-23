# Demo Scripts (≤5 min per project)

> **Status:** No screen-recording capability is available in this environment. No video file or link is fabricated. The scripts below are the exact verified second-by-second walkthroughs for the user to record or present; until recorded, demo videos are `NOT_RUN / PENDING_USER_RECORDING`.

## Project 1 (target 4:30)

| Time | Action | Evidence shown |
|---|---|---|
| 0:00–0:30 | Show architecture figure `docs/design/project1_architecture.png` and explain dynamic DAG + role agents + bounded tools + artifact manifests | design figure, `README.md` |
| 0:30–1:10 | Submit: "Show annual publication counts for East China Normal University from 2015 to 2022 and let me inspect the count for each year." | real event trace (`run.started` → `plan.created` → `dataset.query_sql`), 8 annual counts of 120, chart hover |
| 1:10–2:00 | Submit force-directed coauthorship request | generated D3 force layout from real `coauthor_edges`, field color encoding, click/hover |
| 2:00–2:50 | Submit hierarchical edge-bundling request | real `field -> author` hierarchy, bundled paths, compare with force layout |
| 2:50–3:30 | Follow-up with `parent_run_id` + held-out topic-by-year heatmap | lineage, artifact IDs, distinct dynamic plan |
| 3:30–4:30 | Open `/runs/{id}/events`, `/runs/{id}/artifacts`, `/replay/{viz_id}`; trigger a controlled SQL failure revision if needed; state blockers honestly | UUID/UTC events, SHA256 chain, `BLOCKED_LLM_CREDENTIALS` caveat, fail-closed sandbox |

## Project 2 (target 3:45)

| Time | Action | Evidence shown |
|---|---|---|
| 0:00–0:35 | Show paper question + design figure `docs/design/project2_reproduction.png` | `prompts/research_question.md`, design figure |
| 0:35–1:15 | Run `fetch_sciscinet_subset.py` (or show existing manifest) and `reproduce.py` | 70,303 real rows, byte ranges, SHA256, harness status |
| 1:15–2:30 | Show `fig1_team_size_disruption_citations.png`, `fig2_window_sensitivity.png` and binned table | Spearman -0.1296 / +0.2183, Welch p=0.00615 |
| 2:30–3:15 | Open `report.docx`, `docs/PAPER_REPRODUCTION.md`, `artifacts/evidence/p08_reproduction_manifest.json` | claim → computation → event → hash trace |
| 3:15–3:45 | Explain shared core reuse, directional agreement, partial-replication limits and LLM blocker | `docs/DECISIONS.md`, `projects/reproduction/README.md` |
