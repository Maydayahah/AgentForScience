# Human Review Checkpoints

> Agent engineering PASS/FAIL is **not** human approval. Only the user may set a gate to `APPROVED` or `CHANGES_REQUESTED`. Review snapshots are immutable Git commits (optional tags); never rewrite them.

| Gate | Trigger | Commit (verified) | Review scope | Reproduction | Human state |
|---|---|---|---|---|---|
| R0 | After P01 | PENDING | Real data source, schema, counts, provenance, LLM/sandbox status, architecture | PENDING | NOT_REACHED |
| R1 | After P03 | PENDING | First real end-to-end run, trace, API tests, diff | PENDING | NOT_REACHED |
| R2 | After P07 | PENDING | Project 1 complete review snapshot, charts, interactions, recovery, tests | PENDING | NOT_REACHED |
| R3 | After P10 | PENDING | Dual-project candidate, P2 report, design figures, README, clean-start | PENDING | NOT_REACHED |

## Reviewer feedback log

| ID | Gate | User instruction | Correction commit | Retest evidence | State |
|---|---|---|---|---|---|
| — | — | — | — | — | — |

## P00 baseline review (non-gate)

- Status: `HUMAN_REVIEW_PENDING` once commit is verified.
- Commands for reviewer:
  ```bash
  git status --short
  git show --stat --oneline HEAD
  .venv/bin/python -m pytest tests/unit -q
  .venv/bin/python scripts/p00_smoke.py
  ```
