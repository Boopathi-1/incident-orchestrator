"""FastAPI application exposing incident orchestration, SSE streaming, checkpoints & UI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse

from .config import get_settings
from .models import ApprovalRequest, IncidentCreate
from .orchestrator import OrchestratorEngine
from .telemetry_store import SCENARIOS


def create_app(engine: OrchestratorEngine | None = None) -> FastAPI:
    settings = get_settings()
    orch = engine or OrchestratorEngine(settings)

    app = FastAPI(
        title="IncidentOrchestrator",
        description="Stateful Gemini-powered multi-agent production incident triage & remediation orchestrator",
        version="0.1.0",
    )
    app.state.engine = orch

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "gemini_configured": orch.llm.is_live_available(),
            "model": settings.gemini_model,
            "mode": settings.orchestrator_mode,
        }

    @app.get("/api/scenarios")
    def list_scenarios() -> list[dict[str, Any]]:
        return [s.__dict__ for s in SCENARIOS]

    @app.get("/api/incidents")
    def list_incidents() -> list[dict[str, Any]]:
        return [inc.model_dump() for inc in orch.store.list_all()]

    @app.post("/api/incidents", status_code=201)
    def create_incident(payload: IncidentCreate) -> dict[str, Any]:
        record = orch.create_incident(payload)
        return record.model_dump()

    @app.get("/api/incidents/{incident_id}")
    def get_incident(incident_id: str) -> dict[str, Any]:
        record = orch.store.get(incident_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        return record.model_dump()

    @app.post("/api/incidents/{incident_id}/run")
    async def run_incident(incident_id: str) -> dict[str, Any]:
        try:
            record = await orch.run_triage(incident_id)
            return record.model_dump()
        except KeyError:
            raise HTTPException(status_code=404, detail="Incident not found")

    @app.post("/api/incidents/{incident_id}/approve")
    async def approve_incident(incident_id: str, payload: ApprovalRequest) -> dict[str, Any]:
        try:
            record = await orch.process_approval(incident_id, payload)
            return record.model_dump()
        except KeyError:
            raise HTTPException(status_code=404, detail="Incident not found")
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    @app.get("/api/incidents/{incident_id}/checkpoints")
    def get_checkpoints(incident_id: str) -> list[dict[str, Any]]:
        if orch.store.get(incident_id) is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        return orch.store.get_checkpoints(incident_id)

    @app.get("/api/incidents/{incident_id}/events")
    async def stream_events(incident_id: str) -> EventSourceResponse:
        if orch.store.get(incident_id) is None:
            raise HTTPException(status_code=404, detail="Incident not found")

        async def event_gen():
            async for msg in orch.subscribe(incident_id):
                yield {"event": msg["event"], "data": json.dumps(msg["data"])}

        return EventSourceResponse(event_gen())

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.exists():
        app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            index = frontend_dist / "index.html"
            if index.exists():
                return FileResponse(index)
            raise HTTPException(status_code=404)

    return app


app = create_app()
