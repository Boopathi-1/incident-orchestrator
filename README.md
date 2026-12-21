# IncidentOrchestrator — Stateful Gemini Multi-Agent Incident Triage & Runbook Engine

A production-oriented **Agentic Orchestration** platform built with **Google Gemini (`google-genai`)**, **FastAPI**, **SQLite checkpointing**, **SSE live streaming**, and a **React + TypeScript** SRE control plane.

When a production incident hits, a **Supervisor Planner** orchestrates four specialized agents across logs, service dependency graphs, recent git commit diffs, and SRE runbooks—persisting immutable checkpoints after every transition and enforcing a **Human-in-the-Loop (HITL)** safety gate before any remediation executes.

## Architecture

```mermaid
flowchart LR
    UI["React + TS SRE Console"] -- "REST + SSE Stream" --> API["FastAPI Orchestrator"]
    API --> SUP["SupervisorPlannerAgent (Gemini)"]
    SUP --> LOG["LogMetricsAgent"]
    SUP --> CHG["ChangeTopologyAgent"]
    SUP --> RB["RunbookRemediationAgent"]
    SUP --> VER["VerifierGateAgent"]
    LOG --> TOOLS["Deterministic Tool Registry"]
    CHG --> TOOLS
    RB --> TOOLS
    VER --> HITL{"Human Approval Gate"}
    HITL -- "Approve" --> EXEC["RemediationExecutor"]
    HITL -- "Reject" --> REJ["REJECTED (No Side Effects)"]
    API --> DB[("SQLite Checkpoints")]
```

## Key Engineering Highlights
- **Agentic Orchestration (AI Engineering):**
  - Structured Gemini JSON outputs (`response_schema` via `google-genai`) across Supervisor + 4 specialist agents.
  - Evidence-first verification (`VerifierGateAgent`) mapping every root-cause claim to tool outputs.
  - Deterministic `mock` / `fallback` mode for offline testing and CI without burning API quota.
- **Software Engineering Depth:**
  - Finite-state machine with step budgets, immutable SQLite execution checkpoints (`GET /api/incidents/{id}/checkpoints`), and replayable audit logs.
  - Server-Sent Events (SSE) real-time execution bus (`GET /api/incidents/{id}/events`).
  - Hard safety boundary in `ToolRegistry.execute_remediation` rejecting any unapproved production mutation.

## Quickstart

### 1. Backend
```bash
pip install -r requirements.txt
# Uses GEMINI_API_KEY from your environment (or .env)
uvicorn incident_orchestrator.api:app --app-dir src --reload --port 8001
```

### 2. Frontend
```bash
cd frontend
npm install
npm run build   # or npm run dev for Vite dev server
```

### 3. Tests
```bash
pytest -v
```
