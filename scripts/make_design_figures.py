"""Render the two Option A design figures in journal (paper) style.

Outputs (single source of truth, deterministic layout):
  docs/design/project1_architecture.{svg,pdf,png}
  docs/design/project2_reproduction.{svg,pdf,png}

Paper-figure conventions applied:
  * final width 180 mm (double-column); text 5.4-7.0 pt Arial, (a)/(b) labels 8 pt bold
  * uniform 0.7 pt outlines / 0.75 pt connectors, flat low-saturation tints only
  * muted blue / purple / amber / grey / plum palette, colour-blind-aware + dash redundancy
  * captions are NOT embedded: standalone legends live in docs/design/FIGURE_LEGENDS.md
  * vector PDF (TrueType embedded, pdf.fonttype 42), editable-text SVG, 600 dpi PNG
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, PathPatch
from matplotlib.path import Path as MplPath

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "design"
OUT.mkdir(parents=True, exist_ok=True)

# --- journal typography / output settings -----------------------------------
matplotlib.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial"],   # single sans-serif family throughout
        "font.size": 6,
        "svg.fonttype": "none",   # keep SVG text editable
        "svg.hashsalt": "sciflow-design",
        "pdf.fonttype": 42,       # embed TrueType, editable in vector editors
        "ps.fonttype": 42,
        "axes.linewidth": 0.6,
        "savefig.facecolor": "white",
    }
)

# --- low-saturation, colour-blind-aware palette (<= 5 semantic hues) --------
INK = "#1A1A1A"
MUTED = "#4A4A4A"
BLUE = "#3F6FA8"      # agent / tool layer
BLUE_T = "#E9F0F8"
PURPLE = "#6A5A96"    # scientific data & artifacts
PURPLE_T = "#EEEBF5"
AMBER = "#9A6A22"     # deterministic baseline
AMBER_T = "#F7F0E4"
GREY = "#666666"      # interface
GREY_T = "#F2F3F4"
BOUND = "#7D4B5C"     # limits / fail-closed boundary (muted plum, no red+green pair)
BOUND_T = "#F4EBEE"

W = 180.0  # mm, double-column print width
PT = 0.3528  # mm per point


# ---------------------------------------------------------------------------
# Layout primitives (all coordinates in mm; t = distance from top edge)
# ---------------------------------------------------------------------------
class Sheet:
    def __init__(self, height: float):
        self.H = height
        self.fig = plt.figure(figsize=(W / 25.4, height / 25.4))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(0, height)
        self.ax.axis("off")
        self.renderer = self.fig.canvas.get_renderer()

    def Y(self, t: float) -> float:
        return self.H - t


def text_width_mm(sh: Sheet, artist) -> float:
    bbox = artist.get_window_extent(renderer=sh.renderer)
    return bbox.width / sh.fig.dpi * 25.4


def frame(sh, x, t, w, h, fc=GREY_T, ec=GREY, ls="-", lw=0.7, radius=1.2, z=2):
    y = sh.Y(t + h)
    sh.ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h,
            boxstyle=f"round,pad=0,rounding_size={radius}",
            linewidth=lw, edgecolor=ec, facecolor=fc, linestyle=ls, zorder=z,
        )
    )


def text(sh, x, t, s, size=5.8, color=INK, weight="normal", ha="left", va="center", z=5):
    return sh.ax.text(
        x, sh.Y(t), s, fontsize=size, color=color, fontweight=weight,
        ha=ha, va=va, zorder=z,
    )


def box(sh, x, t, w, h, title, lines=(), fc=GREY_T, ec=GREY, ls="-", lw=0.7,
        radius=1.2, title_fs=6.6, sub_fs=5.7, title_color=INK, sub_color=MUTED,
        align="center", pad_l=3.0, line_gap=1.30, title_weight="bold"):
    frame(sh, x, t, w, h, fc=fc, ec=ec, ls=ls, lw=lw, radius=radius)
    n = len(lines)
    line_h = sub_fs * PT * line_gap
    title_h = title_fs * PT * 1.15
    block = title_h + (0.9 if n else 0) + n * line_h
    top = t + (h - block) / 2.0
    if align == "center":
        text(sh, x + w / 2, top + title_h / 2, title, size=title_fs, color=title_color,
             weight=title_weight, ha="center")
        for i, ln in enumerate(lines):
            text(sh, x + w / 2, top + title_h + 0.9 + line_h * (i + 0.5), ln,
                 size=sub_fs, color=sub_color, ha="center")
    else:
        text(sh, x + pad_l, top + title_h / 2, title, size=title_fs, color=title_color,
             weight=title_weight, ha="left")
        for i, ln in enumerate(lines):
            text(sh, x + pad_l, top + title_h + 0.9 + line_h * (i + 0.5), ln,
                 size=sub_fs, color=sub_color, ha="left")


def pill(sh, x, t, w, h, label, fs=5.4, fc="#FFFFFF", ec=BLUE):
    frame(sh, x, t, w, h, fc=fc, ec=ec, ls="-", lw=0.65, radius=1.6)
    text(sh, x + w / 2, t + h / 2, label, size=fs, color=INK, ha="center")


def arrow(sh, pts, color=INK, lw=0.75, ls="-", ms=6.0, z=3):
    """Orthogonal/polyline connector with a compact filled arrowhead (t coords)."""
    P = [(x, sh.Y(t)) for x, t in pts]
    (x1, y1), (x2, y2) = P[-2], P[-1]
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    cut = min(1.35, dist * 0.45)
    xb, yb = x2 - dx / dist * cut, y2 - dy / dist * cut
    verts = P[:-1] + [(xb, yb)]
    codes = [MplPath.MOVETO] + [MplPath.LINETO] * (len(verts) - 1)
    sh.ax.add_patch(
        PathPatch(MplPath(verts, codes), fill=False, edgecolor=color, lw=lw, ls=ls,
                  joinstyle="miter", capstyle="butt", zorder=z)
    )
    sh.ax.add_patch(
        FancyArrowPatch((xb, yb), (x2, y2), arrowstyle="-|>", mutation_scale=ms,
                        lw=lw, color=color, shrinkA=0, shrinkB=0, zorder=z + 1)
    )


def panel(sh, t, letter, title):
    text(sh, 2.0, t, f"({letter})", size=8.0, weight="bold", va="top")
    text(sh, 8.2, t + 0.18, title, size=7.0, weight="bold", va="top")


def _text_w(sh: Sheet, s: str, size: float, weight: str) -> float:
    t = sh.ax.text(0.0, -500.0, s, fontsize=size, fontweight=weight)
    w = text_width_mm(sh, t)
    t.remove()
    return w


def audit_layout(sh, pad=1.0):
    """Fail loudly if any text artist exceeds the print canvas (clipping guard)."""
    scale = 25.4 / sh.fig.dpi
    worst = 0.0
    bottom = sh.H
    for t in sh.ax.texts:
        b = t.get_window_extent(renderer=sh.renderer)
        x0, x1 = b.x0 * scale, b.x1 * scale
        y0, y1 = b.y0 * scale, b.y1 * scale
        worst = max(worst, x1)
        bottom = min(bottom, y0)
        if x0 < -0.01 or x1 > W + 0.01 or y0 < -0.01 or y1 > sh.H + 0.01:
            raise AssertionError(f"text outside canvas: {t.get_text()!r} x=({x0:.1f},{x1:.1f}) y=({y0:.1f},{y1:.1f})")
    if worst > W - pad:
        raise AssertionError(f"text right edge {worst:.1f} mm exceeds safe margin ({W - pad:.1f} mm)")
    sizes = [t.get_fontsize() for t in sh.ax.texts]
    for t in sh.ax.texts:
        fs = t.get_fontsize()
        is_panel_label = fs == 8.0 and t.get_text() in {"(a)", "(b)"}
        if not (5.0 <= fs <= 7.0 or is_panel_label):
            raise AssertionError(f"font size {fs} pt out of spec for {t.get_text()!r}")
    print(
        f"  layout audit: rightmost text {worst:.1f} mm / {W:.0f} mm, "
        f"bottom margin {bottom:.1f} mm, text {min(sizes):.1f}-{max(sizes):.1f} pt"
    )


def save(sh, stem, title):
    audit_layout(sh)
    fig = sh.fig
    fig.savefig(
        OUT / f"{stem}.pdf",
        metadata={"Title": title, "Author": "SciFlow", "CreationDate": None, "ModDate": None},
    )
    fig.savefig(OUT / f"{stem}.svg", metadata={"Title": title, "Date": None})
    # matplotlib writes trailing spaces on path lines; strip for clean diffs
    svg_path = OUT / f"{stem}.svg"
    svg_path.write_text("\n".join(ln.rstrip() for ln in svg_path.read_text().splitlines()) + "\n")
    fig.savefig(OUT / f"{stem}.png", dpi=600)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Figure 1 — Project 1: generalisable scientific multi-agent harness
# ---------------------------------------------------------------------------
def project1():
    H = 143.0  # 180 x 143 mm, figure only (legend lives in FIGURE_LEGENDS.md)
    sh = Sheet(H)

    # ---- panel (a): agent workflow --------------------------------------
    panel(sh, 3.0, "a", "Agent workflow — from natural-language question to evidence-linked outputs")

    # Row A: request -> planner -> harness
    y_a, h_a = 13.0, 16.0
    box(sh, 2, y_a, 40, h_a, "User question",
        ["natural-language request", "session + dataset scope"], fc=GREY_T, ec=GREY)
    box(sh, 48, y_a, 66, h_a, "Planner agent (LLM)",
        ["dynamic DAG plan (no fixed workflow)", "capability → role assignment"], fc=BLUE_T, ec=BLUE)
    box(sh, 120, y_a, 58, h_a, "Shared harness",
        ["schedules roles · budgets", "retries ≤ 2 · event trace"], fc=BLUE_T, ec=BLUE)
    arrow(sh, [(42, 21), (48, 21)])
    arrow(sh, [(114, 21), (120, 21)])

    # Role-agent container
    ct, ch = 37.0, 39.0
    frame(sh, 2, ct, 176, ch, fc="#FFFFFF", ec=BLUE, lw=0.8, radius=1.4)
    sh.ax.plot([2.6, 177.4], [sh.Y(ct + 8.2), sh.Y(ct + 8.2)], color=BLUE, lw=0.55, zorder=3)
    text(sh, 5.5, ct + 4.4,
         "Harness runtime — plan executed across capability-scoped role agents "
         "(per-role LLM calls; append-only trace)", size=6.0, color=INK, weight="bold")
    arrow(sh, [(149, y_a + h_a), (149, ct)])

    # Five role boxes
    ry, rh, rw = ct + 11.5, 19.0, 30.0
    roles = [
        ("Data agent", ["schema inspection", "dataset filtering"]),
        ("Analysis agent", ["read-only SQL", "graph.build"]),
        ("Visualization agent", ["interactive HTML/D3", "versioned library"]),
        ("Evaluator agent", ["pass · revise", "or uncertain"]),
        ("Reporter agent", ["evidence-linked", "report & claims"]),
    ]
    rxs = [5 + i * 35 for i in range(5)]
    for x, (title, lines) in zip(rxs, roles):
        box(sh, x, ry, rw, rh, title, lines, fc=BLUE_T, ec=BLUE, title_fs=6.4, sub_fs=5.6)
    for i in range(4):
        arrow(sh, [(rxs[i] + rw, ry + rh / 2), (rxs[i + 1], ry + rh / 2)])

    # Bounded revision loop (Evaluator -> Analysis)
    rt = ry + rh + 3.6
    arrow(sh, [(125, ry + rh), (125, rt), (55, rt), (55, ry + rh)], color=BOUND, ls=(0, (3.2, 2.2)))
    lab = text(sh, 90, rt, "bounded revision (≤2)", size=5.4, color=BOUND, ha="center", weight="bold")
    lab.set_bbox(dict(facecolor="white", edgecolor="none", pad=1.2))

    # ---- panel (b): substrate, interfaces, trust boundary ---------------
    panel(sh, 83.0, "b", "Bounded substrate, interfaces and fail-closed trust boundary")

    by, bh = 91.0, 27.0
    box(sh, 2, by, 42, bh, "Real scientific data",
        ["OpenAlex ECNU subset", "960 works (2015–2022)", "4,360 authors · 18,392 edges",
         "DuckDB; raw SHA-256"], fc=PURPLE_T, ec=PURPLE, title_fs=6.4, sub_fs=5.5)
    box(sh, 50, by, 52, bh, "Bounded tool catalog v1.0",
        ["dataset.inspect_schema · dataset.query_sql", "graph.build · viz.publish",
         "artifact.inspect · catalog.algorithms", "read-only SQL · versioned d3@7.9.0",
         "no network · CSP"], fc=BLUE_T, ec=BLUE,
        title_fs=6.4, sub_fs=5.5)
    box(sh, 108, by, 40, bh, "Artifact store",
        ["atomic writes · SHA-256 manifest", "plan · SQL · graph · viz · report",
         "hash-chain lineage", "replay without LLM rerun"], fc=PURPLE_T, ec=PURPLE,
        title_fs=6.4, sub_fs=5.5)
    box(sh, 152, by, 26, bh, "Web workspace",
        ["FastAPI chat", "history gallery", "lineage restore", "sandboxed charts"],
        fc=GREY_T, ec=GREY, title_fs=6.2, sub_fs=5.4)

    arrow(sh, [(50, by + bh / 2), (44, by + bh / 2)])          # catalog reads data
    arrow(sh, [(102, by + bh / 2), (108, by + bh / 2)])        # catalog publishes artifacts
    arrow(sh, [(148, by + bh / 2), (152, by + bh / 2)])        # store serves workspace

    # fail-closed boundary strip
    st, shh = 124.0, 16.0
    frame(sh, 2, st, 176, shh, fc=BOUND_T, ec=BOUND, ls=(0, (4.2, 2.4)), lw=0.8, radius=1.2)
    text(sh, 5.0, st + 3.8, "Fail-closed boundary", size=6.6, color=BOUND, weight="bold")
    text(sh, 5.0, st + 8.2,
         "Arbitrary generated Python is unavailable: code.execute_untrusted → SANDBOX_UNAVAILABLE "
         "(no verified isolated runtime).", size=5.6, color=INK)
    text(sh, 5.0, st + 11.6,
         "SQL is read-only with DuckDB lockdown; generated HTML renders in a CSP-hardened sandboxed "
         "iframe; no external network access.", size=5.6, color=INK)

    save(sh, "project1_architecture", "Figure 1 - SciFlow Project 1 architecture")


# ---------------------------------------------------------------------------
# Figure 2 — Project 2: shared-harness partial reproduction (Nature 2019)
# ---------------------------------------------------------------------------
def project2():
    H = 150.0  # 180 x 150 mm, figure only (legend lives in FIGURE_LEGENDS.md)
    sh = Sheet(H)

    # ---- panel (a): two-track design -----------------------------------
    panel(sh, 3.0, "a", "Two-track reproduction design — primary Agent run and separately labeled deterministic baseline")

    box(sh, 2, 12.0, 176, 19.0, "Inputs",
        ["Published question and method notes (Wu, Wang & Evans, Nature 2019): team size → disruption; precomputed D definition",
         "SciSciNet v1 sample: 24 × 1 MiB byte ranges · 70,303 papers (1876–2022; 49,303 in 1954–2014) · source URL and SHA-256 manifest"],
        fc=GREY_T, ec=GREY, title_fs=6.6, sub_fs=5.7)

    # split bus from inputs to the two tracks
    bus = 38.0
    sh.ax.plot([58, 149], [sh.Y(bus), sh.Y(bus)], color=INK, lw=0.75, zorder=3)
    sh.ax.plot([89.9, 89.9], [sh.Y(31.0), sh.Y(bus)], color=INK, lw=0.75, zorder=3)
    arrow(sh, [(58, bus), (58, 46.0)])
    arrow(sh, [(149, bus), (149, 46.0)])

    # Track A (primary, agent-driven)
    at, ah = 46.0, 32.0
    frame(sh, 2, at, 112, ah, fc=BLUE_T, ec=BLUE, lw=0.8, radius=1.4)
    text(sh, 58, at + 4.7, "Track A — Agent-driven reproduction (primary, shared SciFlow harness)",
         size=6.5, color=INK, weight="bold", ha="center")
    labels = ["Plan (LLM)", "Read-only SQL", "Analyze + chart", "Evaluate + report"]
    pw, gap = 23.0, 4.0
    px = 58 - (4 * pw + 3 * gap) / 2
    for i, lb in enumerate(labels):
        pill(sh, px + i * (pw + gap), at + 11.2, pw, 9.0, lb)
        if i < 3:
            arrow(sh, [(px + i * (pw + gap) + pw, at + 15.7),
                       (px + (i + 1) * (pw + gap), at + 15.7)], ms=5.2)
    text(sh, 58, at + 26.2,
         "Final run 7a184de3 · evaluator PASS (agent verification) · report + interactive chart c046cc25",
         size=5.5, color=MUTED, ha="center")

    # Track B (deterministic baseline)
    frame(sh, 120, at, 58, ah, fc=AMBER_T, ec=AMBER, lw=0.8, radius=1.4)
    text(sh, 149, at + 4.7, "Track B — Deterministic baseline", size=6.3, color=INK,
         weight="bold", ha="center")
    box(sh, 122.5, at + 8.4, 53, 20.0, "separately labeled · fixed script",
        ["reproduce.py: fixed SQL", "pandas/scipy statistics", "report.docx + 2 figures",
         "not an Agent output"], fc="#FFFFFF", ec=AMBER, ls=(0, (2.2, 1.6)),
        title_fs=5.5, sub_fs=5.4, title_color=AMBER, title_weight="normal")

    # ---- panel (b): verification, limits, verdict -----------------------
    panel(sh, 87.0, "b", "Independent verification, explicit limits and verdict")

    vy, vh = 95.0, 28.0
    box(sh, 2, vy, 66, vh, "Independent recomputation (pandas/scipy)",
        ["n = 70,303 · small (m ≤ 3) 39,317 vs large 30,986",
         "mean D 0.00407 vs −0.00075 (gap +0.00482)",
         "mean citations 26.51 vs 30.73 (gap −4.22)",
         "Spearman ρ(D) = −0.120 · ρ(cites) = +0.144"],
        fc=PURPLE_T, ec=PURPLE, title_fs=6.4, sub_fs=5.5)
    box(sh, 72, vy, 52, vh, "Artifact traceability",
        ["104/104 inline chart values traced", "to query artifacts",
         "9/9 report claims match recomputation", "WebKit render + interaction PASS"],
        fc=BLUE_T, ec=BLUE, title_fs=6.4, sub_fs=5.5)
    box(sh, 128, vy, 50, vh, "Verdict — PARTIAL replication",
        ["directional agreement with the", "original finding (small teams more",
         "disruptive; larger teams more cited);", "not an exact numerical reproduction"],
        fc="#FFFFFF", ec=INK, lw=0.8, title_fs=6.3, sub_fs=5.5)

    # explicit limits + boundary strip
    lt, lh = 129.0, 18.0
    frame(sh, 2, lt, 176, lh, fc=BOUND_T, ec=BOUND, ls=(0, (4.2, 2.4)), lw=0.8, radius=1.2)
    text(sh, 5.0, lt + 3.7, "Explicit limits and fail-closed boundary", size=6.6,
         color=BOUND, weight="bold")
    text(sh, 5.0, lt + 8.3,
         "Disruption precomputed (not recomputed); byte-range sample, not the >65M-paper Web of Science "
         "corpus; non-random; no author/topic controls; descriptive, not causal.", size=5.6, color=INK)
    text(sh, 5.0, lt + 12.0,
         "Arbitrary generated code execution BLOCKED: code.execute_untrusted → SANDBOX_UNAVAILABLE "
         "(no verified isolated runtime).", size=5.6, color=INK)

    save(sh, "project2_reproduction", "Figure 2 - SciFlow Project 2 reproduction design")


if __name__ == "__main__":
    project1()
    project2()
    print("DESIGN_FIGURES_OK")
