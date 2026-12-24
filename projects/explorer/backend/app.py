"""Minimal FastAPI backend exposing the generic SciFlow harness.

No query-specific or chart-specific business paths: every run goes through Harness.run().
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from core.agent.provider import LLMProvider, get_provider
from core.config import Settings, load_settings
from core.harness.engine import Harness
from core.harness.state import RunState, TaskRequest
from core.observability.artifacts import ArtifactStore
from core.observability.events import EventLogger, utc_now
from core.tools.catalog import ToolRunner

ROOT = Path(__file__).resolve().parents[3]
FRONTEND_DIR = ROOT / "projects" / "explorer" / "frontend"


class RunRequest(BaseModel):
    request: str = Field(..., min_length=3, max_length=4000)
    dataset_scope: str = "ecnu"
    parent_run_id: str | None = None
    prior_artifact_ids: list[str] = Field(default_factory=list)


class CreateSessionResponse(BaseModel):
    session_id: str


class RunCreatedResponse(BaseModel):
    run_id: str
    session_id: str
    status: str


def create_app(
    settings: Settings | None = None,
    provider: LLMProvider | None = None,
    harness_factory: Callable[[], Harness] | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    logger = EventLogger(settings.runtime_root / "build-events.jsonl")
    store = ArtifactStore(settings.runtime_root / "artifacts", redactor=logger.redactor)
    executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sciflow-run")
    app = FastAPI(title="SciFlow Explorer", version="0.1.0")
    app.state.settings = settings
    app.state.logger = logger
    app.state.store = store
    app.state.sessions: dict[str, dict[str, Any]] = {}
    app.state.runs: dict[str, RunState] = {}
    app.state.run_created: dict[str, str] = {}
    app.state.cancel_flags: dict[str, threading.Event] = {}
    app.state.lock = threading.Lock()
    app.state.executor = executor
    sessions_dir = settings.runtime_root / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)

    def default_factory() -> Harness:
        return Harness(settings=settings, provider=provider or get_provider(settings))

    app.state.harness_factory = harness_factory or default_factory

    def _session_path(session_id: str) -> Path:
        return sessions_dir / f"{session_id}.json"

    def _persist_session(entry: dict[str, Any]) -> None:
        path = _session_path(entry["session_id"])
        tmp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex[:8])
        try:
            tmp.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()

    def _session_title(entry: dict[str, Any]) -> str:
        title = (entry.get("title") or "").strip()
        if title:
            return title
        for rid in entry.get("run_ids", []):
            state = app.state.runs.get(rid)
            if state and state.request.strip():
                return state.request.strip().replace("\n", " ")[:90]
        return "New session"

    def _load_persisted_runs() -> None:
        request_created: dict[str, str] = {}
        for rec in store.records():
            rel = rec.get("relative_path", "")
            if rec.get("kind") == "request" and rel.endswith("/request.json"):
                request_created.setdefault(rel.split("/")[0], rec.get("created_utc", ""))
        # 1) persisted session index (keeps empty sessions and chronological order across restarts)
        if sessions_dir.exists():
            for p in sorted(sessions_dir.glob("*.json")):
                try:
                    entry = json.loads(p.read_text(encoding="utf-8"))
                    sid = entry.get("session_id")
                    if not sid:
                        continue
                    app.state.sessions[sid] = {
                        "session_id": sid,
                        "created_utc": entry.get("created_utc") or "",
                        "title": entry.get("title") or "",
                        "run_ids": list(entry.get("run_ids") or []),
                    }
                except Exception:  # noqa: BLE001 - skip corrupt session files
                    continue
        # 2) persisted run states under artifacts/<run_id>/state.json
        runs_dir = settings.runtime_root / "artifacts"
        if runs_dir.exists():
            for p in sorted(runs_dir.glob("*/state.json")):
                try:
                    state = RunState.model_validate_json(p.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001 - skip corrupt state files
                    continue
                app.state.runs[state.run_id] = state
                app.state.run_created.setdefault(state.run_id, request_created.get(state.run_id, ""))
                sess = app.state.sessions.setdefault(state.session_id, {
                    "session_id": state.session_id, "created_utc": "", "title": "", "run_ids": [],
                })
                if state.run_id not in sess["run_ids"]:
                    sess["run_ids"].append(state.run_id)
                if not sess.get("title"):
                    sess["title"] = state.request.strip().replace("\n", " ")[:90]
        # 3) migrate legacy sessions (created before session index existed) and backfill timestamps
        for sid, sess in app.state.sessions.items():
            for rid in sess["run_ids"]:
                app.state.run_created.setdefault(rid, request_created.get(rid, ""))
            if not sess.get("created_utc"):
                stamps = [app.state.run_created.get(rid, "") for rid in sess["run_ids"] if app.state.run_created.get(rid)]
                sess["created_utc"] = min(stamps) if stamps else utc_now()
            if not sess.get("title") and sess["run_ids"]:
                first = app.state.runs.get(sess["run_ids"][0])
                if first:
                    sess["title"] = first.request.strip().replace("\n", " ")[:90]
            if not _session_path(sid).exists():
                try:
                    _persist_session(sess)
                except OSError:
                    pass

    _load_persisted_runs()

    def _visualization_item(rec: dict[str, Any], state: RunState | None) -> dict[str, Any]:
        meta = rec.get("metadata") or {}
        rel = rec.get("relative_path", "")
        run_id = state.run_id if state else (rel.split("/")[0] if "/" in rel else None)
        try:
            hash_verified = store.verify(rec["artifact_id"])
        except Exception:  # noqa: BLE001 - missing file or broken manifest record
            hash_verified = False
        return {
            "artifact_id": rec["artifact_id"],
            "title": meta.get("title") or "Untitled visualization",
            "engine": meta.get("engine") or "html_standalone",
            "created_utc": rec.get("created_utc") or "",
            "run_id": run_id,
            "session_id": state.session_id if state else None,
            "request": state.request if state else None,
            "dataset_scope": state.dataset_scope if state else None,
            "run_status": state.status if state else "UNKNOWN",
            "run_parent_run_id": state.parent_run_id if state else None,
            "evaluator_decision": state.evaluator.decision if state and state.evaluator else None,
            "error_code": state.error_code if state else None,
            "artifact_parent_ids": list(rec.get("parent_artifact_ids") or []),
            "size_bytes": rec.get("size_bytes"),
            "sha256": rec.get("sha256"),
            "content_type": rec.get("content_type", "text/html"),
            "hash_verified": hash_verified,
            "metadata": {
                k: meta[k] for k in ("injected_graph_artifact_id", "validated_graph_artifact_id", "embedded_nodes", "embedded_edges", "libs", "required_interactions")
                if k in meta
            },
        }

    def _records_by_id() -> dict[str, dict[str, Any]]:
        return {rec["artifact_id"]: rec for rec in store.records()}

    def _run_summary(state: RunState, by_id: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
        by_id = by_id or _records_by_id()
        data = state.model_dump()
        data["created_utc"] = app.state.run_created.get(state.run_id, "")
        data["visualizations"] = [
            _visualization_item(by_id[aid], state)
            for aid in state.visualization_artifact_ids
            if aid in by_id and by_id[aid].get("kind") == "visualization"
        ]
        return data

    @app.get("/health")
    def health() -> dict[str, Any]:
        summary = settings.redacted_summary()
        datasets = {
            "ecnu": (settings.data_root.parent / "derived" / "ecnu_subset.duckdb").exists(),
            "sciscinet": (settings.data_root.parent / "derived" / "sciscinet_p2_subset.parquet").exists(),
        }
        return {"status": "ok", "service": "sciflow-explorer", "settings": summary, "datasets": datasets}

    @app.get("/catalog")
    def catalog() -> dict[str, Any]:
        runner = ToolRunner(settings, store, logger)
        return {"tools": runner.catalog(), "catalog_version": "1.0"}

    @app.post("/sessions", response_model=CreateSessionResponse)
    def create_session() -> CreateSessionResponse:
        sid = str(uuid.uuid4())
        with app.state.lock:
            entry = {"session_id": sid, "created_utc": utc_now(), "title": "", "run_ids": []}
            app.state.sessions[sid] = entry
            _persist_session(entry)
        logger.emit(run_id=sid, stage_id="P03", event_type="session.created", actor="api", action="create_session", status="PASS")
        return CreateSessionResponse(session_id=sid)

    @app.get("/sessions")
    def list_sessions() -> dict[str, Any]:
        with app.state.lock:
            sessions = [
                {"session_id": s["session_id"], "created_utc": s.get("created_utc", ""),
                 "title": _session_title(s), "run_ids": list(s["run_ids"])}
                for s in app.state.sessions.values()
            ]
        sessions.sort(key=lambda x: x.get("created_utc") or "", reverse=True)
        return {"sessions": sessions, "count": len(sessions)}

    @app.get("/sessions/{session_id}")
    def get_session(session_id: str) -> dict[str, Any]:
        with app.state.lock:
            entry = app.state.sessions.get(session_id)
            if not entry:
                raise HTTPException(status_code=404, detail="unknown session")
            entry = {**entry, "run_ids": list(entry["run_ids"])}
            states = [app.state.runs[rid] for rid in entry["run_ids"] if rid in app.state.runs]
            created = dict(app.state.run_created)
        by_id = _records_by_id()
        runs: list[dict[str, Any]] = []
        for state in states:
            summary = _run_summary(state, by_id)
            summary["created_utc"] = created.get(state.run_id, summary.get("created_utc", ""))
            runs.append(summary)
        order = {rid: i for i, rid in enumerate(entry["run_ids"])}
        runs.sort(key=lambda r: (r.get("created_utc") or "", order.get(r["run_id"], 0)))
        visuals = [v for r in runs for v in r["visualizations"]]
        visuals.sort(key=lambda v: v.get("created_utc") or "", reverse=True)
        return {
            "session_id": session_id,
            "created_utc": entry.get("created_utc", ""),
            "title": _session_title(entry),
            "run_ids": entry["run_ids"],
            "runs": runs,
            "visualizations": visuals,
        }

    @app.get("/visualizations")
    def list_visualizations(session_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        records = store.records()
        with app.state.lock:
            runs = dict(app.state.runs)
        by_art = {aid: st for st in runs.values() for aid in st.visualization_artifact_ids}
        items: list[dict[str, Any]] = []
        for rec in records:
            if rec.get("kind") != "visualization":
                continue
            state = by_art.get(rec["artifact_id"])
            if state is None:
                rid = rec.get("relative_path", "").split("/")[0]
                state = runs.get(rid)
            item = _visualization_item(rec, state)
            if session_id and item.get("session_id") != session_id:
                continue
            items.append(item)
        items.sort(key=lambda x: x.get("created_utc") or "", reverse=True)
        capped = items[: max(1, min(limit, 500))]
        return {"count": len(capped), "total": len(items), "visualizations": capped}

    @app.post("/sessions/{session_id}/runs", response_model=RunCreatedResponse)
    def create_run(session_id: str, body: RunRequest) -> RunCreatedResponse:
        with app.state.lock:
            if session_id not in app.state.sessions:
                raise HTTPException(status_code=404, detail="unknown session")
            if body.parent_run_id and body.parent_run_id not in app.state.runs:
                raise HTTPException(status_code=404, detail="unknown parent_run_id")
        if body.dataset_scope not in {"ecnu", "sciscinet"}:
            raise HTTPException(status_code=400, detail="unknown dataset_scope")
        run_id = str(uuid.uuid4())
        initial = RunState(
            run_id=run_id, session_id=session_id, request=body.request,
            dataset_scope=body.dataset_scope, parent_run_id=body.parent_run_id,
            prior_artifact_ids=body.prior_artifact_ids, status="RUNNING",
        )
        with app.state.lock:
            app.state.runs[run_id] = initial
            entry = app.state.sessions[session_id]
            entry["run_ids"].append(run_id)
            if not entry.get("title"):
                entry["title"] = body.request.strip().replace("\n", " ")[:90]
            app.state.run_created[run_id] = utc_now()
            app.state.cancel_flags[run_id] = threading.Event()
            _persist_session(entry)

        def _worker() -> None:
            try:
                harness = app.state.harness_factory()
                state = harness.run(TaskRequest(
                    session_id=session_id, request=body.request,
                    dataset_scope=body.dataset_scope, parent_run_id=body.parent_run_id,
                    prior_artifact_ids=body.prior_artifact_ids,
                ), stage_id="P03", run_id=run_id)
                with app.state.lock:
                    app.state.runs[run_id] = state
            except Exception as exc:  # noqa: BLE001
                initial.status = "FAIL"
                initial.error_code = type(exc).__name__
                initial.error_message = str(exc)[:300]
                with app.state.lock:
                    app.state.runs[run_id] = initial

        executor.submit(_worker)
        logger.emit(run_id=run_id, stage_id="P03", event_type="run.submitted", actor="api", action="create_run", status="PASS", metadata={"session_id": session_id, "parent_run_id": body.parent_run_id})
        return RunCreatedResponse(run_id=run_id, session_id=session_id, status="RUNNING")

    @app.get("/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        with app.state.lock:
            state = app.state.runs.get(run_id)
        if not state:
            raise HTTPException(status_code=404, detail="unknown run")
        return state.model_dump()

    @app.get("/runs/{run_id}/events")
    def get_run_events(run_id: str) -> dict[str, Any]:
        with app.state.lock:
            if run_id not in app.state.runs:
                raise HTTPException(status_code=404, detail="unknown run")
        events = [e for e in logger.read_events() if e.get("run_id") == run_id]
        return {"run_id": run_id, "count": len(events), "events": events}

    @app.get("/runs/{run_id}/artifacts")
    def get_run_artifacts(run_id: str) -> dict[str, Any]:
        with app.state.lock:
            state = app.state.runs.get(run_id)
        if not state:
            raise HTTPException(status_code=404, detail="unknown run")
        by_id = {r["artifact_id"]: r for r in store.records()}
        return {"run_id": run_id, "artifacts": [by_id[aid] for aid in state.artifact_ids if aid in by_id]}

    # Viewer-only layout shim: the saved artifact bytes are never modified. When an artifact is
    # displayed inside the workspace iframe (?view=fit) this scales oversized content down so
    # titles, axes, labels and network nodes stay visible in the pane. Direct artifact links keep
    # the original document unchanged.
    FIT_VIEW_SHIM = (
        "<script data-sciflow-viewer='fit'>"
        "(function(){"
        "function apply(){"
        "var el=document.getElementById('sciflow-visual')||document.body;"
        "if(!el)return;"
        "el.style.transform='';el.style.transformOrigin='top left';"
        "var de=document.documentElement;"
        "var vw=de.clientWidth,vh=de.clientHeight;"
        "if(!vw||!vh)return;"
        "var sw=Math.max(el.scrollWidth,Math.ceil(el.getBoundingClientRect().width)||0);"
        "var sh=Math.max(el.scrollHeight,Math.ceil(el.getBoundingClientRect().height)||0);"
        "if(!sw||!sh)return;"
        "var s=Math.min(1,vw/sw,vh/sh);"
        "if(s<0.999){"
        "var ox=Math.max(0,(vw-sw*s)/2),oy=Math.max(0,(vh-sh*s)/2);"
        "el.style.transform='translate('+ox.toFixed(1)+'px,'+oy.toFixed(1)+'px) scale('+s.toFixed(4)+')';"
        "}"
        "}"
        "var pending=false;"
        "function schedule(){if(pending)return;pending=true;"
        "requestAnimationFrame(function(){pending=false;apply();});}"
        "window.addEventListener('resize',schedule);"
        "window.addEventListener('load',schedule);"
        "setTimeout(schedule,0);setTimeout(schedule,200);setTimeout(schedule,900);"
        "})();"
        "</script>"
    )

    @app.get("/artifacts/{artifact_id}")
    def get_artifact(artifact_id: str, view: str | None = None) -> Response:
        try:
            rec, path = store.get(artifact_id)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=404, detail="unknown artifact") from exc
        if not path.exists() or not store.verify(artifact_id):
            raise HTTPException(status_code=409, detail="artifact hash mismatch or missing")
        media = rec.get("content_type", "application/octet-stream")
        headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}
        if media == "text/html":
            headers["Content-Security-Policy"] = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none';"
            if view == "fit":
                html = path.read_text(encoding="utf-8", errors="replace")
                if "data-sciflow-viewer='fit'" not in html:
                    if "</body>" in html:
                        html = html.replace("</body>", FIT_VIEW_SHIM + "</body>", 1)
                    else:
                        html = html + FIT_VIEW_SHIM
                return HTMLResponse(html, headers=headers)
        return FileResponse(path, media_type=media, headers=headers)

    @app.post("/runs/{run_id}/cancel")
    def cancel_run(run_id: str) -> dict[str, Any]:
        with app.state.lock:
            flag = app.state.cancel_flags.get(run_id)
            state = app.state.runs.get(run_id)
            if not state:
                raise HTTPException(status_code=404, detail="unknown run")
            if flag:
                flag.set()
        return {"run_id": run_id, "cancel_requested": True, "status": state.status}

    @app.get("/replay/{artifact_id}")
    def replay(artifact_id: str) -> dict[str, Any]:
        from core.harness.replay import replay_artifact
        try:
            return replay_artifact(settings, artifact_id)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=404, detail="unknown artifact") from exc

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        index_file = FRONTEND_DIR / "index.html"
        if not index_file.exists():
            return HTMLResponse("<h1>SciFlow UI not yet installed</h1>", status_code=404)
        return HTMLResponse(index_file.read_text(encoding="utf-8"))

    @app.get("/static/{asset:path}")
    def static_asset(asset: str) -> Response:
        candidate = (FRONTEND_DIR / asset).resolve()
        if candidate != FRONTEND_DIR.resolve() and FRONTEND_DIR.resolve() not in candidate.parents:
            raise HTTPException(status_code=400, detail="invalid asset path")
        if not candidate.exists() or candidate.is_dir():
            raise HTTPException(status_code=404, detail="asset not found")
        return FileResponse(candidate)

    return app


app = create_app()
