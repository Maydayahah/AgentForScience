/* SciFlow UI: generic artifact-driven renderer; no query-specific chart logic. */
const $ = (id) => document.getElementById(id);
let sessionId = null;
let lastRunId = null;
let lastVizId = null;
let pollTimer = null;
let historyIndex = new Map();

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...opts });
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail || detail; } catch {}
    throw new Error(`${r.status}: ${detail}`);
  }
  return r.json();
}

async function init() {
  try {
    const h = await api('/health');
    const llm = h.settings.llm_configured ? 'LLM ready' : 'LLM credentials missing (BLOCKED)';
    $('health').textContent = `${llm} · sandbox: ${h.settings.sandbox_mode} · data: ${h.datasets.ecnu ? 'ECNU ✓' : 'ECNU ✗'} / ${h.datasets.sciscinet ? 'SciSciNet ✓' : 'SciSciNet ✗'}`;
    $('mode-badge').textContent = h.settings.llm_configured ? 'Real LLM active' : 'LLM BLOCKED';
  } catch (e) { $('health').textContent = 'Backend unreachable: ' + e.message; }
  await loadHistory();
}

async function newSession() {
  const s = await api('/sessions', { method: 'POST' });
  sessionId = s.session_id;
  lastRunId = null; lastVizId = null;
  $('history').value = '';
  $('run-id').textContent = '';
  $('viz-meta').textContent = 'No artifact yet';
  $('viz-open').hidden = true;
  $('viz-frame').innerHTML = '<div class="empty">Run a question to render a verified visualization artifact in an isolated sandboxed iframe.</div>';
  $('followup-box').hidden = true;
  $('events').innerHTML = '<div class="empty">No events</div>';
  $('artifacts').innerHTML = '<div class="empty">No artifacts</div>';
  $('report').textContent = 'No report';
  $('run-state').textContent = `session ${sessionId.slice(0, 8)}`;
}

async function loadHistory() {
  const sel = $('history');
  try {
    const data = await api('/sessions');
    const pairs = [];
    for (const s of (data.sessions || []).slice().reverse()) {
      for (const rid of (s.run_ids || []).slice().reverse()) pairs.push({ session_id: s.session_id, run_id: rid });
    }
    const states = await Promise.all(pairs.map(async p => {
      try { return { ...p, state: await api(`/runs/${p.run_id}`) }; } catch { return null; }
    }));
    const rows = states.filter(Boolean);
    historyIndex = new Map(rows.map(r => [r.run_id, r]));
    sel.innerHTML = '<option value="">New / blank view</option>' + rows.map(r => {
      const v = (r.state.visualization_artifact_ids || []).length;
      const q = (r.state.request || '').slice(0, 52);
      return `<option value="${esc(r.run_id)}">${esc(r.state.status)} · ${esc(r.run_id.slice(0, 8))} · ${v} viz · ${esc(q)}</option>`;
    }).join('');
    // Default to the most recent PASS run with a verified visualization, then any completed viz run.
    const withViz = rows.filter(r => r.state.status !== 'RUNNING' && (r.state.visualization_artifact_ids || []).length > 0);
    const best = withViz.find(r => r.state.status === 'PASS') || withViz[0]
      || rows.find(r => r.state.status !== 'RUNNING');
    if (best) {
      sel.value = best.run_id;
      await selectRun(best.run_id);
    } else {
      await newSession();
    }
  } catch (e) {
    sel.innerHTML = '<option value="">Saved runs unavailable</option>';
    await newSession();
  }
}

async function selectRun(runId) {
  const entry = historyIndex.get(runId);
  sessionId = entry ? entry.session_id : sessionId;
  lastRunId = runId;
  lastVizId = null;
  $('run-id').textContent = `run ${runId}`;
  await pollRun(runId);
}

function setTab(name) {
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === name));
  ['events', 'artifacts', 'report'].forEach(n => { $(`tab-${n}`).hidden = n !== name; });
}

function renderEvents(events) {
  const el = $('events');
  if (!events.length) { el.innerHTML = '<div class="empty">No events</div>'; return; }
  el.innerHTML = events.map(e => `<div class="ev">
    <span>${e.timestamp_utc ? e.timestamp_utc.slice(11, 23) : ''}</span>
    <span>${esc(e.actor || '')}</span>
    <span>${esc(e.action || '')}</span>
    <span class="st st-${esc(e.status || '')}">${esc(e.status || '')}</span>
    <span>${esc(e.event_type || '')}${e.error_code ? ' · ' + esc(e.error_code) : ''}</span>
  </div>`).join('');
}

