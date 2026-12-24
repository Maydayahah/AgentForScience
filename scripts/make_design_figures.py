"""Render Option A paper-style design diagrams (PNG + PDF) matching the editable SVG sources."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "design"
OUT.mkdir(parents=True, exist_ok=True)

BLUE = "#e8f0fe"
BLUE_E = "#1d4ed8"
GREEN = "#ecfdf5"
GREEN_E = "#047857"
GRAY = "#f8fafc"
GRAY_E = "#334155"
RED = "#fef2f2"
RED_E = "#b91c1c"


def box(ax, x, y, w, h, title, sub=None, fc=GRAY, ec=GRAY_E, ls="-", fs=9.2, sub_fs=7.2, color="#0f172a"):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.018",
                       linewidth=1.3, edgecolor=ec, facecolor=fc, linestyle=ls)
    ax.add_patch(p)
    lines = sub.split("\n") if sub else []
    cy = y + h / 2 + (0.030 if lines else 0)
    ax.text(x + w / 2, cy, title, ha="center", va="center", fontsize=fs, fontweight="bold", color=color)
    if lines:
        step = 0.027 if len(lines) >= 3 else 0.030
        start = cy - 0.029
        for i, line in enumerate(lines):
            ax.text(x + w / 2, start - i * step, line, ha="center", va="center", fontsize=sub_fs, color=color if ec == RED_E else "#475569")


def arrow(ax, x1, y1, x2, y2, color=GRAY_E, ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=11,
                                 linewidth=1.3, color=color, linestyle=ls, shrinkA=1, shrinkB=1))


def base(title, subtitle):
    fig, ax = plt.subplots(figsize=(10.5, 5.9 if "Project 1" in title else 5.5))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(0.03, 0.955, title, fontsize=12.5, fontweight="bold", va="top")
    ax.text(0.03, 0.905, subtitle, fontsize=8.2, color="#475569", va="top")
    return fig, ax


def project1():
    fig, ax = base(
        "Figure 1. SciFlow Project 1 — Generalizable scientific multi-agent harness",
        "Dynamic DAG planning and role collaboration over a bounded, versioned tool catalog; all outputs linked by SHA256 artifact manifests",
    )
    box(ax, 0.03, 0.76, 0.18, 0.10, "User NL request", "question + session\n+ dataset scope", BLUE, BLUE_E)
    box(ax, 0.26, 0.76, 0.21, 0.10, "Planner Agent (LLM)", "dynamic DAG\ncapability selection", BLUE, BLUE_E)
    box(ax, 0.52, 0.76, 0.21, 0.10, "Generic Harness", "schedule · budgets\nretry ≤ 2", GRAY, GRAY_E)
    box(ax, 0.78, 0.76, 0.19, 0.10, "Structured Events", "UUID · UTC\nredacted JSONL", GRAY, GRAY_E)
    for a, b in [(0.21, 0.26), (0.47, 0.52), (0.73, 0.78)]:
        arrow(ax, a, 0.81, b, 0.81)
    arrow(ax, 0.625, 0.76, 0.625, 0.71)

    roles = [
        ("Data Agent", "schema · filtering"),
        ("Analysis Agent", "SQL · graph.build"),
        ("Visualization Agent", "algorithms · HTML/D3"),
        ("Evaluator Agent", "pass / revise / uncertain"),
        ("Reporter Agent", "evidence-grounded"),
    ]
    for i, (t, s) in enumerate(roles):
        box(ax, 0.03 + i * 0.194, 0.57, 0.174, 0.10, t, s, GRAY, GRAY_E, fs=8.4, sub_fs=6.8)
    arrow(ax, 0.625, 0.71, 0.12, 0.67)

    box(ax, 0.03, 0.35, 0.45, 0.15, "Bounded Generic Tool Catalog (v1.0)",
        "dataset.inspect_schema · dataset.query_sql (read-only SQL)\n"
        "graph.build (reuse) · viz.publish · artifact.inspect · catalog.algorithms\n"
        "versioned inline d3@7.9.0 · no network · CSP", BLUE, BLUE_E, fs=8.8, sub_fs=6.8)
    box(ax, 0.51, 0.35, 0.22, 0.15, "Real Scientific Data",
        "OpenAlex ECNU DuckDB\n960 works + complete annual totals\n4,360 authors · 18,392 edges", GREEN, GREEN_E, fs=8.8)
    box(ax, 0.76, 0.35, 0.21, 0.15, "Artifact Store",
        "atomic writes · SHA256\nplan · SQL · graph · viz\nreplay (no LLM rerun)", GREEN, GREEN_E, fs=8.8)
    arrow(ax, 0.21, 0.57, 0.21, 0.50)
    arrow(ax, 0.48, 0.425, 0.51, 0.425)
    arrow(ax, 0.73, 0.425, 0.76, 0.425)

    box(ax, 0.03, 0.10, 0.37, 0.15, "Interactive Web UI (FastAPI + static HTML/JS)",
        "conversational UI · live trace · history gallery\nContinue-from-result lineage · sandboxed iframe", BLUE, BLUE_E, fs=8.6, sub_fs=6.7)
    box(ax, 0.43, 0.10, 0.26, 0.15, "Deterministic Validation",
        "row counts · graph schema · data provenance\nhash · CSP · source/truncation guard · revision", GRAY, GRAY_E, fs=8.8, sub_fs=6.7)
    box(ax, 0.72, 0.10, 0.25, 0.15, "Fail-closed Boundaries",
        "arbitrary generated Python: BLOCKED\nno verified isolated container runtime", RED, RED_E, fs=8.8, color=RED_E)
    arrow(ax, 0.865, 0.35, 0.865, 0.25)
    # Dashed revision feedback routed through the left margin back to the role agents
    for (x1, y1, x2, y2, head) in [(0.03, 0.16, 0.008, 0.16, "-"), (0.008, 0.16, 0.008, 0.62, "-"), (0.008, 0.62, 0.03, 0.62, "-|>")]:
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=head,
                                     mutation_scale=11, linewidth=1.3, color=RED_E, linestyle="--"))

    fig.savefig(OUT / "project1_architecture.png", dpi=180, bbox_inches="tight", facecolor="#ffffff")
    fig.savefig(OUT / "project1_architecture.pdf", bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)


def project2():
    fig, ax = base(
        "Figure 2. SciFlow Project 2 — Shared-harness partial reproduction of Nature 2019",
        "Paper question and published method notes drive real SciSciNet precomputed-metric analysis; findings validated against reported direction with explicit limits",
    )
    box(ax, 0.03, 0.73, 0.22, 0.13, "Research input",
        "Nature 2019 question +\npublic method notes\n(n_i, n_j, n_k; m ≤ 3)", BLUE, BLUE_E, fs=9)
    box(ax, 0.30, 0.73, 0.24, 0.13, "Shared SciFlow Core",
        "same Planner · Roles · ToolRunner\nEventLogger · ArtifactStore as P1", BLUE, BLUE_E, fs=9)
    box(ax, 0.59, 0.73, 0.19, 0.13, "Real SciSciNet v1",
        "24 × 1 MiB byte ranges\n70,303 rows · precomputed D", GREEN, GREEN_E, fs=9)
    box(ax, 0.83, 0.73, 0.14, 0.13, "Provenance",
        "source URL\nSHA256 · manifest", GRAY, GRAY_E, fs=9)
    for a, b in [(0.25, 0.30), (0.54, 0.59), (0.78, 0.83)]:
        arrow(ax, a, 0.795, b, 0.795)
    arrow(ax, 0.42, 0.73, 0.18, 0.62)
    arrow(ax, 0.685, 0.73, 0.50, 0.62)

    box(ax, 0.03, 0.43, 0.29, 0.16, "Dynamic LLM Plan (shared harness)",
        "real DeepSeek run 7a184de3 (PASS)\nplanner-v6 → data SQL → viz → evaluator\nno cached numbers; bounded revision loop", GRAY, GRAY_E, fs=8.8)
    box(ax, 0.355, 0.43, 0.29, 0.16, "Deterministic Secondary Analysis",
        "fixed-SQL baseline, labelled separate\nSQL binning · Spearman · Welch · K–W\nreport.docx + 2 figures", GREEN, GREEN_E, fs=8.8)
    box(ax, 0.68, 0.43, 0.29, 0.16, "Outputs",
        "Agent viz c046cc25 (interactive)\nAgent report + report.docx · figures\nscripts · manifests · replay", BLUE, BLUE_E, fs=8.8)
    arrow(ax, 0.32, 0.51, 0.355, 0.51)
    arrow(ax, 0.645, 0.51, 0.68, 0.51)

    box(ax, 0.03, 0.14, 0.39, 0.17, "Independent Validation vs Nature 2019",
        "Agent final: ρ(D) −0.120 · ρ(cit) +0.144 (n=70,303)\n"
        "small−large mean D +0.00482 · citations −4.22\n"
        "independent pandas/scipy PASS; WebKit interaction PASS", GRAY, GRAY_E, fs=8.6, sub_fs=6.8)
    box(ax, 0.45, 0.14, 0.25, 0.17, "Explicit Limitations",
        "precomputed D, not recomputed\nbyte-range sample, not 65M WOS\nnon-random; no author/topic controls", RED, RED_E, fs=8.6, color=RED_E)
    box(ax, 0.73, 0.14, 0.24, 0.17, "Verification & Boundaries",
        "104/104 viz numbers traceable · 9/9 claims\nWebKit render + interaction PASS\ncode.execute_untrusted fail-closed BLOCKED", BLUE, BLUE_E, fs=8.6, sub_fs=6.8)
    arrow(ax, 0.68, 0.43, 0.42, 0.31)

    fig.savefig(OUT / "project2_reproduction.png", dpi=180, bbox_inches="tight", facecolor="#ffffff")
    fig.savefig(OUT / "project2_reproduction.pdf", bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)


if __name__ == "__main__":
    project1()
    project2()
    print("DESIGN_FIGURES_OK")
