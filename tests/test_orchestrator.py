"""Unit & end-to-end tests for ResolveDesk E-Commerce Support Orchestrator."""

from __future__ import annotations

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from incident_orchestrator.api import create_app
from incident_orchestrator.config import Settings
from incident_orchestrator.models import IncidentStatus
from incident_orchestrator.orchestrator import OrchestratorEngine
from incident_orchestrator.tools import ToolRegistry


@pytest.fixture()
def engine(tmp_path: Path) -> OrchestratorEngine:
    db_file = tmp_path / "test_tickets.db"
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


def test_tool_safety_gate_blocks_unapproved_refund() -> None:
    registry = ToolRegistry()
    with pytest.raises(PermissionError, match="Safety Gate Violation"):
        registry.execute_remediation(
            action_id="act-replace-ord8842",
            service="ORD-8842",
            action_type="issue_express_replacement",
            approved=False,
        )


def test_full_support_orchestration_and_supervisor_approval(client: TestClient) -> None:
    create_resp = client.post(
        "/api/incidents",
        json={
            "title": "Damaged headphones on arrival",
            "service": "ORD-8842",
            "severity": "HIGH",
            "symptom": "Headphones arrived with cracked earcup, requesting replacement.",
            "scenario_id": "damaged-electronics",
            "mode": "mock",
        },
    )
    assert create_resp.status_code == 201
    ticket_id = create_resp.json()["incident_id"]

    run_resp = client.post(f"/api/incidents/{ticket_id}/run")
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert body["status"] == IncidentStatus.AWAITING_APPROVAL.value
    assert body["root_cause_report"]["suspected_commit"] == "POL-DAMAGE-01"
    assert body["proposed_remediation"]["action_id"] == "act-replace-ord8842"
    assert "ORD-8842" in body["proposed_remediation"]["customer_reply_draft"]
    assert len(body["steps"]) >= 8

    cp_resp = client.get(f"/api/incidents/{ticket_id}/checkpoints")
    assert cp_resp.status_code == 200
    assert len(cp_resp.json()) >= 9

    approve_resp = client.post(
        f"/api/incidents/{ticket_id}/approve",
        json={"approved": True, "operator": "boopathi", "comment": "Approved replacement"},
    )
    assert approve_resp.status_code == 200
    resolved = approve_resp.json()
    assert resolved["status"] == IncidentStatus.RESOLVED.value
    assert resolved["proposed_remediation"]["execution_result"]["executed"] is True


def test_supervisor_rejection_transitions_to_rejected(client: TestClient) -> None:
    create_resp = client.post(
        "/api/incidents",
        json={
            "title": "Duplicate charge & missing promo",
            "service": "ORD-9104",
            "severity": "URGENT",
            "symptom": "Charged twice and SAVE20 missing.",
            "scenario_id": "duplicate-charge",
            "mode": "mock",
        },
    )
    ticket_id = create_resp.json()["incident_id"]
    client.post(f"/api/incidents/{ticket_id}/run")

    reject_resp = client.post(
        f"/api/incidents/{ticket_id}/approve",
        json={"approved": False, "operator": "boopathi", "comment": "Escalate to billing team"},
    )
    assert reject_resp.status_code == 200
    data = reject_resp.json()
    assert data["status"] == IncidentStatus.REJECTED.value
    assert data["proposed_remediation"]["execution_result"] is None


@pytest.mark.skipif(not os.environ.get("GEMINI_API_KEY"), reason="GEMINI_API_KEY not configured")
def test_live_gemini_support_orchestration_smoke(tmp_path: Path) -> None:
    settings = Settings(
        orchestrator_mode="live",
        database_path=str(tmp_path / "live_tickets.db"),
    )
    engine = OrchestratorEngine(settings)
    client = TestClient(create_app(engine=engine))

    create_resp = client.post(
        "/api/incidents",
        json={
            "title": "Address change before dispatch",
            "service": "ORD-9220",
            "severity": "NORMAL",
            "symptom": "Please change apartment to Apt 12C before shipping.",
            "scenario_id": "address-change-transit",
            "mode": "live",
        },
    )
    assert create_resp.status_code == 201
    ticket_id = create_resp.json()["incident_id"]
    run_resp = client.post(f"/api/incidents/{ticket_id}/run")
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert body["status"] == IncidentStatus.AWAITING_APPROVAL.value
    assert any(s["llm_provider"].startswith("gemini:") for s in body["steps"])
