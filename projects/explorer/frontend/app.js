/* SciFlow conversational visual analytics workspace.
 * Generic, artifact-driven UI: no query-specific or chart-type-specific logic.
 * Security: artifacts are only rendered inside sandboxed iframes (allow-scripts, no same-origin).
 */
const $ = (id) => document.getElementById(id);

const SCOPE_LABELS = {
  ecnu: 'OpenAlex · ECNU subset',
  sciscinet: 'SciSciNet v1',
};

const state = {
  sessionId: null,
  session: null,            // GET /sessions/{id}: {title, run_ids, runs[], visualizations[]}
  sessions: [],
  selectedRunId: null,
  selectedArtifactId: null,
  selectedViz: null,
  followContext: null,      // {runId, artifactIds[], title} - only set by explicit "Continue from this result"
  gallery: [],
  galleryLoaded: false,
  historyFilter: 'all',
  traceTab: 'events',
  traceRunId: null,
  traceCache: new Map(),    // runId -> {events, artifacts} | {error}
  lineageCache: new Map(),  // artifactId -> {loading} | {data} | {error}
  eventsByRun: new Map(),   // runId -> events[] (live progress)
  pollTimers: new Map(),    // runId -> interval id
  trackedRunId: null,       // run submitted by this tab; auto-select its result when finished
  submitting: false,
  expanded: false,
  stageWidth: 0,
};

/* ---------------- utilities ---------------- */
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}
function short(id) { return String(id || '').slice(0, 8); }
function fmtTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso).slice(0, 16);
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}
function fmtClock(iso) { return iso ? String(iso).slice(11, 19) : ''; }
function fmtBytes(n) {
  if (n == null) return '';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}
function statusPill(status, extra) {
  const st = status || 'UNKNOWN';
  return `<span class="status-pill status-${esc(st)}">${esc(st)}${extra ? ' · ' + esc(extra) : ''}</span>`;
}
function glyphFor(title) {
  const t = String(title || '').toLowerCase();
  if (/network|graph|collab|co-author|coauthor|force|bundle/.test(t)) return '◉';
  if (/heat|map|matrix/.test(t)) return '▦';
  return '▥';
}

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...opts });
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail || detail; } catch { /* ignore */ }
    throw new Error(`${r.status}: ${detail}`);
  }
  return r.json();
}

