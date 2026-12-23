"""Generate a secret-free Markdown evidence summary from verified real-LLM artifacts."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts" / "evidence"


def _viz(meta: dict) -> dict:
    return next(a for a in meta["artifacts"] if a["kind"] == "visualization")


def main() -> None:
    d = json.loads((EVIDENCE / "real_llm_e2e_evidence.json").read_text(encoding="utf-8"))
    w1 = json.loads((EVIDENCE / "webkit" / "run1_interaction.json").read_text(encoding="utf-8"))
    w2 = json.loads((EVIDENCE / "webkit" / "run2_interaction.json").read_text(encoding="utf-8"))
    p2 = json.loads((EVIDENCE / "p08_reproduction_manifest.json").read_text(encoding="utf-8"))
    v1 = _viz(d["run1"])
    v2 = _viz(d["run2"])
    r1, r2 = d["run1"], d["run2"]

    lines = [
        "# Real LLM End-to-End & Chart Interaction Evidence",
        "",
        "> Generated from live runs on 2026-12-23. No simulated LLM outputs. Human review gates remain HUMAN_REVIEW_PENDING.",
        "",
        "## Configuration (secret-free summary)",
        "",
        "- `.env` (gitignored, never committed): `SCIFLOW_LLM_BASE_URL=https://api.deepseek.com/v1`, `SCIFLOW_LLM_MODEL=deepseek-flash` (simplest available model; `deepseek-chat` alias resolves to it), `SCIFLOW_LLM_REASONING_EFFORT=none`, `SCIFLOW_MAX_RETRIES=3`, `SCIFLOW_SANDBOX_MODE=fail_closed`.",
        "- `GET /health` exposes only `redacted_summary()`; no API key appears in event logs, run states, evidence JSON, or Git history.",
        "- Engineering fixes required by real provider behavior: `reasoning_effort` passthrough (reasoning tokens otherwise exhausted `max_tokens` before content), balanced-brace `parse_json_object` (tolerates trailing text/fences), `SCIFLOW_MAX_RETRIES` config, higher viz token budget.",
        "",
        "## Project 1 — two real LLM runs via live API",
        "",
        "| Item | Run 1 (base) | Run 2 (follow-up, lineage) |",
        "|---|---|---|",
        f"| run_id | `{r1['run_id']}` | `{r2['run_id']}` |",
        f"| status | `{r1['status']}` | `{r2['status']}` |",
        f"| parent_run_id | — | `{r2['parent_run_id']}` |",
        f"| real LLM calls | {r1['llm_call_started']} started / {r1['llm_call_finished']} finished | {r2['llm_call_started']} started / {r2['llm_call_finished']} finished |",
        f"| models | {', '.join(r1['models'])} | {', '.join(r2['models'])} |",
        f"| completed steps | {', '.join(r1['completed_steps'])} | {', '.join(r2['completed_steps'])} |",
        f"| viz artifact | `{v1['artifact_id']}` (SHA256 `{v1['sha256'][:16]}…`, {v1['size_bytes']} B) | `{v2['artifact_id']}` (SHA256 `{v2['sha256'][:16]}…`, {v2['size_bytes']} B) |",
        "",
        "- Full trace: `artifacts/evidence/real_llm_e2e_evidence.json` (every event, usage record, evaluator decision, artifact manifest).",
        f"- Run 1 evaluator uncertainty recorded honestly: `{r1['evaluator']['uncertainty']}` (annual counts are uniformly 120 by design of the stratified 120/year sample).",
        "",
        "## Real browser chart interaction evidence (macOS WebKit / WKWebView)",
        "",
        "Script: `scripts/verify_visual_interaction.swift`. Loads the actual CSP-protected artifact HTML in a real WebKit engine, dispatches genuine DOM mouse/click events, captures tooltip text, before/after class-state diff, and a WKWebView snapshot PNG.",
        "",
        "| Evidence | Run 1 chart | Run 2 chart |",
        "|---|---|---|",
        f"| interaction_pass | `{str(w1['interaction_pass']).lower()}` | `{str(w2['interaction_pass']).lower()}` |",
        f"| external URLs | {len(w1['before']['external_urls'])} | {len(w2['before']['external_urls'])} |",
        f"| hover target | `{w1['events_dispatched'][0]}` | `{w2['events_dispatched'][0]}` |",
        f"| tooltip text captured | `{w1['after']['tooltip_visible_text']}` | `{w2['after']['tooltip_visible_text']}` |",
        f"| filter click target | `{w1['events_dispatched'][3]}` | `{w2['events_dispatched'][3]}` |",
        f"| state_before → state_after changed | `{str(w1['after']['state_before'] != w1['after']['state_after']).lower()}` | `{str(w2['after']['state_before'] != w2['after']['state_after']).lower()}` |",
        f"| screenshot | `artifacts/evidence/webkit/run1_chart.png` ({w1['screenshot_bytes']} B) | `artifacts/evidence/webkit/run2_chart.png` ({w2['screenshot_bytes']} B) |",
        "",
        "## Project 2 — dynamic LLM path on shared harness",
        "",
        f"- `projects/reproduction/cli/reproduce.py` with credentials configured executed Harness run `{p2['harness_run_id']}` (`deepseek-flash`), status `{p2['harness_status']}`: all 4 plan steps completed with no unrecovered error; evaluator conservatively returned `revise` (share-definition mismatch / viz internals not verified by the evaluator). The separately labeled deterministic secondary analysis (70,303 real SciSciNet rows) remains the authoritative report in `projects/reproduction/output/report.docx`.",
        "",
        "## Reproduction commands",
        "",
        "```bash",
        ".venv/bin/python -m uvicorn projects.explorer.backend.app:app --host 127.0.0.1 --port 8765",
        ".venv/bin/python scripts/real_llm_e2e.py",
        "swift scripts/verify_visual_interaction.swift <viz.html> <chart.png> <interaction.json> <run_id>",
        ".venv/bin/python projects/reproduction/cli/reproduce.py",
        "```",
        "",
        "## Still unresolved",
        "",
        "- BLOCKER-SANDBOX: no container/OS isolation; `code.execute_untrusted` remains fail-closed (ADR-002).",
        "- Demo videos ≤5 min each: NOT_RUN (no screen recording performed); only `docs/DEMO.md` scripts.",
        "- Remote repositories, email, and application submission: NOT_RUN / NOT AUTHORIZED pending human review.",
        "- R0–R3 human review gates: HUMAN_REVIEW_PENDING (Agent verification is not human approval).",
        "",
    ]
    out = ROOT / "docs" / "REAL_LLM_EVIDENCE.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("WROTE", out, len("\n".join(lines)), "chars")


if __name__ == "__main__":
    main()
