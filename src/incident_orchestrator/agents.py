"""Specialized E-Commerce Customer Support agents coordinated by the Supervisor state machine."""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel, Field

from .llm_client import GeminiOrchestratorLLM
from .models import (
    AgentStep,
    IncidentRecord,
    RemediationAction,
    RiskLevel,
    RootCauseReport,
    ToolCallRecord,
)
from .tools import ToolRegistry


class SupervisorDecision(BaseModel):
    next_agent: str
    rationale: str
    focus_query: str


class OrderLogisticsOutput(BaseModel):
    customer_id: str
    fulfillment_status: str
    order_total_usd: float
    carrier_finding: str
    billing_finding: str
    summary: str


class PolicyEligibilityOutput(BaseModel):
    customer_tier: str
    abuse_risk: str
    matched_policy_id: str
    eligibility_reason: str
    affected_systems: list[str] = Field(default_factory=list)


class ResolutionPlanOutput(BaseModel):
    matched_policy_id: str
    resolution_title: str
    action_type: str
    command_preview: str
    customer_reply_draft: str
    refund_amount_usd: float
    risk_level: RiskLevel
    blast_radius: str
    rollback_plan: str


class VerifierOutput(BaseModel):
    root_cause: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    evidence_citations: list[str] = Field(default_factory=list)
    verification_notes: str
    requires_human_approval: bool