function renderArtifacts(artifacts) {
  const el = $('artifacts');
  if (!artifacts.length) { el.innerHTML = '<div class="empty">No artifacts</div>'; return; }
  el.innerHTML = artifacts.map(a => `<div class="art">
    <a href="/artifacts/${encodeURIComponent(a.artifact_id)}" target="_blank" rel="noopener">${esc(a.artifact_id.slice(0, 8))}</a>
    · ${esc(a.kind)} · ${esc(a.content_type)} · ${a.size_bytes}B · sha256:${esc(a.sha256.slice(0, 12))}
    ${a.metadata && a.metadata.title ? ' · ' + esc(a.metadata.title) : ''}
  </div>`).join('');
}

function esc(s) { return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

function showVisualization(artifactId, meta) {
  if (!artifactId) return;
  lastVizId = artifactId;
  $('viz-meta').textContent = meta || `artifact ${artifactId.slice(0, 8)}`;
  $('viz-open').href = `/artifacts/${encodeURIComponent(artifactId)}`;
  $('viz-open').hidden = false;
  $('viz-frame').innerHTML = `<iframe title="SciFlow visualization" sandbox="allow-scripts" referrerpolicy="no-referrer" src="/artifacts/${encodeURIComponent(artifactId)}"></iframe>`;
}

async function pollRun(runId) {
  clearInterval(pollTimer);
  const refresh = async () => {
    try {
      const [state, ev, arts] = await Promise.all([
        api(`/runs/${runId}`),
        api(`/runs/${runId}/events`),
        api(`/runs/${runId}/artifacts`),
      ]);
      renderEvents(ev.events);
      renderArtifacts(arts.artifacts);
      $('report').textContent = state.report || '';
      $('run-state').textContent = `run ${runId.slice(0, 8)} · ${state.status}`;
      if (state.visualization_artifact_ids && state.visualization_artifact_ids.length) {
        const vid = state.visualization_artifact_ids.at(-1);
        const evalNote = state.evaluator?.decision ? ` · evaluator: ${state.evaluator.decision}` : '';
        showVisualization(vid, `artifact ${vid.slice(0, 8)} · ${state.status}${evalNote}`);
      }
      if (state.status !== 'RUNNING') {
        clearInterval(pollTimer);
        if (state.error_code === 'BLOCKED_LLM_CREDENTIALS') {
          $('report').textContent = 'BLOCKED_LLM_CREDENTIALS: configure SCIFLOW_LLM_API_KEY in .env and restart backend. No simulated LLM result is shown.';
        }
        $('followup-box').hidden = !lastVizId;
      }
    } catch (e) { $('run-state').textContent = 'poll error: ' + e.message; clearInterval(pollTimer); }
  };
  await refresh();
  pollTimer = setInterval(refresh, 900);
}

async function submitRun(question, isFollowup = false) {
  if (!question.trim()) return;
  $('run-state').textContent = 'submitting…';
  try {
    const body = { request: question.trim(), dataset_scope: $('dataset').value };
    if (isFollowup && lastRunId) {
      body.parent_run_id = lastRunId;
      if (lastVizId) body.prior_artifact_ids = [lastVizId];
    }
    const created = await api(`/sessions/${sessionId}/runs`, { method: 'POST', body: JSON.stringify(body) });
    lastRunId = created.run_id;
    $('run-id').textContent = `run ${created.run_id}`;
    await pollRun(created.run_id);
  } catch (e) {
    $('run-state').textContent = 'error: ' + e.message;
  }
}

$('submit').onclick = () => submitRun($('question').value, false);
$('submit-followup').onclick = () => submitRun($('followup').value, true);
$('new-session').onclick = newSession;
$('history').onchange = () => { const id = $('history').value; if (id) selectRun(id); };
$('viz-reload').onclick = () => loadHistory();
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && !document.querySelector('#viz-frame iframe')) loadHistory();
});
document.querySelectorAll('.chip').forEach(c => c.onclick = () => { $('question').value = c.dataset.q; });
document.querySelectorAll('.tab').forEach(t => t.onclick = () => setTab(t.dataset.tab));
init();
