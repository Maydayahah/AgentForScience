"""Minimal FastAPI backend exposing the generic SciFlow harness.

No query-specific or chart-specific business paths: every run goes through Harness.run().
"""

from __future__ import annotations

import json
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
from core.observability.events import EventLogger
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
    app.state.cancel_flags: dict[str, threading.Event] = {}
    app.state.lock = threading.Lock()
    app.state.executor = executor

    def default_factory() -> Harness:
        return Harness(settings=settings, provider=provider or get_provider(settings))

    app.state.harness_factory = harness_factory or default_factory

    def _load_persisted_runs() -> None:
        runs_dir = settings.runtime_root / "artifacts"
        if not runs_dir.exists():
            return
        for p in runs_dir.glob("*/state.json"):
            try:
                state = RunState.model_validate_json(p.read_text(encoding="utf-8"))
                app.state.runs[state.run_id] = state
                app.state.sessions.setdefault(state.session_id, {"session_id": state.session_id, "run_ids": []})
                if state.run_id not in app.state.sessions[state.session_id]["run_ids"]:
                    app.state.sessions[state.session_id]["run_ids"].append(state.run_id)
            except Exception:  # noqa: BLE001 - skip corrupt state files
                continue

    _load_persisted_runs()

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
            app.state.sessions[sid] = {"session_id": sid, "run_ids": []}
        logger.emit(run_id=sid, stage_id="P03", event_type="session.created", actor="api", action="create_session", status="PASS")
        return CreateSessionResponse(session_id=sid)

    @app.get("/sessions")
    def list_sessions() -> dict[str, Any]:
        with app.state.lock:
            return {"sessions": list(app.state.sessions.values())}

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
            app.state.sessions[session_id]["run_ids"].append(run_id)
            app.state.cancel_flags[run_id] = threading.Event()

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

    @app.get("/artifacts/{artifact_id}")
    def get_artifact(artifact_id: str) -> Response:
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