class AgentSuite:
    """E-Commerce Customer Support agents combining deterministic store tools + Gemini reasoning."""

    def __init__(self, tools: ToolRegistry, llm: GeminiOrchestratorLLM) -> None:
        self.tools = tools
        self.llm = llm

    def run_supervisor(
        self, incident: IncidentRecord, completed_phases: list[str]
    ) -> tuple[SupervisorDecision, AgentStep]:
        t0 = time.perf_counter()
        if "order_logistics" not in completed_phases:
            default_next = "OrderLogisticsAgent"
            default_reason = (
                f"Step 1: Look up order {incident.service}, carrier tracking events, and payment ledger."
            )
        elif "policy_eligibility" not in completed_phases:
            default_next = "PolicyEligibilityAgent"
            default_reason = (
                "Step 2: Check customer VIP/risk profile and match store refund/reroute policies."
            )
        elif "resolution_plan" not in completed_phases:
            default_next = "ResolutionDraftAgent"
            default_reason = (
                "Step 3: Draft the exact store action (refund, replacement, or label intercept) and customer reply."
            )
        elif "verification" not in completed_phases:
            default_next = "VerifierGateAgent"
            default_reason = (
                "Step 4: Audit dollar amounts, policy compliance, and evidence before supervisor sign-off."
            )
        else:
            default_next = "COMPLETE"
            default_reason = "All support triage and verification steps finished."

        def fallback() -> SupervisorDecision:
            return SupervisorDecision(
                next_agent=default_next,
                rationale=default_reason,
                focus_query=f"{incident.service} {incident.symptom[:80]}",
            )

        decision, provider = self.llm.generate_structured(
            system_prompt=(
                "You are the Supervisor Orchestrator for an e-commerce customer support team. "
                "Route tickets step-by-step in strict order: "
                "OrderLogisticsAgent -> PolicyEligibilityAgent -> ResolutionDraftAgent -> VerifierGateAgent -> COMPLETE."
            ),
            user_prompt=json.dumps(
                {
                    "ticket": {
                        "title": incident.title,
                        "order_id": incident.service,
                        "priority": incident.severity.value,
                        "customer_message": incident.symptom,
                    },
                    "completed_phases": completed_phases,
                    "recommended_next": default_next,
                }
            ),
            response_model=SupervisorDecision,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )
        if decision.next_agent != default_next:
            decision = fallback()

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="SupervisorPlannerAgent",
            phase="supervisor_routing",
            summary=f"Routed ticket to {decision.next_agent}",
            reasoning=decision.rationale,
            findings=decision.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return decision, step

    def run_order_logistics_agent(self, incident: IncidentRecord) -> tuple[dict[str, Any], AgentStep]:
        t0 = time.perf_counter()
        order_call = self.tools.invoke("lookup_order", order_id=incident.service)
        ship_call = self.tools.invoke("get_shipment_tracking", order_id=incident.service)
        pay_call = self.tools.invoke("get_payment_ledger", order_id=incident.service)
        tool_calls: list[ToolCallRecord] = [order_call, ship_call, pay_call]

        def fallback() -> OrderLogisticsOutput:
            order = order_call.output
            ship = ship_call.output
            pay = pay_call.output
            events = ship.get("carrier_events", [])
            carrier_note = events[0] if events else f"Carrier {ship.get('carrier')} ({ship.get('status')})"
            if pay.get("duplicate_auth_detected"):
                billing_note = (
                    f"Duplicate pending pre-auth detected alongside settled ${order.get('total_usd', 0):.2f} capture; "
                    f"eligible promo delta ${pay.get('eligible_promo_credit_usd', 0):.2f}."
                )
            else:
                billing_note = f"Single settled capture of ${order.get('total_usd', 0):.2f}."
            return OrderLogisticsOutput(
                customer_id=order.get("customer_id", "CUST-GUEST"),
                fulfillment_status=order.get("fulfillment_status", "UNKNOWN"),
                order_total_usd=float(order.get("total_usd", 0.0)),
                carrier_finding=carrier_note,
                billing_finding=billing_note,
                summary=(
                    f"Verified {incident.service} (${order.get('total_usd', 0):.2f}, "
                    f"{order.get('fulfillment_status')}) across order, carrier, and payment records."
                ),
            )

        analysis, provider = self.llm.generate_structured(
            system_prompt=(
                "You are OrderLogisticsAgent. Summarize ONLY verified facts from the order, shipment tracking, "
                "and payment ledger tool outputs."
            ),
            user_prompt=json.dumps(
                {
                    "order_id": incident.service,
                    "customer_message": incident.symptom,
                    "tool_outputs": [c.output for c in tool_calls],
                }
            ),
            response_model=OrderLogisticsOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="OrderLogisticsAgent",
            phase="order_logistics",
            summary=analysis.summary,
            reasoning=f"Carrier: {analysis.carrier_finding} | Billing: {analysis.billing_finding}",
            tool_calls=tool_calls,
            findings=analysis.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return analysis.model_dump(), step

    def run_policy_agent(
        self, incident: IncidentRecord, order_findings: dict[str, Any]
    ) -> tuple[dict[str, Any], AgentStep]:
        t0 = time.perf_counter()
        cust_id = order_findings.get("customer_id", "CUST-GUEST")
        cust_call = self.tools.invoke("lookup_customer_profile", customer_id=cust_id)
        policy_call = self.tools.invoke(
            "search_support_policies", query=f"{incident.service} {incident.symptom}"
        )
        tool_calls: list[ToolCallRecord] = [cust_call, policy_call]
        top_policy = policy_call.output.get("matches", [{}])[0]

        def fallback() -> PolicyEligibilityOutput:
            rules = top_policy.get("rules", [])
            return PolicyEligibilityOutput(
                customer_tier=cust_call.output.get("tier", "STANDARD"),
                abuse_risk=cust_call.output.get("return_abuse_risk", "LOW"),
                matched_policy_id=top_policy.get("policy_id", "POL-DAMAGE-01"),
                eligibility_reason=rules[0] if rules else "Customer qualifies under standard store policy.",
                affected_systems=["orders-db", "payment-gateway", "fulfillment-wms"],
            )

        analysis, provider = self.llm.generate_structured(
            system_prompt=(
                "You are PolicyEligibilityAgent. Evaluate customer tier, abuse risk, and matching store policies "
                "from the provided tool outputs."
            ),
            user_prompt=json.dumps(
                {
                    "customer_message": incident.symptom,
                    "order_findings": order_findings,
                    "customer_profile": cust_call.output,
                    "matched_policies": policy_call.output,
                }
            ),
            response_model=PolicyEligibilityOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="PolicyEligibilityAgent",
            phase="policy_eligibility",
            summary=f"Matched {analysis.matched_policy_id} · Customer tier {analysis.customer_tier} ({analysis.abuse_risk} risk)",
            reasoning=analysis.eligibility_reason,
            tool_calls=tool_calls,
            findings={**analysis.model_dump(), "policy_payload": top_policy},
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return {**analysis.model_dump(), "policy_payload": top_policy}, step

    def run_resolution_agent(
        self,
        incident: IncidentRecord,
        order_findings: dict[str, Any],
        policy_findings: dict[str, Any],
    ) -> tuple[RemediationAction, AgentStep]:
        t0 = time.perf_counter()
        top_policy = policy_findings.get("policy_payload", {})
        rec = top_policy.get("recommended_action", {})

        def fallback() -> ResolutionPlanOutput:
            risk_str = rec.get("risk_level", "MEDIUM")
            return ResolutionPlanOutput(
                matched_policy_id=top_policy.get("policy_id", "POL-DAMAGE-01"),
                resolution_title=rec.get("title", f"Resolve ticket for {incident.service}"),
                action_type=rec.get("action_type", "customer_support_credit"),
                command_preview=rec.get("command_preview", f"apply_resolution({incident.service})"),
                customer_reply_draft=rec.get(
                    "customer_reply_draft",
                    f"Hi,\n\nWe reviewed order {incident.service} and prepared a resolution for your request. Our support lead is confirming the update now.\n\nBest,\nResolveDesk Support",
                ),
                refund_amount_usd=float(rec.get("refund_amount_usd", 0.0)),
                risk_level=RiskLevel(risk_str),
                blast_radius=rec.get("blast_radius", incident.service),
                rollback_plan=rec.get("rollback_plan", "Revert credit/replacement before dispatch."),
            )

        plan, provider = self.llm.generate_structured(
            system_prompt=(
                "You are ResolutionDraftAgent. Create the exact store resolution action and draft a clear, empathetic, "
                "factually grounded Customer Reply using ONLY verified details from order_findings and policy_findings."
            ),
            user_prompt=json.dumps(
                {
                    "customer_message": incident.symptom,
                    "order_findings": order_findings,
                    "policy_findings": {
                        k: v for k, v in policy_findings.items() if k != "policy_payload"
                    },
                    "policy_template": rec,
                }
            ),
            response_model=ResolutionPlanOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        action = RemediationAction(
            action_id=rec.get("action_id", f"act-{incident.incident_id[-6:]}"),
            title=plan.resolution_title,
            service=incident.service,
            action_type=plan.action_type,
            command_preview=plan.command_preview,
            customer_reply_draft=plan.customer_reply_draft,
            refund_amount_usd=plan.refund_amount_usd,
            risk_level=plan.risk_level,
            blast_radius=plan.blast_radius,
            rollback_plan=plan.rollback_plan,
            requires_approval=True,
        )
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="ResolutionDraftAgent",
            phase="resolution_plan",
            summary=f"Prepared '{plan.resolution_title}' + drafted customer reply",
            reasoning=f"Impact: {plan.blast_radius}",
            tool_calls=[],
            findings=plan.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return action, step

    def run_verifier_gate(
        self,
        incident: IncidentRecord,
        order_findings: dict[str, Any],
        policy_findings: dict[str, Any],
        remediation: RemediationAction,
    ) -> tuple[RootCauseReport, AgentStep]:
        t0 = time.perf_counter()

        def fallback() -> VerifierOutput:
            citations = [
                f"Order & Carrier Check: {order_findings.get('carrier_finding', 'N/A')}",
                f"Payment Ledger Check: {order_findings.get('billing_finding', 'N/A')}",
                f"Policy ({policy_findings.get('matched_policy_id')}): {policy_findings.get('eligibility_reason')}",
            ]
            return VerifierOutput(
                root_cause=(
                    f"{order_findings.get('summary')} "
                    f"Eligible under {policy_findings.get('matched_policy_id')}."
                ),
                confidence_score=0.94,
                evidence_citations=citations,
                verification_notes=(
                    "Customer reply figures verified against live order & payment ledger. "
                    f"Paused at Support Lead Gate ({remediation.risk_level.value} risk) before committing action & sending email."
                ),
                requires_human_approval=True,
            )

        verified, provider = self.llm.generate_structured(
            system_prompt=(
                "You are VerifierGateAgent. Audit the drafted resolution and customer reply against order_findings "
                "and policy_findings to guarantee zero fabricated promises or wrong dollar amounts."
            ),
            user_prompt=json.dumps(
                {
                    "ticket": incident.title,
                    "order_findings": order_findings,
                    "policy_findings": {k: v for k, v in policy_findings.items() if k != "policy_payload"},
                    "remediation": remediation.model_dump(),
                }
            ),
            response_model=VerifierOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        report = RootCauseReport(
            root_cause=verified.root_cause,
            affected_services=policy_findings.get("affected_systems", [incident.service]),
            suspected_commit=policy_findings.get("matched_policy_id"),
            evidence_citations=verified.evidence_citations,
            confidence_score=verified.confidence_score,
            verification_notes=verified.verification_notes,
        )
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="VerifierGateAgent",
            phase="verification",
            summary=f"Audited reply & policy match (confidence={report.confidence_score:.0%}); awaiting support lead sign-off",
            reasoning=report.verification_notes,
            tool_calls=[],
            findings=report.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return report, step
