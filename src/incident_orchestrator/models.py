"""Typed domain contracts for incidents, agent steps, tool calls, and HITL approvals."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class IncidentSeverity(str, Enum):
    SEV1 = "SEV1"
    SEV2 = "SEV2"
    SEV3 = "SEV3"


class IncidentStatus(str, Enum):
    OPEN = "OPEN"
    TRIAGING = "TRIAGING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    REMEDIATING = "REMEDIATING"
    RESOLVED = "RESOLVED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ToolCallRecord(BaseModel):
    """Audit record for a single deterministic tool invocation."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = 0.0
    success: bool = True
    error: str | None = None
    timestamp: str = Field(default_factory=utc_now_iso)


class AgentStep(BaseModel):
    """One checkpointed step emitted by a specialized agent or the supervisor."""

    step_index: int
    agent_name: str
    phase: str
    summary: str
    reasoning: str
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    findings: dict[str, Any] = Field(default_factory=dict)
    llm_provider: str = "mock"
    latency_ms: float = 0.0
    timestamp: str = Field(default_factory=utc_now_iso)


class RemediationAction(BaseModel):
    """Proposed remediation action subject to Human-in-the-Loop approval."""

    action_id: str
    title: str
    service: str
    action_type: str
    command_preview: str
    risk_level: RiskLevel
    blast_radius: str
    rollback_plan: str
    requires_approval: bool = True
    approved: bool | None = None
    approved_by: str | None = None
    execution_result: dict[str, Any] | None = None


class RootCauseReport(BaseModel):
    """Evidence-grounded root-cause diagnosis produced by the VerifierGate."""

    root_cause: str
    affected_services: list[str] = Field(default_factory=list)
    suspected_commit: str | None = None
    evidence_citations: list[str] = Field(default_factory=list)
    confidence_score: float = Field(ge=0.0, le=1.0)
    verification_notes: str


class IncidentCreate(BaseModel):
    """Payload to open a new production incident."""

    title: str = Field(min_length=4, max_length=200)
    service: str = Field(min_length=2, max_length=80)
    severity: IncidentSeverity = IncidentSeverity.SEV1
    symptom: str = Field(min_length=5)
    scenario_id: str | None = None
    mode: str | None = None


class ApprovalRequest(BaseModel):
    """Human operator approval or rejection decision."""

    approved: bool
    operator: str = "sre-oncall"
    comment: str = ""


class IncidentRecord(BaseModel):
    """Full stateful incident execution record persisted across checkpoints."""

    incident_id: str
    title: str
    service: str
    severity: IncidentSeverity
    symptom: str
    scenario_id: str | None = None
    status: IncidentStatus = IncidentStatus.OPEN
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    steps: list[AgentStep] = Field(default_factory=list)
    root_cause_report: RootCauseReport | None = None
    proposed_remediation: RemediationAction | None = None
    error: str | None = None
    llm_mode_used: str = "auto"
