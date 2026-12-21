"""Unit & end-to-end tests for IncidentOrchestrator."""

from __future__ import annotations

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from incident_orchestrator.api import create_app
from incident_orchestrator.config import Settings
from incident_orchestrator.models import ApprovalRequest, IncidentCreate, IncidentSeverity, IncidentStatus
from incident_orchestrator.orchestrator import OrchestratorEngine
from incident_orchestrator.tools import ToolRegistry


@pytest.fixture()
def engine(tmp_path: Path) -> OrchestratorEngine:
    db_file = tmp_path / "test_incidents.db"
    settings = Settings(
        orchestrator_mode="mock",
        database_path=str(db_file),
        max_orchestration_steps=10,
    )
    return OrchestratorEngine(settings)


@pytest.fixture()
def client(engine: OrchestratorEngine) -> TestClient:
    app = create_app(engine=engine)
    return TestClient(app)


def test_tool_safety_gate_blocks_unapproved_remediation() -> None:
    registry = ToolRegistry()
    with pytest.raises(PermissionError, match="Safety Gate Violation"):
        registry.execute_remediation(
            action_id="act-1",
            service="checkout-api",
            action_type="rollback_deployment",
            approved=False,
        )


def test_full_orchestration_checkpoints_and_hitl_approval(client: TestClient) -> None:
    create_resp = client.post(
        "/api/incidents",
        json={
            "title": "Checkout 504 storm",
            "service": "checkout-api",
            "severity": "SEV1",
            "symptom": "P99 latency 11.8s on POST /v2/orders",
            "scenario_id": "db-pool-exhaustion",
            "mode": "mock",
        },
    )
    assert create_resp.status_code == 201
    incident_id = create_resp.json()["incident_id"]

    run_resp = client.post(f"/api/incidents/{incident_id}/run")
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert body["status"] == IncidentStatus.AWAITING_APPROVAL.value
    assert body["root_cause_report"] is not None
    assert body["root_cause_report"]["suspected_commit"] == "a91f402"
    assert body["proposed_remediation"]["action_id"] == "act-rollback-checkout"
    assert len(body["steps"]) >= 8

    cp_resp = client.get(f"/api/incidents/{incident_id}/checkpoints")
    assert cp_resp.status_code == 200
    checkpoints = cp_resp.json()
    assert len(checkpoints) >= 9

    approve_resp = client.post(
        f"/api/incidents/{incident_id}/approve",
        json={"approved": True, "operator": "boopathi", "comment": "Approved rollback"},
    )
    assert approve_resp.status_code == 200
    resolved = approve_resp.json()
    assert resolved["status"] == IncidentStatus.RESOLVED.value
    assert resolved["proposed_remediation"]["execution_result"]["executed"] is True


def test_hitl_rejection_transitions_to_rejected(client: TestClient) -> None:
    create_resp = client.post(
        "/api/incidents",
        json={
            "title": "Auth JWKS 500s",
            "service": "auth-gateway",
            "severity": "SEV1",
            "symptom": "KeyError kid_2026_12",
            "scenario_id": "jwks-rotation-500",
            "mode": "mock",
        },
    )
    incident_id = create_resp.json()["incident_id"]
    client.post(f"/api/incidents/{incident_id}/run")

    reject_resp = client.post(
        f"/api/incidents/{incident_id}/approve",
        json={"approved": False, "operator": "boopathi", "comment": "Manual fix preferred"},
    )
    assert reject_resp.status_code == 200
    data = reject_resp.json()
    assert data["status"] == IncidentStatus.REJECTED.value
    assert data["proposed_remediation"]["execution_result"] is None


@pytest.mark.skipif(not os.environ.get("GEMINI_API_KEY"), reason="GEMINI_API_KEY not configured")
def test_live_gemini_orchestration_smoke(tmp_path: Path) -> None:
    settings = Settings(
        orchestrator_mode="live",
        database_path=str(tmp_path / "live_incidents.db"),
    )
    engine = OrchestratorEngine(settings)
    app = create_app(engine=engine)
    client = TestClient(app)

    create_resp = client.post(
        "/api/incidents",
        json={
            "title": "Catalog Redis stampede",
            "service": "catalog-service",
            "severity": "SEV2",
            "symptom": "Redis CPU 99% and OOMKills",
            "scenario_id": "redis-stampede",
            "mode": "live",
        },
    )
    assert create_resp.status_code == 201
    incident_id = create_resp.json()["incident_id"]
    run_resp = client.post(f"/api/incidents/{incident_id}/run")
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert body["status"] == IncidentStatus.AWAITING_APPROVAL.value
    assert any(s["llm_provider"].startswith("gemini:") for s in body["steps"])