/* ---------------- rich text (escaped first, limited markdown) ---------------- */
function renderRich(md) {
  const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
  const inline = (s) => esc(s)
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>');
  let html = '';
  let inList = false;
  const closeList = () => { if (inList) { html += '</ul>'; inList = false; } };
  for (const raw of lines) {
    const line = raw.replace(/\s+$/, '');
    if (/^```/.test(line)) { closeList(); continue; }
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) {
      closeList();
      const lvl = Math.min(4, h[1].length);
      html += `<h${lvl}>${inline(h[2])}</h${lvl}>`;
      continue;
    }
    const b = line.match(/^\s*[-*+]\s+(.*)$/);
    if (b) {
      if (!inList) { html += '<ul>'; inList = true; }
      html += `<li>${inline(b[1])}</li>`;
      continue;
    }
    const n = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (n) {
      if (!inList) { html += '<ul>'; inList = true; }
      html += `<li>${inline(n[1])}</li>`;
      continue;
    }
    closeList();
    if (!line.trim()) continue;
    html += `<p>${inline(line)}</p>`;
  }
  closeList();
  return html || '<p class="muted">(empty report)</p>';
}

/* ---------------- sessions ---------------- */
function renderSessionSelect() {
  const sel = $('session-select');
  if (!sel) return;
  const current = state.sessionId;
  const opts = state.sessions.map((s) => {
    const title = (s.title || 'New conversation').replace(/\s+/g, ' ').slice(0, 44);
    const n = (s.run_ids || []).length;
    return `<option value="${esc(s.session_id)}">${esc(title)} · ${n} run${n === 1 ? '' : 's'}</option>`;
  });
  if (!opts.length) opts.push('<option value="">No sessions yet</option>');
  sel.innerHTML = opts.join('');
  if (current && state.sessions.some((s) => s.session_id === current)) sel.value = current;
}

async function loadSessions() {
  try {
    const data = await api('/sessions');
    state.sessions = data.sessions || [];
  } catch (e) {
    state.sessions = [];
  }
  renderSessionSelect();
  return state.sessions;
}

async function fetchSession(sid) {
  const detail = await api(`/sessions/${encodeURIComponent(sid)}`);
  state.sessionId = sid;
  state.session = detail;
  detail.runs.forEach((r) => { if (r.status === 'RUNNING') ensurePolling(r.run_id); });
  renderMessages();
  return detail;
}

function currentRun() {
  if (!state.session || !state.selectedRunId) return null;
  return state.session.runs.find((r) => r.run_id === state.selectedRunId) || null;
}

/* ---------------- selection (single selected Run ID drives all panels) ---------------- */
function applySelection(run, viz) {
  state.selectedRunId = run ? run.run_id : null;
  state.selectedViz = viz || null;
  state.selectedArtifactId = viz ? viz.artifact_id : null;
  syncUrl();
  renderMessages();
  renderHeader();
  renderStage();
  renderGallery();
  updateTraceSummary();
  if (state.selectedRunId) loadTrace(state.selectedRunId);
  renderTrace();
  if (state.selectedArtifactId && state.traceTab === 'lineage') ensureLineage(state.selectedArtifactId);
}

function applyVizSelection(viz) {
  if (!viz) { applySelection(null, null); return; }
  const run = (state.session && state.session.runs.find((r) => r.run_id === viz.run_id))
    || (state.session && state.session.runs.find((r) => (r.visualizations || []).some((v) => v.artifact_id === viz.artifact_id)))
    || null;
  applySelection(run || { run_id: viz.run_id, status: viz.run_status || 'UNKNOWN', visualizations: [viz] }, viz);
}

function selectRun(runId, opts = {}) {
  const run = state.session && state.session.runs.find((r) => r.run_id === runId);
  if (!run) return;
  if (run.visualizations && run.visualizations.length && !opts.clearStage) {
    let viz = null;
    if (opts.artifactId) viz = run.visualizations.find((v) => v.artifact_id === opts.artifactId) || null;
    if (!viz) viz = run.visualizations[run.visualizations.length - 1];
    applySelection(run, viz);
  } else {
    applySelection(run, null);
  }
  if (opts.openEvidence) {
    $('evidence-panel').open = true;
    loadTrace(run.run_id);
  }
}

function syncUrl() {
  const p = new URLSearchParams();
  if (state.sessionId) p.set('session', state.sessionId);
  if (state.selectedRunId) p.set('run', state.selectedRunId);
  if (state.selectedArtifactId) p.set('artifact', state.selectedArtifactId);
  try { window.history.replaceState(null, '', p.toString() ? `?${p.toString()}` : window.location.pathname); } catch { /* ignore */ }
  document.body.dataset.sessionId = state.sessionId || '';
  document.body.dataset.runId = state.selectedRunId || '';
  document.body.dataset.artifactId = state.selectedArtifactId || '';
}

/* ---------------- header / stage ---------------- */
function latestRunId() {
  if (!state.session || !state.session.runs.length) return null;
  return state.session.runs[state.session.runs.length - 1].run_id;
}

function renderHeader() {
  const run = currentRun();
  const viz = state.selectedViz;
  const kicker = $('viz-kicker');
  const title = $('viz-title');
  const meta = $('viz-meta');
  const badge = $('viz-status-badge');
  const open = $('viz-open');
  const cont = $('viz-continue');
  if (!run) {
    kicker.textContent = 'Visualization';
    title.textContent = 'No visualization selected';
    meta.textContent = 'Ask a question or pick a saved result below.';
    badge.className = 'status-pill hidden';
    open.hidden = true;
    cont.hidden = true;
    return;
  }
  const isLatest = latestRunId() === run.run_id;
  const prefix = run.status === 'RUNNING' ? 'Live run in progress'
    : (isLatest ? 'Latest result' : 'Saved history result');
  badge.className = `status-pill status-${esc(run.status || 'UNKNOWN')}`;
  badge.textContent = run.status || 'UNKNOWN';
  badge.hidden = false;
  if (viz) {
    kicker.textContent = `${prefix}${isLatest ? '' : ' · not the latest run'}`;
    title.textContent = viz.title || 'Untitled visualization';
    const ev = run.evaluator && run.evaluator.decision ? ` · evaluator ${run.evaluator.decision}` : '';
    const verified = viz.hash_verified === false ? ' · hash FAILED' : ' · hash verified';
    meta.textContent = `run ${run.run_id} · artifact ${viz.artifact_id} · ${fmtTime(viz.created_utc)}${ev}${verified}`;
    title.title = viz.title || '';
    meta.title = meta.textContent;
    open.href = `/artifacts/${encodeURIComponent(viz.artifact_id)}`;
    open.hidden = false;
    cont.hidden = false;
    cont.dataset.run = run.run_id;
    cont.dataset.artifact = viz.artifact_id;
  } else {
    kicker.textContent = run.status === 'RUNNING' ? 'Live run in progress' : prefix;
    if (run.status === 'RUNNING') title.textContent = 'Analysis in progress…';
    else if (run.status === 'PASS') title.textContent = 'Completed without a visualization';
    else title.textContent = `This request ${run.status === 'FAIL' ? 'failed' : run.status === 'BLOCKED' ? 'was blocked' : 'did not complete cleanly'}`;
    meta.textContent = `run ${run.run_id} · ${fmtTime(run.created_utc)} · ${run.dataset_scope || ''}`;
    open.hidden = true;
    cont.hidden = true;
  }
}

function renderStage() {
  const stage = $('viz-frame');
  const run = currentRun();
  const viz = state.selectedViz;
  stage.dataset.artifact = viz ? viz.artifact_id : '';
  stage.dataset.run = run ? run.run_id : '';
  if (!run && !viz) {
    stage.innerHTML = '<div class="empty">Ask a question to generate a verified visualization, or choose one from history.</div>';
    state.stageWidth = stage.clientWidth || 0;
    return;
  }
  if (viz) {
    if (viz.hash_verified === false) {
      stage.innerHTML = `<div class="stage-state"><span class="status-pill status-FAIL">INTEGRITY FAILED</span><h3>Artifact hash verification failed</h3><p>This saved artifact no longer matches its manifest SHA256, so it was not rendered. The rest of the history is unaffected.</p></div>`;
      state.stageWidth = stage.clientWidth || 0;
      return;
    }
    stage.innerHTML = `<iframe id="viz-iframe" title="${esc(viz.title || 'SciFlow visualization')}" sandbox="allow-scripts" referrerpolicy="no-referrer" src="/artifacts/${encodeURIComponent(viz.artifact_id)}?view=fit"></iframe>`;
    state.stageWidth = stage.clientWidth || 0;
    return;
  }
  if (run.status === 'RUNNING') {
    stage.innerHTML = `<div class="stage-state"><span class="status-pill status-RUNNING">RUNNING</span><h3>Analysis in progress</h3><p>No chart has been produced yet for this request. Earlier results remain available in Visualization history below and are not overwritten.</p></div>`;
  } else if (run.status === 'FAIL' || run.status === 'PARTIAL' || run.status === 'BLOCKED') {
    const cls = run.status === 'PARTIAL' ? 'stage-state amber' : 'stage-state';
    const code = run.error_code ? `<span class="err-code">${esc(run.error_code)}</span>` : '';
    stage.innerHTML = `<div class="${cls}">
      <span class="status-pill status-${esc(run.status)}">${esc(run.status)}</span>
      <h3>${run.status === 'FAIL' ? 'This request failed' : run.status === 'BLOCKED' ? 'This request was blocked' : 'This request only partially completed'}</h3>
      ${code}
      <p>${esc((run.error_message || '').slice(0, 400))}</p>
      <p>No visualization artifact was produced for this run. Saved results in the history list below are unchanged and keep their original run status.</p>
    </div>`;
  } else {
    stage.innerHTML = `<div class="stage-state"><span class="status-pill status-${esc(run.status || 'UNKNOWN')}">${esc(run.status || 'UNKNOWN')}</span><h3>No visualization was produced</h3><p>This run completed without a visualization artifact. See the report and evidence below.</p></div>`;
  }
  state.stageWidth = stage.clientWidth || 0;
}

function reloadStage() {
  if (!state.selectedViz) return;
  const stage = $('viz-frame');
  const w = stage.clientWidth || 0;
  renderStage();
  state.stageWidth = w;
}

/* ---------------- chat message stream ---------------- */
function progressHTML(events, run) {
  if (!events || !events.length) {
    return '<div class="progress-line run"><span class="t">now</span><span class="s">RUN</span><span>Starting agent harness…</span></div>';
  }
  const wanted = new Set([
    'run.started', 'plan.created', 'llm.call_started', 'tool.execution_started',
    'tool.execution_finished', 'step.completed', 'step.revise', 'step.failed',
    'step.blocked_by_dependency', 'step.duplicate_failure', 'run.error',
  ]);
  const rows = [];
  for (const e of events) {
    if (!wanted.has(e.event_type)) continue;
    let msg = '';
    let cls = 'run';
    const md = e.metadata || {};
    switch (e.event_type) {
      case 'run.started': msg = `Run started · dataset ${md.dataset_scope || run.dataset_scope || ''}`; break;
      case 'plan.created': msg = `Plan ready · ${md.step_count != null ? md.step_count : (run.plan ? run.plan.steps.length : '?')} steps`; break;
      case 'llm.call_started': msg = `${String(e.actor || 'agent').replace(/_agent$/, '')} reasoning…`; break;
      case 'tool.execution_started': msg = `Running tool ${e.action}`; break;
      case 'tool.execution_finished':
        msg = `${e.action} → ${e.status}${e.error_code ? ' · ' + e.error_code : ''}`;
        cls = e.status === 'PASS' ? 'ok' : 'fail';
        break;
      case 'step.completed': msg = `Step ${e.action} completed`; cls = 'ok'; break;
      case 'step.revise': msg = `Revising step ${e.action} (attempt ${e.attempt || ''})`; cls = 'run'; break;
      case 'step.failed': msg = `Step ${e.action} failed${e.error_code ? ' · ' + e.error_code : ''}`; cls = 'fail'; break;
      case 'step.blocked_by_dependency': msg = `Step ${e.action} blocked (dependency failed)`; cls = 'fail'; break;
      case 'step.duplicate_failure': msg = `Duplicate failed query skipped for ${e.action}`; cls = 'fail'; break;
      case 'run.error': msg = `Run error ${e.error_code || ''}`; cls = 'fail'; break;
      default: msg = `${e.event_type} ${e.action || ''}`;
    }
    rows.push({ ts: e.timestamp_utc, msg, cls });
  }
  const last = rows.slice(-4);
  return last.map((r) => `<div class="progress-line ${r.cls}"><span class="t">${esc(fmtClock(r.ts))}</span><span class="s">${r.cls === 'ok' ? 'OK' : r.cls === 'fail' ? 'ERR' : '···'}</span><span>${esc(r.msg)}</span></div>`).join('');
}

function updateRunningProgress(runId, events) {
  if (!state.session) return;
  const run = state.session.runs.find((r) => r.run_id === runId);
  if (!run) return;
  const cards = document.querySelectorAll(`.msg-agent[data-run="${runId}"] .msg-progress`);
  cards.forEach((el) => { el.innerHTML = progressHTML(events, run); });
}

function msgHTML(run) {
  const isRunning = run.status === 'RUNNING';
  const vizs = run.visualizations || [];
  const latestViz = vizs.length ? vizs[vizs.length - 1] : null;
  const scope = SCOPE_LABELS[run.dataset_scope] || run.dataset_scope || '';
  let body = '';
  if (isRunning) {
    const ev = state.eventsByRun.get(run.run_id) || [];
    body += `<div class="msg-progress" data-progress-run="${esc(run.run_id)}">${progressHTML(ev, run)}</div>`;
  } else {
    if (run.status !== 'PASS' || run.error_code) {
      const cls = run.status === 'PASS' ? 'msg-warn' : 'msg-error';
      const title = run.status === 'FAIL' ? 'Run failed' : run.status === 'BLOCKED' ? 'Run blocked' : 'Partial result';
      body += `<div class="${cls}"><b>${title}${run.error_code ? ' · ' + esc(run.error_code) : ''}</b>${run.error_message ? '<br>' + esc(run.error_message.slice(0, 320)) : ''}</div>`;
    }
    if (run.report) {
      const long = String(run.report).length > 560;
      body += `<div class="msg-report${long ? ' clamped' : ''}" data-report-run="${esc(run.run_id)}">${renderRich(run.report)}</div>`;
      if (long) body += `<div><button class="link-btn" data-action="toggle-report" data-run="${esc(run.run_id)}">Show full conclusion</button></div>`;
    }
    if (vizs.length) {
      body += '<div class="viz-cards">' + vizs.map((v) => {
        const active = v.artifact_id === state.selectedArtifactId ? ' active' : '';
        return `<button class="viz-card${active}" data-action="open-viz" data-run="${esc(run.run_id)}" data-artifact="${esc(v.artifact_id)}" title="Open this saved visualization in the workspace">
          <span class="glyph">${glyphFor(v.title)}</span>
          <span class="info">
            <span class="title">${esc(v.title || 'Untitled visualization')}</span>
            <span class="sub">artifact ${esc(short(v.artifact_id))} · ${esc(fmtTime(v.created_utc))} · ${esc(v.engine || 'html')}${v.hash_verified === false ? ' · hash failed' : ''}</span>
          </span>
          <span class="go">Open →</span>
        </button>`;
      }).join('') + '</div>';
    } else {
      body += `<div class="muted">No visualization artifact was produced for this run.${run.status === 'FAIL' || run.status === 'PARTIAL' || run.status === 'BLOCKED' ? ' Previous results in Visualization history are preserved.' : ''}</div>`;
    }
    if (run.parent_run_id || (run.prior_artifact_ids || []).length) {
      const prior = (run.prior_artifact_ids || []).map(short).join(', ') || 'none';
      body += `<div class="lineage-note">continued from run ${esc(short(run.parent_run_id))} · prior artifact ${esc(prior)}</div>`;
    }
    const actions = [];
    if (latestViz) actions.push(`<button class="link-btn" data-action="continue" data-run="${esc(run.run_id)}" data-artifact="${esc(latestViz.artifact_id)}">Continue from this result</button>`);
    actions.push(`<button class="link-btn" data-action="trace" data-run="${esc(run.run_id)}">View trace &amp; evidence</button>`);
    body += `<div class="msg-actions">${actions.join('')}</div>`;
  }
  const evalNote = !isRunning && run.evaluator && run.evaluator.decision ? ` · evaluator ${run.evaluator.decision}` : '';
  return `<div class="msg msg-agent" data-run="${esc(run.run_id)}">
    <div class="msg-role"><span class="name">SciFlow agent</span></div>
    <div class="msg-card">
      <div class="msg-head">
        <span class="name">Analysis</span>
        ${statusPill(run.status)}
        <span class="msg-runid">run ${esc(short(run.run_id))} · ${esc(fmtTime(run.created_utc))}${esc(evalNote)}</span>
      </div>
      ${body}
    </div>
  </div>`;
}

function welcomeHTML() {
  const examples = [
    'Show annual publication counts for East China Normal University from 2015 to 2022 and let me inspect the count for each year.',
    'Visualize the co-authorship network with a force-directed layout, colored by research field.',
    'Organize the same collaboration relationships into a hierarchical edge-bundled view.',
  ];
  return `<div class="empty-chat">
    <h3>Start a research conversation</h3>
    <p>Ask a question about the selected dataset. The agent plans, queries real data and publishes an interactive, hash-verified visualization — every step stays inspectable.</p>
    <div class="suggestions">${examples.map((q) => `<button class="suggestion" data-action="suggest" data-q="${esc(q)}">${esc(q.length > 62 ? q.slice(0, 59) + '…' : q)}</button>`).join('')}</div>
  </div>`;
}

function renderMessages() {
  const box = $('messages');
  if (!state.session || !state.session.runs || !state.session.runs.length) {
    box.innerHTML = welcomeHTML();
    return;
  }
  const chunks = [];
  for (const run of state.session.runs) {
    const scope = SCOPE_LABELS[run.dataset_scope] || run.dataset_scope || '';
    chunks.push(`<div class="msg msg-user">
      <div class="msg-role">You</div>
      <div class="msg-bubble">${esc(run.request)}</div>
      <div class="msg-meta">${esc(scope)} · ${esc(fmtTime(run.created_utc))} · run ${esc(short(run.run_id))}</div>
    </div>`);
    chunks.push(msgHTML(run));
  }
  box.innerHTML = chunks.join('');
}

function scrollMessagesBottom() {
  const box = $('messages');
  box.scrollTop = box.scrollHeight;
}

function toggleReport(btn) {
  const runId = btn.dataset.run;
  const el = document.querySelector(`.msg-report[data-report-run="${runId}"]`);
  if (!el) return;
  const clamped = el.classList.toggle('clamped');
  btn.textContent = clamped ? 'Show full conclusion' : 'Show less';
}

/* ---------------- gallery ---------------- */
async function loadGallery() {
  try {
    const data = await api('/visualizations');
    state.gallery = data.visualizations || [];
    state.galleryLoaded = true;
  } catch (e) {
    state.galleryLoaded = false;
  }
  renderGallery();
  updateHistoryCount();
}

function galleryItems() {
  const all = state.gallery || [];
  if (state.historyFilter === 'session' && state.sessionId) {
    return all.filter((v) => v.session_id === state.sessionId);
  }
  return all;
}

function renderGallery() {
  const box = $('viz-history');
  if (!box) return;
  const items = galleryItems();
  if (!state.galleryLoaded) { box.innerHTML = '<div class="empty">History unavailable (backend unreachable).</div>'; return; }
  if (!items.length) {
    box.innerHTML = `<div class="empty">${state.historyFilter === 'session' ? 'No visualizations in this conversation yet.' : 'No saved visualizations yet.'}</div>`;
    return;
  }
  box.innerHTML = items.map((v) => {
    const active = v.artifact_id === state.selectedArtifactId ? ' active' : '';
    return `<button class="gallery-card${active}" data-artifact="${esc(v.artifact_id)}" data-run="${esc(v.run_id || '')}" data-session="${esc(v.session_id || '')}" title="Open saved artifact ${esc(v.artifact_id)}">
      <div class="gallery-top">
        <span class="gallery-glyph">${glyphFor(v.title)}</span>
        ${statusPill(v.run_status || 'UNKNOWN')}
      </div>
      <div class="gallery-title">${esc(v.title || 'Untitled visualization')}</div>
      <div class="gallery-q">${esc((v.request || 'No request recorded').replace(/\s+/g, ' ').slice(0, 140))}</div>
      <div class="gallery-meta">run ${esc(short(v.run_id))} · artifact ${esc(short(v.artifact_id))} · ${esc(fmtTime(v.created_utc))}</div>
    </button>`;
  }).join('');
}

function updateHistoryCount() {
  const count = $('history-count');
  const note = $('history-note');
  if (!count) return;
  const inSession = state.sessionId ? state.gallery.filter((v) => v.session_id === state.sessionId).length : 0;
  count.textContent = `${state.gallery.length} saved · ${inSession} in this conversation`;
  if (note) {
    note.textContent = state.historyFilter === 'session'
      ? 'Showing visualizations from the current conversation.'
      : 'Click any item to load its saved interactive artifact (no LLM call).';
  }
}

async function openGalleryItem(artifactId, runId, sessionId) {
  try {
    if (sessionId && sessionId !== state.sessionId) {
      await switchSession(sessionId, { skipAutoSelect: true });
    }
    const viz = (state.session && state.session.visualizations.find((v) => v.artifact_id === artifactId))
      || state.gallery.find((v) => v.artifact_id === artifactId);
    if (!viz) return;
    applyVizSelection(viz);
  } catch (e) {
    setHint(`Could not open saved visualization: ${e.message}`);
  }
}

/* ---------------- trace / evidence ---------------- */
function updateTraceSummary() {
  const el = $('trace-summary');
  if (!el) return;
  const run = currentRun();
  if (!run) { el.textContent = 'No run selected'; return; }
  const viz = state.selectedViz;
  el.textContent = `run ${short(run.run_id)} · ${run.status}${viz ? ` · artifact ${short(viz.artifact_id)}` : ' · no visualization'}`;
}

async function loadTrace(runId) {
  if (!runId) return;
  state.traceRunId = runId;
  try {
    const [ev, arts] = await Promise.all([
      api(`/runs/${encodeURIComponent(runId)}/events`),
      api(`/runs/${encodeURIComponent(runId)}/artifacts`),
    ]);
    state.traceCache.set(runId, { events: ev.events || [], artifacts: arts.artifacts || [] });
    state.eventsByRun.set(runId, ev.events || []);
  } catch (e) {
    state.traceCache.set(runId, { error: e.message, events: [], artifacts: [] });
  }
  if (state.selectedRunId === runId) renderTrace();
}

async function ensureLineage(artifactId) {
  if (!artifactId || state.lineageCache.has(artifactId)) return;
  state.lineageCache.set(artifactId, { loading: true });
  try {
    const data = await api(`/replay/${encodeURIComponent(artifactId)}`);
    state.lineageCache.set(artifactId, { data });
  } catch (e) {
    state.lineageCache.set(artifactId, { error: e.message });
  }
  if (state.selectedArtifactId === artifactId && state.traceTab === 'lineage') renderTrace();
}

function renderEventsTab(trace) {
  if (trace.error) return `<div class="msg-error">Could not load events: ${esc(trace.error)}</div>`;
  const events = trace.events || [];
  if (!events.length) return '<div class="empty small">No events recorded for this run.</div>';
  return `<div class="muted">${events.length} events</div>` + events.map((e) => `<div class="ev">
    <span>${esc(e.timestamp_utc ? e.timestamp_utc.slice(11, 23) : '')}</span>
    <span>${esc(e.actor || '')}</span>
    <span>${esc(e.action || '')}</span>
    <span class="st st-${esc(e.status || '')}">${esc(e.status || '')}</span>
    <span>${esc(e.event_type || '')}${e.error_code ? ' · ' + esc(e.error_code) : ''}</span>
  </div>`).join('');
}

function renderArtifactsTab(trace) {
  if (trace.error) return `<div class="msg-error">Could not load artifacts: ${esc(trace.error)}</div>`;
  const artifacts = trace.artifacts || [];
  if (!artifacts.length) return '<div class="empty small">No artifacts recorded for this run.</div>';
  return artifacts.map((a) => {
    const md = a.metadata || {};
    const title = md.title ? ` · ${esc(md.title)}` : (md.status ? ` · status ${esc(md.status)}` : '');
    const parents = (a.parent_artifact_ids || []).length ? `<br>parents: ${esc(a.parent_artifact_ids.map(short).join(', '))}` : '';
    return `<div class="art">
      <span class="kind">${esc(a.kind || 'artifact')}</span>
      <a href="/artifacts/${encodeURIComponent(a.artifact_id)}" target="_blank" rel="noopener">${esc(a.artifact_id)}</a>
      · ${esc(a.content_type || '')} · ${esc(fmtBytes(a.size_bytes))} · sha256:${esc(String(a.sha256 || '').slice(0, 12))}
      ${a.relative_path ? ` · ${esc(a.relative_path)}` : ''}${title}${parents}
    </div>`;
  }).join('');
}

function renderCodeTab(trace) {
  if (trace.error) return `<div class="msg-error">Could not load generated code: ${esc(trace.error)}</div>`;
  const events = trace.events || [];
  const blocks = [];
  for (const e of events) {
    if (e.event_type !== 'tool.execution_started') continue;
    const ap = (e.metadata || {}).args_preview || {};
    const parts = [];
    if (ap.sql) parts.push(`-- ${e.action} · SQL\n${ap.sql}`);
    if (ap.node_sql) parts.push(`-- ${e.action} · node_sql\n${ap.node_sql}`);
    if (ap.edge_sql) parts.push(`-- ${e.action} · edge_sql\n${ap.edge_sql}`);
    if (ap.hierarchy_sql) parts.push(`-- ${e.action} · hierarchy_sql\n${ap.hierarchy_sql}`);
    if (parts.length) blocks.push({ tool: e.action, code: parts.join('\n\n') });
    if (e.action === 'viz.publish') {
      const spec = {};
      for (const k of ['title', 'engine', 'libs', 'data_artifact_ids', 'required_interactions', 'content_chars', 'content_sha256']) {
        if (ap[k] !== undefined) spec[k] = ap[k];
      }
      blocks.push({
        tool: 'viz.publish · visualization specification',
        code: JSON.stringify(spec, null, 2),
        note: 'The full generated HTML document is stored as the hash-verified visualization artifact listed in the Artifacts tab; it is not re-embedded here.',
      });
    }
  }
  const run = currentRun();
  if (run && run.plan && Array.isArray(run.plan.steps)) {
    const planText = run.plan.steps.map((s) => `[${s.step_id}] (${s.capability}) ${s.instructions}`).join('\n');
    if (planText) blocks.unshift({ tool: 'agent plan instructions', code: planText });
  }
  for (const a of (trace.artifacts || [])) {
    const md = a.metadata || {};
    if (a.kind === 'visualization' && md.explanation) {
      blocks.push({ tool: 'visualization agent explanation', code: String(md.explanation) });
      break;
    }
  }
  if (!blocks.length) return '<div class="empty small">No generated SQL, tool arguments or plan instructions were captured for this run.</div>';
  return blocks.map((b) => `<div class="code-block">
    <div class="tool">${esc(b.tool)}</div>
    <pre class="snippet">${esc(b.code)}</pre>
    ${b.note ? `<div class="note">${esc(b.note)}</div>` : ''}
  </div>`).join('');
}

function renderReportTab(trace) {
  const run = currentRun();
  if (!run) return '<div class="empty small">No run selected.</div>';
  const rep = run.report || '';
  if (!rep) return '<div class="empty small">No report recorded for this run.</div>';
  return `<pre class="report-pre">${esc(rep)}</pre>`;
}

function renderLineageTab() {
  const run = currentRun();
  const aid = state.selectedArtifactId;
  let html = '';
  if (run) {
    const parent = run.parent_run_id ? `parent run ${esc(run.parent_run_id)}` : 'no parent run (independent request)';
    const prior = (run.prior_artifact_ids || []).map(short).join(', ') || 'none';
    html += `<div class="lineage-head"><span class="note">${parent} · prior artifacts: ${esc(prior)}</span></div>`;
  }
  if (!aid) return html + '<div class="empty small">This run produced no visualization artifact to trace.</div>';
  const entry = state.lineageCache.get(aid);
  if (!entry || entry.loading) return html + '<div class="empty small">Loading saved artifact lineage…</div>';
  if (entry.error) {
    ensureLineage(aid);
    if (!state.lineageCache.get(aid) || state.lineageCache.get(aid).loading) return html + '<div class="empty small">Loading saved artifact lineage…</div>';
    return html + `<div class="msg-error">Could not replay artifact: ${esc(entry.error)}</div>`;
  }
  const data = entry.data || {};
  const ok = data.hash_chain_ok === true;
  html += `<div class="lineage-head">
    <span class="${ok ? 'ok-text' : 'fail-text'}">${ok ? 'Hash chain verified' : 'Hash chain FAILED'}</span>
    <span class="note">replay = saved-artifact inspection, LLM rerun: ${data.llm_rerun === true ? 'yes' : 'no'}</span>
  </div>`;
  const entries = data.lineage || [];
  html += '<ul class="lineage-chain">' + entries.map((x) => {
    const md = x.metadata || {};
    return `<li>${x.hash_verified ? '✓' : '✗'} [${esc(x.kind)}] ${esc(x.artifact_id)}${md.title ? ' · ' + esc(md.title) : ''}${x.kind === 'graph_data' ? ` · nodes ${md.node_count ?? '?'} / edges ${md.edge_count ?? '?'}` : ''}</li>`;
  }).join('') + '</ul>';
  return html;
}

function renderTrace() {
  const body = $('trace-body');
  if (!body) return;
  document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === state.traceTab));
  const runId = state.selectedRunId;
  if (!runId) {
    body.innerHTML = '<div class="empty small">Select a run to inspect its evidence.</div>';
    return;
  }
  const trace = state.traceCache.get(runId);
  if (state.traceTab === 'lineage') {
    if (state.selectedArtifactId) ensureLineage(state.selectedArtifactId);
    body.innerHTML = renderLineageTab();
    return;
  }
  if (!trace) {
    body.innerHTML = '<div class="empty small">Loading evidence for this run…</div>';
    return;
  }
  if (state.traceTab === 'events') body.innerHTML = renderEventsTab(trace);
  else if (state.traceTab === 'artifacts') body.innerHTML = renderArtifactsTab(trace);
  else if (state.traceTab === 'code') body.innerHTML = renderCodeTab(trace);
  else if (state.traceTab === 'report') body.innerHTML = renderReportTab(trace);
  else body.innerHTML = '';
}

/* ---------------- live polling ---------------- */
function stopPolling(runId) {
  const t = state.pollTimers.get(runId);
  if (t) clearInterval(t);
  state.pollTimers.delete(runId);
}
function clearAllPolling() {
  for (const t of state.pollTimers.values()) clearInterval(t);
  state.pollTimers.clear();
}

function ensurePolling(runId) {
  if (!runId || state.pollTimers.has(runId)) return;
  const tick = async () => {
    let st;
    let ev;
    try {
      const [s, e] = await Promise.all([
        api(`/runs/${encodeURIComponent(runId)}`),
        api(`/runs/${encodeURIComponent(runId)}/events`),
      ]);
      st = s;
      ev = e.events || [];
    } catch {
      stopPolling(runId);
      return;
    }
    state.eventsByRun.set(runId, ev);
    const cached = state.traceCache.get(runId);
    if (cached) state.traceCache.set(runId, { ...cached, events: ev });
    const run = state.session && state.session.runs.find((r) => r.run_id === runId);
    if (st.status === 'RUNNING') {
      updateRunningProgress(runId, ev);
      if (!run) stopPolling(runId);
      return;
    }
    stopPolling(runId);
    if (state.sessionId) {
      state.lastFinishedAt = state.lastFinishedAt || {};
      if (!state.lastFinishedAt[runId]) {
        state.lastFinishedAt[runId] = true;
        await finishRunRefresh(runId);
      }
    }
  };
  state.pollTimers.set(runId, setInterval(tick, 850));
  tick();
}

async function finishRunRefresh(runId) {
  try {
    await fetchSession(state.sessionId);
  } catch { /* ignore */ }
  await loadGallery();
  loadSessions();
  const run = state.session && state.session.runs.find((r) => r.run_id === runId);
  if (state.trackedRunId === runId) {
    state.trackedRunId = null;
    if (run) {
      selectRun(runId);
      loadTrace(runId);
      scrollMessagesBottom();
    }
    return;
  }
  if (state.selectedRunId === runId) {
    if (run) selectRun(runId);
    return;
  }
  // Keep the user's current browsing context; just refresh its header/evidence/status.
  const cur = currentRun();
  if (cur) {
    const viz = state.selectedArtifactId
      ? ((state.session.visualizations || []).find((v) => v.artifact_id === state.selectedArtifactId)
        || (cur.visualizations || []).find((v) => v.artifact_id === state.selectedArtifactId)
        || state.gallery.find((v) => v.artifact_id === state.selectedArtifactId))
      : null;
    if (viz) applyVizSelection(viz);
    else applySelection(cur, null);
    loadTrace(cur.run_id);
  }
}

/* ---------------- follow context (explicit only) ---------------- */
function updateContinueChip() {
  const chip = $('continue-chip');
  const hint = $('composer-hint');
  const ctx = state.followContext;
  if (!ctx) {
    chip.hidden = true;
    chip.innerHTML = '';
    if (hint) hint.textContent = 'New independent request · Enter to send, Shift+Enter for a new line';
    return;
  }
  chip.hidden = false;
  chip.innerHTML = `<span class="txt">Continuing from run ${esc(short(ctx.runId))} · ${esc((ctx.title || 'result').slice(0, 70))}</span>
    <button id="clear-continue" title="Stop continuing from this result" aria-label="Stop continuing from this result">×</button>`;
  if (hint) hint.textContent = 'Follow-up mode: next message records parent_run_id and prior_artifact_ids from this result.';
}

function setFollowContext(runId, artifactIds, title) {
  if (!state.session || !state.session.runs.some((r) => r.run_id === runId)) return;
  state.followContext = { sessionId: state.sessionId, runId, artifactIds: (artifactIds || []).slice(), title: title || 'saved result' };
  updateContinueChip();
  const input = $('composer-input');
  if (input) input.focus();
}

function clearFollowContext() {
  state.followContext = null;
  updateContinueChip();
}

function setHint(text) {
  const hint = $('composer-hint');
  if (hint) hint.textContent = text;
}

/* ---------------- composer / run submission ---------------- */
function autoResize() {
  const input = $('composer-input');
  input.style.height = 'auto';
  input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
}

async function sendMessage() {
  const input = $('composer-input');
  const text = input.value.trim();
  if (!text || state.submitting) return;
  if (!state.sessionId) await newSession();
  if (!state.sessionId) return;
  const body = { request: text, dataset_scope: $('dataset').value || 'ecnu' };
  const ctx = state.followContext;
  if (ctx) {
    body.parent_run_id = ctx.runId;
    body.prior_artifact_ids = ctx.artifactIds.slice();
  }
  const targetSession = ctx && ctx.sessionId ? ctx.sessionId : state.sessionId;
  state.submitting = true;
  $('composer-send').disabled = true;
  setHint('Submitting request…');
  try {
    const created = await api(`/sessions/${encodeURIComponent(targetSession)}/runs`, { method: 'POST', body: JSON.stringify(body) });
    input.value = '';
    autoResize();
    if (ctx) clearFollowContext();
    if (targetSession !== state.sessionId) await switchSession(targetSession, { skipAutoSelect: true });
    state.trackedRunId = created.run_id;
    await fetchSession(state.sessionId);
    loadSessions(); // keep the conversation switcher title/run count in sync with the new run
    const run = state.session.runs.find((r) => r.run_id === created.run_id);
    if (run) {
      applySelection(run, null); // new run starts without a chart; never show an older chart as this run's result
      loadTrace(run.run_id);
      ensurePolling(created.run_id);
      scrollMessagesBottom();
    }
    updateContinueChip();
  } catch (e) {
    setHint(`Request failed: ${e.message}`);
  } finally {
    state.submitting = false;
    $('composer-send').disabled = false;
  }
}

/* ---------------- session lifecycle ---------------- */
async function newSession() {
  try {
    state.followContext = null;
    updateContinueChip();
    const s = await api('/sessions', { method: 'POST' });
    await loadSessions();
    await switchSession(s.session_id);
    return s.session_id;
  } catch (e) {
    setHint(`Could not create session: ${e.message}`);
    return null;
  }
}

async function switchSession(sid, opts = {}) {
  clearAllPolling();
  state.trackedRunId = null;
  state.lastFinishedAt = {};
  state.traceCache = new Map();
  state.traceRunId = null;
  const detail = await fetchSession(sid);
  renderSessionSelect();
  if (detail.runs.length) {
    const last = detail.runs[detail.runs.length - 1];
    if (last.dataset_scope) $('dataset').value = last.dataset_scope;
  }
  await loadGallery();
  if (opts.skipAutoSelect) return detail;
  if (opts.runId) {
    const r = detail.runs.find((x) => x.run_id === opts.runId);
    if (r) {
      if (r.visualizations && r.visualizations.length) {
        let viz = opts.artifactId ? r.visualizations.find((v) => v.artifact_id === opts.artifactId) : null;
        if (!viz) viz = r.visualizations[r.visualizations.length - 1];
        applySelection(r, viz);
      } else {
        applySelection(r, null);
      }
      scrollMessagesBottom();
      return detail;
    }
  }
  if (opts.artifactId) {
    const viz = (detail.visualizations || []).find((v) => v.artifact_id === opts.artifactId);
    if (viz) { applyVizSelection(viz); scrollMessagesBottom(); return detail; }
  }
  if (detail.visualizations && detail.visualizations.length) {
    applyVizSelection(detail.visualizations[0]);
  } else if (detail.runs.length) {
    applySelection(detail.runs[detail.runs.length - 1], null);
  } else {
    applySelection(null, null);
  }
  scrollMessagesBottom();
  return detail;
}

async function refreshFromServer() {
  try {
    await loadSessions();
    if (state.sessionId && state.sessions.some((s) => s.session_id === state.sessionId)) {
      await fetchSession(state.sessionId);
      await loadGallery();
      const cur = currentRun();
      if (cur) {
        if (state.selectedArtifactId) {
          const viz = (state.session.visualizations || []).find((v) => v.artifact_id === state.selectedArtifactId)
            || state.gallery.find((v) => v.artifact_id === state.selectedArtifactId);
          if (viz) applyVizSelection(viz); else applySelection(cur, null);
        } else {
          applySelection(cur, null);
        }
      }
      if (state.selectedArtifactId && !document.querySelector('#viz-frame iframe')) reloadStage();
    }
  } catch { /* ignore transient refresh errors */ }
}

/* ---------------- events binding ---------------- */
function bindEvents() {
  $('composer-send').addEventListener('click', sendMessage);
  $('composer-input').addEventListener('input', autoResize);
  $('composer-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      sendMessage();
    }
  });
  $('continue-chip').addEventListener('click', (e) => {
    if (e.target && e.target.id === 'clear-continue') clearFollowContext();
  });
  $('new-session').addEventListener('click', () => newSession());
  $('reload-sessions').addEventListener('click', async () => {
    await loadSessions();
    if (state.sessionId) await refreshFromServer();
    setHint('Saved conversations and visualizations reloaded.');
  });
  $('session-select').addEventListener('change', async (e) => {
    const sid = e.target.value;
    if (sid && sid !== state.sessionId) {
      try { await switchSession(sid); } catch (err) { setHint(`Could not load conversation: ${err.message}`); }
    }
  });
  $('dataset').addEventListener('change', () => { /* selection used at next submit */ });

  $('messages').addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    const action = el.dataset.action;
    if (action === 'suggest') {
      const input = $('composer-input');
      input.value = el.dataset.q || '';
      autoResize();
      input.focus();
    } else if (action === 'open-viz') {
      const run = state.session && state.session.runs.find((r) => r.run_id === el.dataset.run);
      const viz = run && (run.visualizations || []).find((v) => v.artifact_id === el.dataset.artifact);
      if (viz) { applySelection(run, viz); loadTrace(run.run_id); }
    } else if (action === 'continue') {
      const run = state.session && state.session.runs.find((r) => r.run_id === el.dataset.run);
      const viz = run && (run.visualizations || []).find((v) => v.artifact_id === el.dataset.artifact);
      if (run && viz) {
        applySelection(run, viz);
        setFollowContext(run.run_id, [viz.artifact_id], viz.title);
      }
    } else if (action === 'trace') {
      selectRun(el.dataset.run, { openEvidence: true });
    } else if (action === 'toggle-report') {
      toggleReport(el);
    }
  });

  $('viz-history').addEventListener('click', (e) => {
    const card = e.target.closest('.gallery-card');
    if (!card) return;
    openGalleryItem(card.dataset.artifact, card.dataset.run, card.dataset.session);
  });
  $('history-filter').addEventListener('change', (e) => {
    state.historyFilter = e.target.value;
    renderGallery();
    updateHistoryCount();
  });

  $('viz-reload').addEventListener('click', () => reloadStage());
  $('viz-expand').addEventListener('click', () => {
    state.expanded = !state.expanded;
    $('workspace').classList.toggle('expanded', state.expanded);
    $('viz-expand').textContent = state.expanded ? 'Exit expand' : 'Expand';
    $('viz-expand').setAttribute('aria-pressed', String(state.expanded));
    setTimeout(() => { if (state.selectedViz) reloadStage(); }, 60);
  });
  $('viz-continue').addEventListener('click', () => {
    if (!state.selectedRunId || !state.selectedViz) return;
    setFollowContext(state.selectedRunId, [state.selectedViz.artifact_id], state.selectedViz.title);
  });

  $('evidence-panel').addEventListener('toggle', () => {
    if ($('evidence-panel').open) {
      if (state.selectedRunId) loadTrace(state.selectedRunId);
      renderTrace();
    }
  });
  document.querySelectorAll('.tab').forEach((t) => t.addEventListener('click', () => {
    state.traceTab = t.dataset.tab;
    renderTrace();
    if (state.traceTab === 'lineage' && state.selectedArtifactId) ensureLineage(state.selectedArtifactId);
  }));

  // Container resize: re-render the saved artifact at the new width when the change is substantial.
  let resizeTimer = null;
  if (typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(() => {
      const w = $('viz-frame').clientWidth;
      if (!w || !state.selectedViz || state.selectedViz.hash_verified === false) return;
      const prev = state.stageWidth || 0;
      if (!prev) { state.stageWidth = w; return; }
      if (Math.abs(w - prev) > Math.max(110, prev * 0.16)) {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => reloadStage(), 320);
      }
    });
    ro.observe($('viz-frame'));
  }

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshFromServer();
  });
}

/* ---------------- boot ---------------- */
async function init() {
  bindEvents();
  try {
    const h = await api('/health');
    const llm = h.settings.llm_configured ? 'LLM ready' : 'LLM credentials missing (BLOCKED)';
    $('health').textContent = `${llm} · sandbox ${h.settings.sandbox_mode} · ECNU ${h.datasets.ecnu ? '✓' : '✗'} · SciSciNet ${h.datasets.sciscinet ? '✓' : '✗'}`;
    $('llm-badge').textContent = h.settings.llm_configured ? 'Real LLM active' : 'LLM BLOCKED';
  } catch (e) {
    $('health').textContent = 'Backend unreachable';
    $('llm-badge').textContent = 'Offline';
  }
  await loadSessions();
  const params = new URLSearchParams(window.location.search);
  const wantSession = params.get('session');
  const wantRun = params.get('run');
  const wantArtifact = params.get('artifact');
  try {
    if (wantSession && state.sessions.some((s) => s.session_id === wantSession)) {
      await switchSession(wantSession, { runId: wantRun, artifactId: wantArtifact });
    } else if (state.sessions.length) {
      const withRuns = state.sessions.find((s) => (s.run_ids || []).length);
      await switchSession((withRuns || state.sessions[0]).session_id);
    } else {
      await newSession();
    }
  } catch (e) {
    $('messages').innerHTML = `<div class="msg-error">Could not restore conversations: ${esc(e.message)}</div>`;
  }
}

init();
