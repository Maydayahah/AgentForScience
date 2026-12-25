# Submission checklist — Coding Test & Design Test

Status date: 2026-12-25. Scope: the submission instructions for Part I (Coding Test) and Part II (Design Test). This checklist records only verified, publicly accessible links; nothing below is a fabricated link or a sent email.

## 1. Submission requirements checklist

| # | Requirement | Status | Deliverable / actual link | Notes |
|---|---|---|---|---|
| 1 | For each project, a GitHub repository with source code, setup instructions, dependencies, and a README explaining the implementation | **READY (public)** | **Project 1:** <https://github.com/Maydayahah/AgentForScience> · README <https://github.com/Maydayahah/AgentForScience/blob/main/README.md> · setup <https://github.com/Maydayahah/AgentForScience/blob/main/projects/explorer/README.md><br>**Project 2:** <https://github.com/Maydayahah/AgentForReproduction> · README <https://github.com/Maydayahah/AgentForReproduction/blob/main/README.md> | Project 1 repository is the monorepo with shared `core/`, `projects/explorer/` (Project 1) and a copy of `projects/reproduction/` (Project 2); Project 2 is also provided as an independent runnable repository with vendored `core/` pinned to AgentForScience commit `05eea80`. Both include `pyproject.toml`, README setup/run instructions, data provenance, tests and documented limitations. |
| 2 | A short demo video for each attempted project, preferably with voice narration, ≤5 minutes each; for web-interface projects show the system running and key interactions | **FILES READY · PUBLIC LINKS MISSING** | Project 1: `docs/demo/project1_demo.mp4` (3:37.7, 217.68 s, 20,679,821 B, 1280×720, 10 fps, H.264 + AAC mono); Project 2: `docs/demo/project2_demo.mp4` (3:00.4, 180.40 s, 18,255,728 B, same specs) | Both videos exist locally (LFS-free local files). They are **not uploaded** and `*.mp4` is gitignored, so there is **no public video link yet**. Content: real running app pages (chat workspace, hover/click/search interactions, history switch, refresh restore, evidence/lineage panels) plus local summary slides; narration is synthetic macOS TTS (`Samantha`) with burned-in captions. Manifest: `docs/demo/recording_manifest.json`; stills: `docs/demo/frames/`. |
| 3 | Email Yifang the repository links, demo video links, and the Design Test deliverable | **DRAFT READY · NOT SENT** | Draft: `docs/SUBMISSION_EMAIL_DRAFT.md` | Blocked on (a) public links for the two demo videos, (b) recipient email address and sender signature, (c) explicit authorization to send. No email has been sent from this workspace. |
| 4 | **Project 1 expected output:** runnable system with a chat/query interface and interactive web visualizations; explain agent collaboration, computation execution, visualization representation/rendering; interactive filtering, hovering, linked views, or layout adjustments encouraged | **READY** | Code: `projects/explorer/` in AgentForScience; architecture/README sections explain the LLM planner DAG, five capability-scoped role agents, read-only SQL + DuckDB lockdown, artifact manifests, sandboxed iframe/D3 rendering; UI verification evidence in `artifacts/evidence/ux/final/` | Web UI runs locally at `http://127.0.0.1:8765` via README commands; it is not hosted. Demonstrated interactions include tooltips, legend/filter chips, node selection/search/reset, cross-session history restore, evidence tabs and refresh recovery. |
| 5 | **Project 2 (T1 paper reproduction):** use an LLM-based AI agent system to reproduce main findings of Wu, Wang & Evans (Nature 2019), including written analysis and figures | **READY (honest verdict: PARTIAL)** | Repo: AgentForReproduction; Agent-driven run evidence `artifacts/evidence/rev005_agent_reproduction_evidence.json`; written analysis `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md` + `docs/PAPER_REPRODUCTION.md`; Word report + figures `projects/reproduction/output/report.docx`, `output/figures/fig1_team_size_disruption_citations.png`, `fig2_window_sensitivity.png`; interactive chart artifact `c046cc25…` | Final real-LLM agent run `7a184de3…` passed agent evaluation; independent recomputation verified 104/104 inline numbers and 9/9 claims. Verdict is **partial independent replication** (directional agreement; SciSciNet byte-range sample; precomputed disruption index; not the full Web of Science corpus) — stated in README and report. The deterministic baseline is separately labelled and not an agent output. |
| 6 | **Part II Design Test:** one diagram (PDF, PNG, JPG or similar) shared by GitHub / Google Drive / equivalent link. Choose one task — **Option A (System / Algorithm / Conceptual Diagram)** selected | **READY (public GitHub links)** | **Figure 1 (Project 1, 180 × 143 mm):** [PDF](https://github.com/Maydayahah/AgentForScience/blob/main/docs/design/project1_architecture.pdf) · [PNG](https://github.com/Maydayahah/AgentForScience/blob/main/docs/design/project1_architecture.png) · [SVG](https://github.com/Maydayahah/AgentForScience/blob/main/docs/design/project1_architecture.svg)<br>**Figure 2 (Project 2, 180 × 150 mm):** [PDF](https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/design/project2_reproduction.pdf) · [PNG](https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/design/project2_reproduction.png) · [SVG](https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/design/project2_reproduction.svg)<br>Legends: <https://github.com/Maydayahah/AgentForScience/blob/main/docs/design/FIGURE_LEGENDS.md> (Project 2 copy in AgentForReproduction) | Paper-style figures: 180 mm double-column width, Arial only (labels 5–7 pt, bold upright (a)/(b)), low-saturation 5-hue palette with dash redundancy, vector PDF/SVG with editable text, 600 dpi PNG (4251 px wide), figure-only files with standalone legends. Verified accessible (HTTP 200) on 2026-12-25. |

## 2. Repository links (ready to paste into the email)

- Project 1 — **SciFlow: LLM Multi-Agent Framework for Data Science**: <https://github.com/Maydayahah/AgentForScience>
  - README: <https://github.com/Maydayahah/AgentForScience/blob/main/README.md>
  - Project 1 system README: <https://github.com/Maydayahah/AgentForScience/blob/main/projects/explorer/README.md>
- Project 2 — **SciFlow scientific reproduction (Nature 2019)**: <https://github.com/Maydayahah/AgentForReproduction>
  - README: <https://github.com/Maydayahah/AgentForReproduction/blob/main/README.md>
  - Reproduced report (deterministic baseline): `projects/reproduction/output/report.docx` in the repo; Agent-run analysis: `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`.

## 3. Demo video files (ready locally; no public links yet)

| Project | Local file | Duration | Size | Spec | Public link |
|---|---|---|---|---|---|
| 1 | `docs/demo/project1_demo.mp4` | 3:37.7 (217.68 s) | 20,679,821 B | 1280×720, 10 fps, H.264 + AAC mono 22.05 kHz, synthetic TTS narration + captions | **MISSING — pending upload** |
| 2 | `docs/demo/project2_demo.mp4` | 3:00.4 (180.40 s) | 18,255,728 B | same | **MISSING — pending upload** |

Both are under 5 minutes. Neither file is in either GitHub repository because `*.mp4` is gitignored.

## 4. Design Test deliverable (Option A)

- **Figure 1 — Project 1 architecture / agent workflow** (<https://github.com/Maydayahah/AgentForScience/blob/main/docs/design/project1_architecture.pdf>): panel (a) planner → shared harness → five role agents with bounded revision; panel (b) data / bounded tool catalog / artifact store / web workspace and fail-closed boundary.
- **Figure 2 — Project 2 two-track reproduction and verification** (<https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/design/project2_reproduction.pdf>): panel (a) primary Agent track vs separately labelled deterministic baseline; panel (b) independent recomputation, traceability, PARTIAL verdict and explicit limits.
- Legends (≤300 words each, separate from figure files): `docs/design/FIGURE_LEGENDS.md`.
- Generation script and verification: `scripts/make_design_figures.py` (monorepo, commit `73126cb`).

## 5. Remaining actions before submission (honest gaps)

1. **Upload the two demo videos** and obtain public links (e.g. commit them to the GitHub repos / GitHub Releases / external drive), then replace `[PROJECT_1_DEMO_VIDEO_LINK]` and `[PROJECT_2_DEMO_VIDEO_LINK]` in `docs/SUBMISSION_EMAIL_DRAFT.md`. Not done: requires explicit authorization to publish the video files.
2. **Confirm recipient address and signature**: Yifang's email address and the sender's name/affiliation are not stored in this repository; placeholders are used in the draft.
3. **Send the email**: not sent and not authorized from this workspace.

## 6. Notes and caveats (not hidden)

- The Project 1 GitHub repository is a public monorepo that also contains the shared `core/` and a copy of Project 2; Project 2 also has its own standalone public repository. Both repositories are public, so code, docs and sanitized evidence are publicly visible.
- The demo videos use synthetic TTS narration (not a human recording) and 10 fps WebKit snapshots (not an OS screen recording); they show real running pages and real DOM interactions of the local app.
- Web UI and API run locally only (`127.0.0.1:8765`, no authentication/CSRF); there is no hosted live demo.
- Project 2 replication verdict is **PARTIAL**, not an exact numerical reproduction.
- Arbitrary generated-code execution is fail-closed (`BLOCKER-SANDBOX`); R0–R4 / REV-* human review gates remain `HUMAN_REVIEW_PENDING`.
- Details and evidence: `docs/DELIVERY_CHECKLIST.md`, `docs/FINAL_DELIVERY_CHECK.md`, `docs/DEMO.md`, `docs/PAPER_REPRODUCTION.md`, `docs/TEST_MATRIX.md`.
