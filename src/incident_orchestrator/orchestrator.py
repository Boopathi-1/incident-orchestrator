"""Async state-machine orchestrator with checkpointing, SSE event bus, and HITL gating."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, AsyncIterator
import uuid

from .agents import AgentSuite
from .config import Settings
from .llm_client import GeminiOrchestratorLLM
from .models import (
    AgentStep,
    ApprovalRequest,
    IncidentCreate,
    IncidentRecord,
    IncidentStatus,
)
from .storage import IncidentStore
from .telemetry_store import SCENARIOS
from .tools import ToolRegistry


class OrchestratorEngine:
    """Drives stateful multi-agent e-commerce customer support triage with HITL safety."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = IncidentStore(settings.database_path)
        self.tools = ToolRegistry()
        self.llm = GeminiOrchestratorLLM(settings)
        self.agents = AgentSuite(self.tools, self.llm)
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)

    def create_incident(self, payload: IncidentCreate) -> IncidentRecord:
        scenario = next((s for s in SCENARIOS if s.scenario_id == payload.scenario_id), None)
        title = scenario.title if scenario else payload.title
        service = scenario.service if scenario else payload.service
        symptom = scenario.symptom if scenario else payload.symptom

        record = IncidentRecord(
            incident_id=f"TKT-{uuid.uuid4().hex[:6].upper()}",
            title=title,
            service=service,
            severity=payload.severity,
            symptom=symptom,
            scenario_id=payload.scenario_id,
            status=IncidentStatus.OPEN,
            llm_mode_used=payload.mode or self.settings.orchestrator_mode,
        )
        self.store.save(record, checkpoint_step=0)
        return record

    async def subscribe(self, incident_id: str) -> AsyncIterator[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers[incident_id].append(queue)
        try:
            current = self.store.get(incident_id)
            if current is not None:
                yield {"event": "snapshot", "data": current.model_dump()}
            while True:
                item = await queue.get()
                yield item
                if item.get("event") == "done":
                    break
        finally:
            if queue in self._subscribers[incident_id]:
                self._subscribers[incident_id].remove(queue)

    async def _emit(self, incident_id: str, event: str, data: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(incident_id, [])):
            await queue.put({"event": event, "data": data})

    async def run_triage(self, incident_id: str) -> IncidentRecord:
        """Execute multi-agent support orchestration up to the Support Supervisor gate."""
        record = self.store.get(incident_id)
        if record is None:
            raise KeyError(f"Ticket {incident_id} not found")

        if record.status in {IncidentStatus.AWAITING_APPROVAL, IncidentStatus.RESOLVED}:
            return record

        record.status = IncidentStatus.TRIAGING
        record.steps = []
        self.store.save(record)
        await self._emit(incident_id, "status", {"status": record.status.value})

        completed_phases: list[str] = []
        order_findings: dict[str, Any] = {}
        policy_findings: dict[str, Any] = {}

        try:
            budget = self.settings.max_orchestration_steps
            while len(record.steps) < budget:
                decision, sup_step = await asyncio.to_thread(
                    self.agents.run_supervisor, record, completed_phases
                )
                record.steps.append(sup_step)
                self.store.save(record, checkpoint_step=sup_step.step_index)
                await self._emit(incident_id, "step", sup_step.model_dump())

                if decision.next_agent == "COMPLETE":
                    break
                elif decision.next_agent == "OrderLogisticsAgent":
                    order_findings, step = await asyncio.to_thread(
                        self.agents.run_order_logistics_agent, record
                    )
                    completed_phases.append("order_logistics")
                elif decision.next_agent == "PolicyEligibilityAgent":
                    policy_findings, step = await asyncio.to_thread(
                        self.agents.run_policy_agent, record, order_findings
                    )
                    completed_phases.append("policy_eligibility")
                elif decision.next_agent == "ResolutionDraftAgent":
                    action, step = await asyncio.to_thread(
                        self.agents.run_resolution_agent, record, order_findings, policy_findings
                    )
                    record.proposed_remediation = action
                    completed_phases.append("resolution_plan")
                elif decision.next_agent == "VerifierGateAgent":
                    if record.proposed_remediation is None:
                        raise RuntimeError("VerifierGate reached without drafted resolution")
                    report, step = await asyncio.to_thread(
                        self.agents.run_verifier_gate,
                        record,
                        order_findings,
                        policy_findings,
                        record.proposed_remediation,
                    )
                    record.root_cause_report = report
                    completed_phases.append("verification")
                else:
                    raise RuntimeError(f"Unknown agent route: {decision.next_agent}")

                record.steps.append(step)
                self.store.save(record, checkpoint_step=step.step_index)
                await self._emit(incident_id, "step", step.model_dump())

                if "verification" in completed_phases:
                    break

            record.status = IncidentStatus.AWAITING_APPROVAL
            self.store.save(record, checkpoint_step=len(record.steps))
            await self._emit(incident_id, "status", {"status": record.status.value})
            await self._emit(incident_id, "done", record.model_dump())
            return record
        except Exception as exc:
            record.status = IncidentStatus.FAILED
            record.error = str(exc)
            self.store.save(record, checkpoint_step=len(record.steps))
            await self._emit(incident_id, "error", {"error": str(exc)})
            return record

    async def process_approval(
        self, incident_id: str, approval: ApprovalRequest
    ) -> IncidentRecord:
        """Resume orchestration from HITL gate: execute refund/replacement or decline safely."""
        record = self.store.get(incident_id)
        if record is None:
            raise KeyError(f"Ticket {incident_id} not found")
        if record.status != IncidentStatus.AWAITING_APPROVAL or record.proposed_remediation is None:
            raise ValueError(f"Ticket {incident_id} is not awaiting approval (status={record.status.value})")

        action = record.proposed_remediation
        action.approved = approval.approved
        action.approved_by = approval.operator

        if not approval.approved:
            record.status = IncidentStatus.REJECTED
            step = AgentStep(
                step_index=len(record.steps) + 1,
                agent_name="SupportLeadGate",
                phase="approval_rejected",
                summary=f"Resolution declined by {approval.operator}",
                reasoning=approval.comment or "Support lead chose manual follow-up.",
                llm_provider="human",
            )
            record.steps.append(step)
            self.store.save(record, checkpoint_step=step.step_index)
            await self._emit(incident_id, "step", step.model_dump())
            await self._emit(incident_id, "done", record.model_dump())
            return record

        record.status = IncidentStatus.REMEDIATING
        self.store.save(record)
        result = self.tools.execute_remediation(
            action_id=action.action_id,
            service=action.service,
            action_type=action.action_type,
            approved=True,
        )
        action.execution_result = result
        record.status = IncidentStatus.RESOLVED
        step = AgentStep(
            step_index=len(record.steps) + 1,
            agent_name="FulfillmentExecutor",
            phase="remediation_executed",
            summary=f"Approved by {approval.operator}; action committed & customer reply dispatched",
            reasoning=approval.comment or result["post_check"],
            findings=result,
            llm_provider="deterministic-executor",
        )
        record.steps.append(step)
        self.store.save(record, checkpoint_step=step.step_index)
        await self._emit(incident_id, "step", step.model_dump())
        await self._emit(incident_id, "done", record.model_dump())
        return record
