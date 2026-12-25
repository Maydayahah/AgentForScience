# Delivery Checklist (verified status, no fabricated links)

Audited 2026-12-25 against the current workspace; agent verification only. All human review gates remain `HUMAN_REVIEW_PENDING` (see `docs/REVIEW.md`).

| Item | Status | Actual path / note |
|---|---|---|
| Project 1 repository | READY (pushed, public) | <https://github.com/Maydayahah/AgentForScience> (branch `main`, pushed 2026-12-25 with user authorization from local `feat/sciflow-harness`); harness/backend/frontend under `core/`, `projects/explorer/`; setup in `README.md` and `projects/explorer/README.md`. Both projects share this public monorepo. |
| Project 2 repository + README | READY (standalone repo pushed, public) | Independent repository <https://github.com/Maydayahah/AgentForReproduction> (branch `main`, public; pushed 2026-12-25 with user instruction; initial commit `f22b38348fa4ef3f765bbf7f5d4da3a827b93b84`, 78 files): P2 code under `projects/reproduction/`, shared `core/` vendored and pinned to AgentForScience commit `05eea80`, SciSciNet fetch script/metadata, rev005 scripts, tests, P2 evidence/docs/design figure + 6 demo stills, own `pyproject.toml` (`sciflow-reproduction`) and README. Fresh-clone verification: `pip install -e ".[dev]"` exit 0; SciSciNet fetch 70,303 rows (`raw_sha256 e905bdee…`); `pytest` 16 passed / 13 skipped (ECNU-only scope auto-skipped); `reproduce.py` exit 0. Also mirrored in the monorepo <https://github.com/Maydayahah/AgentForScience> under `projects/reproduction/`. |
| Root / dataset documentation | READY | `README.md`, `projects/explorer/README.md`, `projects/reproduction/README.md`, `datasets/README.md`, `docs/DATA_PROVENANCE.md`. |
| GitHub repository URLs | PUSHED — <https://github.com/Maydayahah/AgentForScience> (public monorepo, `main`) and <https://github.com/Maydayahah/AgentForReproduction> (public Project 2 standalone, `main`) | Monorepo: local `origin` added and pushed with explicit user authorization on 2026-12-25 (`feat/sciflow-harness` → `main`); first pushed commit `23bfc9000e419065a1cc5061dc68d74182fb832d`; verified `git ls-remote` + fresh clone. Standalone P2: new repo checked accessible publicly/empty, initial commit `f22b383…` pushed `main`; verified `git ls-remote` (`refs/heads/main` == local HEAD) + fresh clone (78 tracked files; test suite replayed 16 passed / 13 skipped with data). History scanned in both: no real credentials (only the dummy unit-test literal `sk-ABCDEFGHIJKLMNOP1234567890`); `.env`, `*.parquet` and `*.mp4` are gitignored. Both repositories are public, so the materials are publicly visible. |
| Design Test Option A figures | READY (in public GitHub repos) | One paper-style figure per project, revised 2026-12-25 to the submission checklist: figure-only files (no embedded caption/key), 180 mm width (143 / 150 mm high), Arial 5.4–7.0 pt + 8 pt bold (a)/(b), low-saturation 5-hue palette with dash redundancy, 600 dpi PNG, vector PDF with embedded TrueType, editable-text SVG; standalone legends in `docs/design/FIGURE_LEGENDS.md` (176 / 171 words, ≤300): `docs/design/project1_architecture.{svg,png,pdf}` (Figure 1) and `docs/design/project2_reproduction.{svg,png,pdf}` (Figure 2); generator `scripts/make_design_figures.py`. Published in <https://github.com/Maydayahah/AgentForScience> (`main`) and <https://github.com/Maydayahah/AgentForReproduction> (`main`, Project 2 copy + legend, commit `3eecfb8`). |
| Project 1 interactive Web UI | READY (local) | `http://127.0.0.1:8765` (uvicorn loopback only; unauthenticated, do not expose). Chat workspace, live trace, saved history gallery, `Continue from this result`, Evidence/Trace tabs, refresh restore. Verified in real WKWebView: `artifacts/evidence/ux/final/final_ui_verification_evidence.json` + 6 screenshots. Limitation: text-only follow-up `e81c7f66…` is `PARTIAL`. |
| Project 1 three visualization capabilities | PASS (agent verification) | Bar chart Q1 `59f5200a…` / viz `1600dbe7…`; force network Q2 `e34daa9b…` / viz `0bb1d412…`; hierarchical edge bundling Q3 `3b669759…` / viz `324a72da…`; held-out heatmap `8c4e853a…` + follow-up `8119958e…` PASS. Real WebKit `interaction_pass=true`. Evidence `docs/REV003_THREE_VIZ.md`, `docs/REV004_GENERALITY_FOLLOWUP.md`, `artifacts/evidence/rev003/`, `artifacts/evidence/rev004/`. |
| Code / security boundary audit | PASS (agent audit, 13/13 checks) | `docs/REV006_CODE_SECURITY_AUDIT.md`, `artifacts/evidence/rev006_code_security_audit.json`. SQL read-only guard + DuckDB lockdown, CSP + `sandbox="allow-scripts"` iframe, provenance guard. `code.execute_untrusted` remains fail-closed `SANDBOX_UNAVAILABLE`. |
| Project 2 Agent-driven reproduction | PASS (agent verification) / replication verdict PARTIAL | Final real-LLM run `7a184de3-2126-4995-965d-b978c7f94790` PASS, evaluator `pass`, viz `c046cc25-ea4a-4797-8526-8a56c9f4494f`; independent recomputation `artifacts/evidence/rev005_report_query_consistency.json` → `overall_pass=true` (104/104 inline numbers, 9/9 claims). Report: `docs/REV005_SCISCINET_AGENT_REPRODUCTION.md`; consolidated report: `docs/PAPER_REPRODUCTION.md`. Partial independent replication limits in both. |
| Project 2 Word report + figures | READY (deterministic baseline, distinct from Agent run) | `projects/reproduction/output/report.docx` (193,973 B, 2 embedded figures `output/figures/fig1_team_size_disruption_citations.png`, `fig2_window_sensitivity.png`) produced by fixed-SQL `projects/reproduction/cli/reproduce.py`; its recorded P08 harness status `PARTIAL` belongs to old run `ed3f6cc3…`, not the final Agent PASS. Final Agent-driven report is Markdown + JSON, **not** exported to a separate Word/PDF. |
| Tests | PASS | `.venv/bin/python -m pytest tests -q` → `34 passed` (unit tests use a labeled mock provider; not empirical results). |
| Demo videos (≤5 min each) | **PUBLISHED (committed in public repos; synthetic TTS narration)** | Project 1: [docs/demo/project1_demo.mp4](https://github.com/Maydayahah/AgentForScience/blob/main/docs/demo/project1_demo.mp4) (217.68 s = 3:37.7, 20,679,821 B, sha256 `588a0b1766dd94c0…`); Project 2: [docs/demo/project2_demo.mp4](https://github.com/Maydayahah/AgentForReproduction/blob/main/docs/demo/project2_demo.mp4) (180.40 s = 3:00.4, 18,255,728 B, sha256 `3aa1def108b2bc8e…`; monorepo copy in `docs/demo/`). Both 1280×720 @ 10 fps H.264 + AAC mono 22.05 kHz, rendered from real WKWebView pages inside a real NSWindow by `scripts/record_demo.swift` + `scripts/build_demo_videos.py` (`say -v Samantha` narration is synthetic, not human; no OS screen capture). Committed 2026-12-25 with narrow `.gitignore` exceptions: monorepo `3feb529` (both MP4s), standalone `b332c8e` (Project 2). Blob pages verified HTTP 200. Stills `docs/demo/frames/` (14 PNG), per-scene manifest `docs/demo/recording_manifest.json`. |
| Real LLM end-to-end runs | PASS (real DeepSeek `deepseek-flash`) | No longer blocked: runs recorded in `docs/REAL_LLM_EVIDENCE.md` and `artifacts/evidence/`. `.env` key never committed or logged. |
| Isolated arbitrary code execution | BLOCKED (fail-closed by design) | `BLOCKER-SANDBOX`: no verified OS/container sandbox; `code.execute_untrusted` returns `SANDBOX_UNAVAILABLE` (ADR-002). SQL/HTML guardrails are defense-in-depth, not a formal sandbox. |
| Human review gates R0–R4 and REV-* | HUMAN_REVIEW_PENDING | `docs/REVIEW.md`; agent self-checks never count as approval. |
| Submission email / external publication / hosted links | DRAFT READY / NOT SENT | Repository links, public demo-video links and Design Test figure links all exist (above); submission email draft `docs/SUBMISSION_EMAIL_DRAFT.md` has all links filled in; recipient address/signature are placeholders and the email is **not sent** (requires explicit authorization). |

## Known limitations (not hidden)

1. Text-only follow-up run `e81c7f66…` ends `PARTIAL` (harness evaluates before Reporter; plan `report` steps skipped); visualization follow-up `9b8b03f9…` PASS.
2. `BLOCKER-SANDBOX`: arbitrary generated code execution unavailable/fail-closed; no container isolation.
3. Local backend is loopback-only, no authentication/CSRF; artifact hashes are local, not signed.
4. Scientific scope: SciSciNet byte-range sample is deterministic and not uniform random; `Disruption` is precomputed, not recomputed; 70,303 rows (49,303 in 1954–2014), partial replication, correlational only.
5. No Word/PDF export of the final Agent-driven reproduction report (Markdown + evidence JSON + `report.docx` deterministic baseline exist).
6. Public GitHub repositories <https://github.com/Maydayahah/AgentForScience> (monorepo) and <https://github.com/Maydayahah/AgentForReproduction> (Project 2 standalone) exist (`main`); demo videos are committed in the public repos (Project 1 in the monorepo; Project 2 in the standalone repo and as a monorepo copy); Design Test figures are published there; submission email drafted (`docs/SUBMISSION_EMAIL_DRAFT.md`) but not sent; human review pending. Some tracked evidence/docs in the monorepo contain local absolute paths `/Users/zhongyibugu/...` and the repos are public. The standalone P2 repo's 13 shared-core unit tests that need the Project 1 ECNU dataset are auto-skipped when that dataset is absent; `rev005_report_consistency.py` needs the original run's gitignored runtime artifact store.
7. Repository visibility: both repos are **public** (pushed with user confirmation/instruction); code, docs and sanitized evidence (no API keys) are publicly visible. If the materials must be private, switch repository visibility on GitHub (no local change needed).

## Reproducible verification commands

```bash
.venv/bin/python -m pytest tests -q
.venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765
curl -s http://127.0.0.1:8765/health
.venv/bin/python scripts/rev005_report_consistency.py --out artifacts/evidence/rev005_report_query_consistency.json
.venv/bin/python scripts/rev006_code_security_audit.py
.venv/bin/python scripts/build_demo_videos.py --project all   # optional re-record; backend must be running on 127.0.0.1:8765
shasum -a 256 docs/demo/project1_demo.mp4 docs/demo/project2_demo.mp4   # committed MP4s (present in a fresh clone)
git remote -v && git ls-remote origin   # expect refs/heads/main == local HEAD
git ls-remote https://github.com/Maydayahah/AgentForReproduction.git   # standalone P2 repo main
git clone --depth 1 https://github.com/Maydayahah/AgentForReproduction.git /tmp/p2check   # fresh-clone check
git status --short && git log --oneline -12
cat docs/FINAL_DELIVERY_CHECK.md docs/DEMO.md docs/PAPER_REPRODUCTION.md
```

Optional data preparation (already run; downloads need network and are cached under `datasets/`):

```bash
.venv/bin/python datasets/scripts/fetch_openalex_ecnu.py --per-year 120
.venv/bin/python datasets/scripts/fetch_openalex_annual_totals.py
.venv/bin/python datasets/scripts/build_graph_views.py
.venv/bin/python datasets/scripts/fetch_sciscinet_subset.py --chunks 24 --chunk-bytes 1048576
.venv/bin/python projects/reproduction/cli/reproduce.py
.venv/bin/python scripts/make_design_figures.py
```
