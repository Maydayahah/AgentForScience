#!/usr/bin/env python3
"""Build and record the two SciFlow demo videos described in docs/DEMO.md.

Pipeline (all local, no network, no screen-recording permission required):
  1. Generate caption slides (HTML) from verified repository content.
  2. Synthesize English narration per scene with macOS `say` (Samantha) and
     measure its duration with `afinfo`.
  3. Build a storyboard JSON with real WebKit URLs/artifacts, actions and timing.
  4. Run the Swift recorder (scripts/record_demo.swift) which drives a real
     WKWebView, records 1280x720 frames via WKSnapshot + AVAssetWriter, and
     muxes the narration with AVFoundation.
  5. Write docs/demo/recording_manifest.json with hashes, timing and evidence.

Run: .venv/bin/python scripts/build_demo_videos.py [--project 1|2|all] [--no-record]
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".sciflow" / "runtime" / "demo_work"
BIN = ROOT / ".sciflow" / "runtime" / "demo_bin" / "record_demo"
OUT_DIR = ROOT / "docs" / "demo"
FRAMES_DIR = OUT_DIR / "frames"
BASE_URL = "http://127.0.0.1:8765"

S1 = "http://127.0.0.1:8765"
P1_SESSION = "b8a302ca-9485-4b60-a67e-1b018573cf66"
P1_FORCE_RUN = "2c372e07-33a0-4c79-a288-868cffaa64b5"
P1_FORCE_ART = "a960fecf-1daf-4822-b217-2e7f51618a5a"
P1_HEB_ART = "abe10d59-0829-447e-b2dd-127327af2140"
P1_TOP_RUN = "4ade0008-fc77-4009-bf50-9e94bd0c6a54"
P1_TOP_ART = "0fdd9d8a-f2e0-43e1-bc00-47ea5781d0ed"
P2_SESSION = "rev005-6aa173b7"
P2_BASE_RUN = "7a184de3-2126-4995-965d-b978c7f94790"
P2_BASE_ART = "c046cc25-ea4a-4797-8526-8a56c9f4494f"
P2_FOLLOW_RUN = "9b8b03f9-3296-473f-92b3-9a01ff623374"
P2_FOLLOW_ART = "ae20e1d7-85ef-43a1-b90d-a6cd38f34f17"
Q1_ART = "1600dbe7-7da3-41de-ad26-2a3cc07f5a57"
Q2_ART = "0bb1d412-ada6-494c-b33b-c77985864c43"
Q3_ART = "324a72da-a89a-43d1-8c8a-d4205ee75c6c"
HEAT_ART = "4d5464f4-1aac-4999-a8a8-ea1cb2e6a2b9"


def read_text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def b64(path: str) -> str:
    data = (ROOT / path).read_bytes()
    return base64.b64encode(data).decode("ascii")


BASE_CSS = r"""
*{box-sizing:border-box}
html,body{margin:0;width:100%;height:100%;overflow:hidden}
body{
  font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Helvetica Neue","Segoe UI",Arial,sans-serif;
  color:#0f172a;
  background:
    radial-gradient(1100px 560px at 92% -16%, #dbeafe 0%, rgba(219,234,254,0) 62%),
    radial-gradient(820px 480px at -6% 112%, #e0f2fe 0%, rgba(224,242,254,0) 58%),
    #f6f8fb;
}
.slide{height:100%;padding:30px 44px 18px;display:flex;flex-direction:column;position:relative;overflow:hidden}
.eyebrow{font-size:12.5px;letter-spacing:.14em;font-weight:800;color:#0369a1;text-transform:uppercase;margin-bottom:9px}
h1{font-size:38px;line-height:1.1;letter-spacing:-.028em;margin:0 0 12px;font-weight:760;color:#0b1220}
.lede{font-size:18px;line-height:1.45;color:#334155;margin:0 0 18px;max-width:1080px}
.foot{margin-top:auto;padding-top:10px;font-size:11.5px;color:#64748b;line-height:1.35;border-top:1px solid rgba(148,163,184,.35)}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.pill{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.04em;padding:3px 8px;border-radius:999px;background:#e0f2fe;color:#075985;border:1px solid #bae6fd}
.two{display:grid;grid-template-columns:1.08fr .92fr;gap:28px;align-items:center;flex:1;min-height:0}
.fig-card{height:100%;max-height:520px;background:#fff;border:1px solid #dbe4ee;border-radius:18px;padding:12px;box-shadow:0 18px 50px rgba(15,23,42,.10);display:flex;align-items:center;justify-content:center}
.fig-card img{max-width:100%;max-height:100%;object-fit:contain;border-radius:10px}
.bullets{display:flex;flex-direction:column;gap:13px;margin-top:4px}
.bullet{display:flex;gap:12px;align-items:flex-start}
.bullet .dot{flex:0 0 10px;width:10px;height:10px;margin-top:6px;border-radius:50%;background:#0ea5e9;box-shadow:0 0 0 4px rgba(14,165,233,.14)}
.bullet b{display:block;font-size:17px;letter-spacing:-.01em;margin-bottom:2px}
.bullet span{display:block;font-size:14.5px;color:#475569;line-height:1.35}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:6px;flex:1;min-height:0}
.card{background:rgba(255,255,255,.88);border:1px solid #dbe4ee;border-radius:16px;padding:16px 18px;box-shadow:0 10px 30px rgba(15,23,42,.06);overflow:hidden}
.card h2{font-size:17px;margin:0 0 10px;letter-spacing:-.01em}
.card.blue{border-top:4px solid #0284c7}.card.green{border-top:4px solid #059669}.card.amber{border-top:4px solid #d97706}
.card ul{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:8px}
.card li{font-size:14px;line-height:1.38;color:#334155;padding-left:14px;position:relative}
.card li:before{content:"";position:absolute;left:0;top:7px;width:5px;height:5px;border-radius:50%;background:#94a3b8}
.card li b{color:#0f172a}
.card code{font-size:12.3px;background:#f1f5f9;border:1px solid #e2e8f0;border-radius:5px;padding:1px 4px;color:#0f172a}
.stats{display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:1fr 1fr;gap:14px;flex:1;min-height:0;margin-top:4px}
.stat{background:rgba(255,255,255,.9);border:1px solid #dbe4ee;border-radius:16px;padding:14px 18px;box-shadow:0 10px 28px rgba(15,23,42,.06);display:flex;flex-direction:column;justify-content:center}
.stat .label{font-size:11.5px;font-weight:800;letter-spacing:.09em;text-transform:uppercase;color:#0369a1;margin-bottom:4px}
.stat .value{font-size:29px;line-height:1.05;font-weight:760;letter-spacing:-.03em;color:#0b1220}
.stat .sub{font-size:12.5px;color:#475569;line-height:1.35;margin-top:6px}
.doc{background:#fff;border:1px solid #cbd5e1;border-radius:12px;box-shadow:0 14px 40px rgba(15,23,42,.12);padding:18px 20px;display:flex;flex-direction:column;min-height:0;overflow:hidden}
.doc .doc-title{font-family:Georgia,"Times New Roman",serif;font-size:18px;font-weight:700;line-height:1.25;margin-bottom:4px}
.doc .doc-meta{font-family:Georgia,"Times New Roman",serif;font-size:11.5px;color:#64748b;margin-bottom:10px;line-height:1.35}
.doc .doc-body{font-family:Georgia,"Times New Roman",serif;font-size:12.8px;line-height:1.48;color:#1e293b}
.doc .doc-body p{margin:0 0 7px}
.doc .stamp{align-self:flex-start;margin-top:8px;font-size:10.5px;font-family:ui-monospace,Menlo,monospace;background:#fef3c7;border:1px solid #fcd34d;color:#92400e;padding:3px 7px;border-radius:6px}
.baseline-grid{display:grid;grid-template-columns:1.02fr .98fr;gap:22px;flex:1;min-height:0;margin-top:4px}
.figs{display:grid;grid-template-rows:1fr 1fr;gap:12px;min-height:0}
.figbox{background:#fff;border:1px solid #dbe4ee;border-radius:12px;padding:8px;display:flex;flex-direction:column;min-height:0;box-shadow:0 8px 24px rgba(15,23,42,.06)}
.figbox img{min-height:0;flex:1;width:100%;height:100%;object-fit:contain}
.figbox .cap{font-size:10.5px;color:#64748b;font-family:ui-monospace,Menlo,monospace;padding:2px 4px 0}
.banner{margin-top:12px;background:#0b1220;color:#f8fafc;border-radius:12px;padding:12px 18px;font-size:15px;font-weight:650;letter-spacing:-.01em;display:flex;align-items:center;gap:10px}
.banner .tag{background:#0ea5e9;color:#042f4f;border-radius:6px;padding:2px 8px;font-size:11px;font-weight:800;letter-spacing:.06em;text-transform:uppercase}
"""


def slide(body: str, extra_css: str = "") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}
{extra_css}
</style></head><body><div class="slide">{body}</div></body></html>"""


def p1_intro_slide() -> str:
    img = b64("docs/design/project1_architecture.png")
    body = f"""
<div class="eyebrow">Project 1 · LLM multi-agent framework for data science</div>
<div class="two">
  <div>
    <h1>From a research question<br>to verified interactive analysis.</h1>
    <p class="lede">A shared Harness plans a capability DAG, runs per-role LLM calls, executes bounded read-only tools, and verifies every artifact.</p>
    <div class="bullets">
      <div class="bullet"><span class="dot"></span><div><b>Real DeepSeek runs on real data</b><span>OpenAlex ECNU subset + SciSciNet v1 — no scripted answers or cached results</span></div></div>
      <div class="bullet"><span class="dot"></span><div><b>Three required visualization classes</b><span>Standard statistical chart · force-directed network · hierarchical edge bundling</span></div></div>
      <div class="bullet"><span class="dot"></span><div><b>Conversational workspace</b><span>Saved history gallery · explicit follow-up lineage · Evidence &amp; trace tabs</span></div></div>
    </div>
  </div>
  <div class="fig-card"><img src="data:image/png;base64,{img}" alt="Project 1 architecture"></div>
</div>
<div class="foot">Recorded from the running local app (WebKit/WKWebView) · agent-verified evidence in repository · human review pending · no external network shown</div>
"""
    return slide(body)


def p1_security_slide() -> str:
    body = """
<div class="eyebrow">Project 1 · Verification &amp; boundaries</div>
<h1 style="font-size:34px;margin-bottom:10px">What is verified — and what remains open.</h1>
<div class="grid3">
  <div class="card blue">
    <h2>Security boundary</h2>
    <ul>
      <li><b>REV-006 audit: 13/13 checks pass</b> across 8 real runs</li>
      <li><b>0</b> <code>eval / exec / subprocess</code> in the agent runtime</li>
      <li>Read-only SQL guard + DuckDB external access locked (<code>enable_external_access=false</code>, config locked)</li>
      <li>HTML data-provenance guard, CSP header and <code>sandbox="allow-scripts"</code> iframe</li>
      <li><code>code.execute_untrusted</code> → <b>fail-closed</b> <code>SANDBOX_UNAVAILABLE</code></li>
    </ul>
  </div>
  <div class="card green">
    <h2>Verification evidence</h2>
    <ul>
      <li><b>Q1</b> standard chart <code>59f5200a…</code> PASS — complete annual OpenAlex counts</li>
      <li><b>Q2</b> force network <code>e34daa9b…</code> PASS — 150 nodes / 449 real edges</li>
      <li><b>Q3</b> hierarchical edge bundling <code>3b669759…</code> PASS — exact reuse + 158 hierarchy links</li>
      <li><b>Held-out</b> heatmap <code>8c4e853a…</code> + follow-up <code>8119958e…</code> PASS</li>
      <li>Real WebKit <code>interaction_pass=true</code> · <b>34 tests passed</b></li>
      <li>History open / refresh: <b>zero new LLM calls</b></li>
    </ul>
  </div>
  <div class="card amber">
    <h2>Open limits</h2>
    <ul>
      <li><b>BLOCKER-SANDBOX</b>: no verified container / OS isolation; arbitrary generated code stays unavailable</li>
      <li>Text-only follow-up <code>e81c7f66…</code> is <b>PARTIAL</b> (evaluator / reporter ordering in the harness)</li>
      <li>Local loopback backend, unauthenticated; do not expose</li>
      <li>R0–R4 and REV-* human review gates <b>pending</b></li>
      <li>These demo videos are recorded locally for review; no remote or upload</li>
    </ul>
  </div>
</div>
<div class="foot">Evidence: docs/REV006_CODE_SECURITY_AUDIT.md · docs/REV003_THREE_VIZ.md · docs/REV004_GENERALITY_FOLLOWUP.md · docs/UX_WORKSPACE_REFACTOR.md §6 · artifacts/evidence/</div>
"""
    return slide(body)


def p2_intro_slide() -> str:
    img = b64("docs/design/project2_reproduction.png")
    body = f"""
<div class="eyebrow">Project 2 · Agent-driven reproduction of a Nature 2019 paper</div>
<div class="two">
  <div>
    <h1>Reproducing how team size relates to disruption and citations.</h1>
    <p class="lede">Wu, Wang &amp; Evans, <i>Nature</i> 566, 378–382 (2019) — reproduced with the same shared SciFlow Harness and a real SciSciNet v1 sample.</p>
    <div class="bullets">
      <div class="bullet"><span class="dot"></span><div><b>Real DeepSeek Agent run</b><span>6-step LLM plan · 9 LLM calls · 3 query artifacts · 1 interactive chart</span></div></div>
      <div class="bullet"><span class="dot"></span><div><b>Real SciSciNet v1 sample</b><span>70,303 papers · 1876–2022 · 49,303 in 1954–2014 · precomputed Disruption</span></div></div>
      <div class="bullet"><span class="dot"></span><div><b>Honest verdict</b><span>Partial independent replication: direction matches, not an exact numerical reproduction</span></div></div>
    </div>
  </div>
  <div class="fig-card"><img src="data:image/png;base64,{img}" alt="Project 2 reproduction"></div>
</div>
<div class="foot">Recorded from the running local app (WebKit/WKWebView) · final Agent run 7a184de3… PASS (agent verification) · human review pending</div>
"""
    return slide(body)


def p2_verification_slide() -> str:
    body = """
<div class="eyebrow">Project 2 · Independent verification</div>
<h1 style="font-size:34px;margin-bottom:10px">Checked against the data — not the agent's self-report.</h1>
<div class="stats">
  <div class="stat"><div class="label">Sample</div><div class="value">70,303</div><div class="sub">papers · 1876–2022 · 49,303 in 1954–2014 · precomputed SciSciNet v1 metrics</div></div>
  <div class="stat"><div class="label">Team groups</div><div class="value">39,317 / 30,986</div><div class="sub">small m ≤ 3 / large m &gt; 3 · mean observation-level rank percentiles 0.521 / 0.469 (disruption)</div></div>
  <div class="stat"><div class="label">Mean Disruption</div><div class="value">0.00407 / −0.00075</div><div class="sub">small / large · gap = +0.00482</div></div>
  <div class="stat"><div class="label">Mean Citation_Count</div><div class="value">26.51 / 30.73</div><div class="sub">small / large · gap = −4.22</div></div>
  <div class="stat"><div class="label">Tie-corrected Spearman ρ</div><div class="value">−0.120 / +0.144</div><div class="sub">ρ(Team_Size, Disruption) / ρ(Team_Size, Citation_Count), n = 70,303</div></div>
  <div class="stat"><div class="label">Independent checks</div><div class="value">104/104 · 9/9 · 0</div><div class="sub">inline chart numbers traceable · report claims match · causal-language hits · overall_pass = true</div></div>
</div>
<div class="foot">pandas / scipy recomputation from datasets/derived/sciscinet_p2_subset.parquet · artifacts/evidence/rev005_report_query_consistency.json · report: docs/REV005_SCISCINET_AGENT_REPRODUCTION.md</div>
"""
    return slide(body)


def p2_baseline_slide() -> str:
    fig1 = b64("projects/reproduction/output/figures/fig1_team_size_disruption_citations.png")
    fig2 = b64("projects/reproduction/output/figures/fig2_window_sensitivity.png")
    body = f"""
<div class="eyebrow">Project 2 · Baseline and scope</div>
<h1 style="font-size:32px;margin-bottom:8px">A deterministic baseline — kept separate from the Agent run.</h1>
<div class="baseline-grid">
  <div class="doc">
    <div class="doc-title">Partial Independent Replication: Team Size, Disruption and Citations</div>
    <div class="doc-meta">SciFlow Project 2 · Nature 2019 (Wu, Wang &amp; Evans) · generated UTC 2026-12-23T14:16:38Z<br>Deterministic run 4318a7d8-63d3-4309-abbc-56cd7427e10f · fixed-SQL script cli/reproduce.py</div>
    <div class="doc-body">
      <p><b>Sampling:</b> 24 × 1 MiB byte-range sample of SciSciNet v1 SciSciNet_Papers.tsv; 70,303 real rows, 1876–2022; Disruption is precomputed and not recomputed.</p>
      <p><b>Statistical checks (deterministic n = 10,000):</b> Spearman(log2 team_size, disruption) = −0.1296; Spearman(log2 team_size, citations) = +0.2183; Welch t = 2.7397, p = 0.00615; Kruskal–Wallis H = 184.85.</p>
      <p><b>Verdict in report:</b> directional agreement with nuance; partial independent replication, not an exact numerical reproduction.</p>
    </div>
    <div class="stamp">Shared-harness note in report: PARTIAL — old P08 run ed3f6cc3… (2026-12-23)</div>
  </div>
  <div class="figs">
    <div class="figbox"><img src="data:image/png;base64,{fig1}" alt="fig1"><div class="cap">output/figures/fig1_team_size_disruption_citations.png</div></div>
    <div class="figbox"><img src="data:image/png;base64,{fig2}" alt="fig2"><div class="cap">output/figures/fig2_window_sensitivity.png</div></div>
  </div>
</div>
<div class="foot">Not the Agent run: final Agent reproduction is reported in docs/REV005_SCISCINET_AGENT_REPRODUCTION.md + artifacts/evidence/rev005_agent_reproduction_evidence.json · report.docx is the separately labeled deterministic baseline</div>
"""
    return slide(body)


def p2_limits_slide() -> str:
    body = """
<div class="eyebrow">Project 2 · Verdict &amp; limitations</div>
<h1 style="font-size:34px;margin-bottom:10px">Partial independent replication, with limits in view.</h1>
<div class="grid3">
  <div class="card green">
    <h2>Direction matches the paper</h2>
    <ul>
      <li>Small teams (m ≤ 3) show higher mean disruption (0.00407 vs −0.00075)</li>
      <li>Large teams (m &gt; 3) show higher mean citations (30.73 vs 26.51)</li>
      <li>Median disruption falls and median citations rise with team size</li>
      <li>Robust across W = 5 / 10 / 20 / 40 windows; year-stratified gaps stay positive</li>
      <li>Agent final run <code>7a184de3…</code> PASS / evaluator <code>pass</code></li>
    </ul>
  </div>
  <div class="card amber">
    <h2>Scope limits</h2>
    <ul>
      <li><b>Disruption is precomputed</b> in SciSciNet v1 — not recomputed from citation neighborhoods</li>
      <li>Deterministic byte-range sample, <b>not uniform random</b>; 70,303 papers, 49,303 in 1954–2014</li>
      <li>No author, topic or journal controls; correlational only — <b>no causal claims</b></li>
      <li>Original study uses &gt;65M WoS papers 1954–2014; this is a partial replication</li>
    </ul>
  </div>
  <div class="card blue">
    <h2>Retained history &amp; gates</h2>
    <ul>
      <li>Earlier runs retained: revise, Binder FAIL, Pearson mislabel, fabricated arrays, truncated JSON</li>
      <li><code>BLOCKER-SANDBOX</code>: arbitrary code execution fail-closed</li>
      <li>Local loopback backend without authentication</li>
      <li>R0–R4 and REV-* human review gates <b>HUMAN_REVIEW_PENDING</b></li>
    </ul>
  </div>
</div>
<div class="banner"><span class="tag">Verdict</span> PARTIAL independent replication · Agent-driven run PASS (agent verification) · human review pending</div>
"""
    return slide(body)


# ---------- JS interaction helpers ----------

def js_hover(selector: str, index: int = 0, fx: float = 0.5, fy: float = 0.5) -> str:
    sel = json.dumps(selector)
    return (
        "(()=>{const els=document.querySelectorAll(" + sel + ");"
        f"if(!els.length) return 'missing';const el=els[Math.min({index},els.length-1)];"
        "const r=el.getBoundingClientRect();const x=r.left+r.width*" + str(fx) + ",y=r.top+r.height*" + str(fy) + ";"
        "for(const t of ['mouseover','mouseenter','mousemove'])el.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,clientX:x,clientY:y}));"
        "for(const t of document.querySelectorAll('#tip,#tooltip,.tip')){const s=(t.innerText||'').trim();if(s){t.style.transition='none';t.style.opacity='1';}}"
        "for(const t of document.querySelectorAll('#sciflow-visual div,.chart-wrap div')){const cs=getComputedStyle(t);"
        "if((cs.position==='absolute'||cs.position==='fixed')&&cs.pointerEvents==='none'&&(t.innerText||'').trim()){t.style.transition='none';t.style.opacity='1';}}"
        "return 'hover';})()"
    )


def js_click(selector: str, index: int = 0) -> str:
    sel = json.dumps(selector)
    return (
        "(()=>{const els=document.querySelectorAll(" + sel + ");"
        f"if(!els.length) return 'missing';const el=els[Math.min({index},els.length-1)];"
        "const r=el.getBoundingClientRect();const x=r.left+r.width/2,y=r.top+r.height/2;"
        "el.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,clientX:x,clientY:y}));return 'click';})()"
    )


def js_click_gallery(artifact: str) -> str:
    return (
        "(()=>{const b=document.querySelector('#viz-history .gallery-card[data-artifact=\"" + artifact + "\"]');"
        "if(!b) return 'missing gallery card';b.click();return 'opened '+" + json.dumps(artifact[:8]) + ";})()"
    )


def js_scroll_message(run_id: str) -> str:
    return (
        "(()=>{const m=document.getElementById('messages');const el=m.querySelector('.msg-agent[data-run=\"" + run_id + "\"]');"
        "if(!el) return 'no message';m.scrollTop=el.getBoundingClientRect().top-m.getBoundingClientRect().top+m.scrollTop-8;return 'scrolled';})()"
    )


def js_open_evidence(tab: str, scroll: bool = True) -> str:
    return (
        "(()=>{const ep=document.getElementById('evidence-panel');if(!ep) return 'no panel';ep.open=true;"
        "const t=document.querySelector('.tab[data-tab=\"" + tab + "\"]');if(t) t.click();"
        + ("ep.scrollIntoView({block:'end',behavior:'smooth'});" if scroll else "")
        + "return 'evidence " + tab + "';})()"
    )


# ---------- project scene definitions ----------

def project1_scenes() -> list[dict]:
    return [
        dict(
            id="01_intro",
            kind="slide",
            duration_min=12.0,
            slide="p1_intro.html",
            caption="Project 1 — LLM multi-agent framework for data science · real DeepSeek runs on OpenAlex + SciSciNet · local WebKit app",
            narration="This is Project 1: an LLM multi-agent framework for data science. A planner creates a capability DAG, and role agents inspect data, write read-only SQL, generate interactive visualizations, evaluate, and report. All results are real runs on OpenAlex and SciSciNet data, recorded locally.",
            frame_path="docs/demo/frames/project1_01_intro.png",
            frame_offset=3.0,
        ),
        dict(
            id="02_workspace",
            kind="url",
            url=f"{BASE_URL}/?session={P1_SESSION}&run={P1_TOP_RUN}&artifact={P1_TOP_ART}",
            wait_for="!!document.querySelector('#viz-iframe') && document.body.dataset.artifactId === '" + P1_TOP_ART + "' && document.querySelectorAll('#viz-history .gallery-card').length > 3",
            settle=1.8,
            duration_min=27.0,
            caption="Conversational workspace · chat + hash-verified sandboxed chart · history gallery restores saved artifacts without an LLM call",
            narration="This is the live conversational workspace in WebKit. The chat keeps each request and its delivered chart. The selected result renders in a hash-verified, sandboxed iframe. The history gallery restores saved artifacts without calling the model. Here I switch between saved results, then open the Evidence and trace panel to inspect the run artifacts.",
            actions=[
                (1.2, js_scroll_message(P1_TOP_RUN)),
                (4.8, js_click_gallery(P2_FOLLOW_ART)),
                (9.8, js_click_gallery(P1_TOP_ART)),
                (14.5, js_open_evidence("artifacts", scroll=True)),
                (21.0, "window.scrollTo({top:0,behavior:'smooth'}); 'top'"),
            ],
            frame_path="docs/demo/frames/project1_02_workspace.png",
            frame_offset=12.0,
        ),
        dict(
            id="03_q1_standard_chart",
            kind="url",
            url=f"{BASE_URL}/artifacts/{Q1_ART}?view=fit",
            wait_for="document.querySelectorAll('#controls .chip').length===2 && !!document.querySelector('#chart')",
            settle=1.2,
            duration_min=24.0,
            caption="Q1 · Standard statistical chart — run 59f5200a… PASS · artifact 1600dbe7… · complete OpenAlex annual counts (2,536 → 5,423), not the 120/year sample",
            narration="First required class: a standard statistical chart. Run 59f5200a passed evaluation. It plots complete OpenAlex annual publication counts for East China Normal University, rising from 2,536 in 2015 to 5,423 in 2022. Hovering shows exact values, and clicking a legend chip toggles a series.",
            actions=[
                (1.4, js_hover("#chart rect[fill=transparent]", 0, 0.86, 0.5)),
                (6.0, js_hover("#chart rect[fill=transparent]", 0, 0.50, 0.45)),
                (10.2, js_click('#controls .chip[data-key="journal_articles"]', 0)),
                (13.2, js_click('#controls .chip[data-key="journal_articles"]', 0)),
                (16.2, js_hover("#chart rect[fill=transparent]", 0, 0.94, 0.35)),
            ],
            frame_path="docs/demo/frames/project1_03_q1.png",
            frame_offset=7.0,
        ),
        dict(
            id="04_q2_force_network",
            kind="url",
            url=f"{BASE_URL}/artifacts/{Q2_ART}?view=fit",
            wait_for="document.querySelectorAll('.node').length >= 100",
            settle=1.4,
            duration_min=23.0,
            caption="Q2 · Network visualization — run e34daa9b… PASS · artifact 0bb1d412… · 150 nodes / 449 real co-authorship edges · force-directed layout",
            narration="Second: a network visualization. This D3 force-directed layout shows 150 authors and 449 real co-authorship edges. Hovering shows author details; clicking a node highlights its collaborators; the search box filters matching authors.",
            actions=[
                (1.6, js_hover(".node", 8, 0.5, 0.5)),
                (6.2, js_click(".node", 8)),
                (10.5, "(()=>{const el=document.getElementById('search');if(!el)return 'no search';el.focus();el.value='Chen';el.dispatchEvent(new Event('input',{bubbles:true}));return el.value;})()"),
                (15.0, "(()=>{const el=document.getElementById('reset');if(el)el.click();return 'reset';})()"),
                (17.5, js_hover(".node", 20, 0.5, 0.5)),
            ],
            frame_path="docs/demo/frames/project1_04_q2.png",
            frame_offset=7.0,
        ),
        dict(
            id="05_q3_hierarchical_edge_bundling",
            kind="url",
            url=f"{BASE_URL}/artifacts/{Q3_ART}?view=fit",
            wait_for="document.querySelectorAll('.node').length >= 100",
            settle=1.6,
            duration_min=25.0,
            caption="Q3 · Advanced network layout — hierarchical edge bundling · run 3b669759… PASS · artifact 324a72da… · exact graph reuse + 158 hierarchy links",
            narration="Third: an advanced network layout, hierarchical edge bundling. Run 3b669759 passed after a generic fix for graph truncation. It reuses the exact same graph, 150 nodes and 449 edges, plus 158 hierarchy links from root to field to author. Bundled paths reduce clutter, and clicking highlights an author's connections.",
            actions=[
                (1.8, js_hover(".node", 5, 0.5, 0.5)),
                (6.8, js_click(".node", 5)),
                (11.5, "(()=>{const el=document.getElementById('search');if(!el)return 'no search';el.focus();el.value='Chen';el.dispatchEvent(new Event('input',{bubbles:true}));return el.value;})()"),
                (15.5, "(()=>{const el=document.getElementById('reset');if(el)el.click();return 'reset';})()"),
                (18.5, js_hover(".node", 30, 0.5, 0.5)),
            ],
            frame_path="docs/demo/frames/project1_05_q3.png",
            frame_offset=8.0,
        ),
        dict(
            id="06_heldout_heatmap",
            kind="url",
            url=f"{BASE_URL}/artifacts/{HEAT_ART}?view=fit",
            wait_for="document.querySelectorAll('rect.cell').length > 50",
            settle=1.2,
            duration_min=19.0,
            caption="Held-out request · fields × year heatmap — run 8c4e853a… PASS · artifact 4d5464f4… · dynamic plan, no case-specific workflow",
            narration="Generality is tested with a held-out question: a heatmap of research fields by publication year. Run 8c4e853a passed with a dynamic plan, and follow-up run 8119958e produced a new chart. The agent runtime has no request-specific branches or case workflows.",
            actions=[
                (1.5, js_hover("rect.cell", 30, 0.5, 0.5)),
                (6.0, js_hover("rect.cell", 65, 0.5, 0.5)),
                (9.5, js_click("rect.cell", 30)),
                (12.5, js_hover("rect.cell", 80, 0.5, 0.5)),
            ],
            frame_path="docs/demo/frames/project1_06_heatmap.png",
            frame_offset=7.0,
        ),
        dict(
            id="07_multiturn_and_refresh",
            kind="url",
            url=f"{BASE_URL}/?session={P2_SESSION}&run={P2_BASE_RUN}&artifact={P2_BASE_ART}",
            wait_for="!!document.querySelector('#viz-iframe') && document.querySelectorAll('#viz-history .gallery-card').length > 1",
            settle=1.8,
            duration_min=32.0,
            caption="Multi-turn & refresh · 7a184de3… → follow-up 9b8b03f9… PASS (new chart ae20e1d7…) · text-only e81c7f66… PARTIAL · refresh restores state",
            narration="Multi-turn follow-ups are explicit: prior runs and artifacts are recorded as parents. A visualization follow-up, run 9b8b03f9, passed and produced a new bar chart. A text-only follow-up is honestly partial because of a known harness ordering limitation. After a browser refresh, the conversation, selected run, and chart are restored from disk.",
            actions=[
                (1.3, js_scroll_message(P2_BASE_RUN)),
                (4.5, js_click_gallery(P2_FOLLOW_ART)),
                (9.5, "document.getElementById('viz-frame').scrollIntoView({block:'center',behavior:'smooth'}); 'stage'"),
                (12.5, js_open_evidence("lineage", scroll=True)),
                (18.5, "window.scrollTo({top:0,behavior:'smooth'}); location.reload(); 'reloading'"),
                (25.0, "document.getElementById('viz-frame').scrollIntoView({block:'center'}); 'restored'"),
            ],
            frame_path="docs/demo/frames/project1_07_multiturn.png",
            frame_offset=22.0,
        ),
        dict(
            id="08_security_and_limits",
            kind="slide",
            duration_min=25.0,
            slide="p1_security.html",
            caption="Verification & boundaries — REV-006 13/13 · SQL read-only + DuckDB lockdown · CSP + sandboxed iframe · fail-closed sandbox · 34 tests passed",
            narration="The security audit passed thirteen of thirteen checks: zero eval, exec, or subprocess calls in the agent runtime, a read-only SQL guard with DuckDB external access locked, and HTML rendered under CSP inside a sandboxed iframe. Arbitrary generated code execution stays fail-closed because no verified isolated runtime exists. Human review gates remain pending.",
            frame_path="docs/demo/frames/project1_08_security.png",
            frame_offset=3.0,
        ),
    ]


def project2_scenes() -> list[dict]:
    return [
        dict(
            id="01_intro",
            kind="slide",
            duration_min=15.0,
            slide="p2_intro.html",
            caption="Project 2 — Agent-driven reproduction of Wu, Wang & Evans (Nature 2019) · same shared SciFlow Harness · real DeepSeek run on SciSciNet v1",
            narration="Project 2 asks an LLM agent system to reproduce the main findings of Wu, Wang and Evans, Nature 2019: how team size relates to disruption and citations. The system uses the same shared SciFlow harness and a real SciSciNet sample of seventy thousand papers.",
            frame_path="docs/demo/frames/project2_01_intro.png",
            frame_offset=3.0,
        ),
        dict(
            id="02_agent_run_ui",
            kind="url",
            url=f"{BASE_URL}/?session={P2_SESSION}&run={P2_BASE_RUN}&artifact={P2_BASE_ART}",
            wait_for="!!document.querySelector('#viz-iframe') && document.querySelectorAll('#viz-history .gallery-card').length > 1",
            settle=1.8,
            duration_min=31.0,
            caption="Final Agent run 7a184de3… — PASS / evaluator pass · 6-step LLM plan · 9 LLM calls · 3 query artifacts · chart c046cc25… (300,429 B)",
            narration="Here is the final Agent-driven run, 7a184de3. The planner produced a six-step plan; role agents made nine real LLM calls and ran three read-only queries. The evaluator passed the run, and the reporter delivered the written analysis. The Evidence panel records the trace and hash-verified artifacts; the chart is artifact c046cc25.",
            actions=[
                (1.2, js_scroll_message(P2_BASE_RUN)),
                (4.0, "(()=>{const b=document.querySelector('.link-btn[data-action=\"toggle-report\"][data-run=\"" + P2_BASE_RUN + "\"]');if(b){b.click();return 'expanded';}return 'no toggle';})()"),
                (8.0, js_open_evidence("artifacts", scroll=True)),
                (14.0, "(()=>{const t=document.querySelector('.tab[data-tab=\"events\"]');if(t)t.click();return 'events';})()"),
                (20.0, "document.getElementById('viz-frame').scrollIntoView({block:'center',behavior:'smooth'}); 'stage'"),
            ],
            frame_path="docs/demo/frames/project2_02_agent_run.png",
            frame_offset=10.0,
        ),
        dict(
            id="03_chart_interaction",
            kind="url",
            url=f"{BASE_URL}/artifacts/{P2_BASE_ART}?view=fit",
            wait_for="document.querySelectorAll('#p1 rect.bar').length > 0 && !!document.querySelector('#p4')",
            settle=1.4,
            duration_min=29.0,
            caption="4-panel interactive chart · artifact c046cc25… · mean disruption 0.00407 vs −0.00075 · mean citations 26.51 vs 30.73 · hover / click verified in WebKit",
            narration="This is the generated four-panel chart: mean rank percentiles by team size, the small-versus-large contrast, robustness across five to forty year windows, and year-stratified gaps. Hovering exposes exact values; clicking highlights a team-size bucket. Mean disruption is 0.00407 for small teams versus minus 0.00075 for large teams; mean citations are 26.51 versus 30.73.",
            actions=[
                (1.5, js_hover("#p1 rect.bar", 6, 0.5, 0.5)),
                (5.5, js_click("#p1 rect.bar", 2)),
                (9.5, js_hover("#p3 circle", 2, 0.5, 0.5)),
                (13.5, js_hover("#p4 rect", 1, 0.5, 0.5)),
                (17.5, js_hover("#p2 rect", 0, 0.5, 0.5)),
                (22.0, js_click("#p1 rect.bar", 2)),
            ],
            frame_path="docs/demo/frames/project2_03_chart.png",
            frame_offset=2.6,
        ),
        dict(
            id="04_independent_verification",
            kind="slide",
            duration_min=29.0,
            slide="p2_verification.html",
            caption="Independent recomputation (pandas/scipy) · n = 70,303 · 104/104 inline viz numbers traceable · 9/9 report claims match · 0 causal-language hits · overall_pass = true",
            narration="Verification is independent of the agent's own report. A separate pandas and scipy script recomputes statistics directly from the Parquet file. Out of 70,303 papers, 39,317 are small-team and 30,986 large-team. Spearman correlations are minus 0.120 for disruption and plus 0.144 for citations. All 104 inline chart numbers trace to query artifacts, all nine required report claims match, and the causal-language scan finds zero hits.",
            frame_path="docs/demo/frames/project2_04_verification.png",
            frame_offset=4.0,
        ),
        dict(
            id="05_deterministic_baseline",
            kind="slide",
            duration_min=29.0,
            slide="p2_baseline.html",
            caption="Deterministic baseline (fixed SQL) · report.docx + fig1/fig2 · kept separate from the Agent run · its P08 PARTIAL note belongs to old run ed3f6cc3…",
            narration="The repository also keeps a separately labeled deterministic baseline generated by a fixed-SQL script. It produces the Word report and two figures shown here, with rank correlations minus 0.1296 and plus 0.2183 on a ten-thousand-row deterministic sample. This is not the Agent run. The old partial harness note in this report belongs to an earlier run; the final Agent reproduction is reported in Markdown and JSON evidence.",
            frame_path="docs/demo/frames/project2_05_baseline.png",
            frame_offset=4.0,
        ),
        dict(
            id="06_limits_and_verdict",
            kind="slide",
            duration_min=28.0,
            slide="p2_limits.html",
            caption="Verdict: PARTIAL independent replication · Agent run 7a184de3… PASS (agent verification) · human review pending · no causal claims",
            narration="The scientific verdict is a partial independent replication: direction matches the paper, but disruption is precomputed, the byte-range sample is not a random sample of the sixty-five-million-paper corpus, results are correlational, and there are no author, topic, or journal controls. Earlier failed and rejected runs are retained in the evidence, the sandbox stays fail-closed, and human review is pending.",
            frame_path="docs/demo/frames/project2_06_limits.png",
            frame_offset=4.0,
        ),
    ]


def audio_duration(aiff: Path) -> float:
    out = subprocess.check_output(["afinfo", str(aiff)], text=True, errors="replace")
    for line in out.splitlines():
        if "estimated duration" in line:
            return float(line.split(":", 1)[1].strip().split()[0])
    raise RuntimeError(f"no duration in afinfo for {aiff}")


def ensure_recorder() -> None:
    src = ROOT / "scripts" / "record_demo.swift"
    if BIN.exists() and BIN.stat().st_mtime >= src.stat().st_mtime:
        return
    BIN.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "swiftc", "-O", str(src), "-o", str(BIN),
        "-framework", "AppKit", "-framework", "WebKit", "-framework", "AVFoundation",
        "-framework", "CoreMedia", "-framework", "CoreGraphics", "-framework", "QuartzCore",
    ], check=True, cwd=ROOT)


def build_project(num: int, record: bool = True) -> dict:
    tag = f"project{num}"
    work = WORK / tag
    slides_dir = work / "slides"
    audio_dir = work / "audio"
    slides_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    if num == 1:
        slides = {
            "p1_intro.html": p1_intro_slide(),
            "p1_security.html": p1_security_slide(),
        }
        scenes_raw = project1_scenes()
        label = "PROJECT 1 · SCIFLOW DEMO"
        out_rel = "docs/demo/project1_demo.mp4"
        slides_evidence = []
    else:
        slides = {
            "p2_intro.html": p2_intro_slide(),
            "p2_verification.html": p2_verification_slide(),
            "p2_baseline.html": p2_baseline_slide(),
            "p2_limits.html": p2_limits_slide(),
        }
        scenes_raw = project2_scenes()
        label = "PROJECT 2 · SCIFLOW DEMO"
        out_rel = "docs/demo/project2_demo.mp4"
        slides_evidence = []

    for name, content in slides.items():
        (slides_dir / name).write_text(content, encoding="utf-8")

    build_scenes = []
    manifest_scenes = []
    for i, sc in enumerate(scenes_raw):
        sid = sc["id"]
        aiff = audio_dir / f"{i+1:02d}_{sid}.aiff"
        wav = aiff.with_suffix(".copy.aiff")
        # synthesize narration (slightly slower for clarity)
        subprocess.run(["say", "-v", "Samantha", "-r", "176", "-o", str(aiff), sc["narration"]], check=True)
        ndur = audio_duration(aiff)
        acts = sc.get("actions", [])
        last_action = max([a[0] for a in acts], default=0.0)
        dur = max(sc["duration_min"], ndur + 1.4, last_action + 3.2)
        # round to 0.5s and add a little breathing room at scene end
        dur = round(dur + 0.5, 1)
        scene = {
            "id": sid,
            "duration": dur,
            "caption": sc["caption"],
            "wait_for": sc.get("wait_for", ""),
            "settle": sc.get("settle", 0.5),
            "audio": str(aiff),
            "actions": [{"at": at, "js": js} for at, js in acts],
        }
        if sc["kind"] == "slide":
            scene["kind"] = "file"
            scene["path"] = str((slides_dir / sc["slide"]).resolve())
        else:
            scene["kind"] = "url"
            scene["url"] = sc["url"]
        if sc.get("frame_path"):
            scene["frame_path"] = str((ROOT / sc["frame_path"]).resolve())
            scene["frame_offset"] = sc.get("frame_offset", 2.0)
        build_scenes.append(scene)
        manifest_scenes.append({
            "id": sid,
            "title": sc["caption"].split(" · ")[0],
            "caption": sc["caption"],
            "narration": sc["narration"],
            "narration_seconds": round(ndur, 2),
            "planned_duration": dur,
            "kind": sc["kind"],
            "source": sc.get("slide") or sc.get("url"),
            "frame": sc.get("frame_path"),
            "actions": len(acts),
        })

    storyboard = {
        "label": label,
        "output": str((ROOT / out_rel).resolve()),
        "temp_dir": str(work.resolve()),
        "timeline_path": str((work / "timeline.json").resolve()),
        "scenes": build_scenes,
    }
    sb_path = work / "storyboard.json"
    sb_path.write_text(json.dumps(storyboard, indent=2, ensure_ascii=False), encoding="utf-8")
    total_planned = sum(s["duration"] for s in build_scenes)
    print(f"[{tag}] planned {len(build_scenes)} scenes ~{total_planned:.1f}s (plus page-load gaps)")
    if not record:
        return {"project": num, "storyboard": str(sb_path), "planned_duration": total_planned, "scenes": manifest_scenes}

    ensure_recorder()
    out_path = ROOT / out_rel
    if out_path.exists():
        out_path.unlink()
    log_path = work / "recorder.log"
    with open(log_path, "w", encoding="utf-8") as fh:
        proc = subprocess.run([str(BIN), str(sb_path)], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT)
    tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
    print("\n".join(tail))
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError(f"recorder failed for {tag} (exit {proc.returncode}); see {log_path}")

    timeline = json.loads((work / "timeline.json").read_text(encoding="utf-8"))
    # merge actual timing into manifest scenes
    by_id = {t["id"]: t for t in timeline["scenes"]}
    for ms in manifest_scenes:
        t = by_id.get(ms["id"], {})
        ms["start"] = round(t.get("start", 0.0), 2)
        ms["end"] = round(t.get("end", 0.0), 2)
        ms["actual_duration"] = round(ms["end"] - ms["start"], 2) if "end" in t else None

    data = out_path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    dur = float(timeline.get("duration", total_planned))
    manifest = {
        "project": num,
        "recorded_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "RECORDED_LOCAL",
        "recorder": "scripts/record_demo.swift (real WebKit/WKWebView snapshots + AVAssetWriter + AVFoundation mux, caption overlay, macOS `say` TTS narration)",
        "engine": "WebKit WKWebView (macOS), 1280x720 content 1280x648 + 72px caption band, 10 fps, H.264 video + AAC narration",
        "source_script": "scripts/build_demo_videos.py",
        "video": {
            "path": out_rel,
            "bytes": len(data),
            "sha256": sha,
            "duration_seconds": round(dur, 2),
            "width": 1280,
            "height": 720,
            "fps": 10,
            "frames_appended": timeline.get("frames_appended"),
        },
        "audio": {
            "voice": "Samantha (macOS TTS)",
            "rate_wpm": 176,
            "language": "en_US",
            "note": "Synthetic voice narration generated locally; not a human recording. Captions + on-screen evidence are the primary record.",
        },
        "not_recorded": [
            "No screen/window capture API was used; frames are WKWebView snapshots of real running pages inside a real NSWindow.",
            "No network resources are fetched by the video pipeline; all pages are localhost / local files.",
            "No remote upload or sharing was performed.",
        ],
        "scenes": manifest_scenes,
        "timeline_path": "docs/demo/recording_manifest.json",
        "recorder_log_tail": tail,
    }
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", choices=["1", "2", "all"], default="all")
    ap.add_argument("--no-record", action="store_true")
    args = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifests = []
    if args.project in ("1", "all"):
        manifests.append(build_project(1, record=not args.no_record))
    if args.project in ("2", "all"):
        manifests.append(build_project(2, record=not args.no_record))
    if not args.no_record:
        manifest_path = OUT_DIR / "recording_manifest.json"
        by_project = {}
        if manifest_path.exists():
            try:
                old = json.loads(manifest_path.read_text(encoding="utf-8"))
                for v in old.get("videos", []):
                    if isinstance(v, dict) and v.get("project") in (1, 2):
                        by_project[v["project"]] = v
            except Exception:
                pass
        for m in manifests:
            by_project[m["project"]] = m
        combined = {
            "status": "RECORDED_LOCAL",
            "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_script": "scripts/build_demo_videos.py",
            "videos": [by_project[k] for k in sorted(by_project)],
        }
        manifest_path.write_text(json.dumps(combined, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
