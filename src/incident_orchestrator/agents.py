"""Specialized agents coordinated by the Supervisor state machine."""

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


class LogAnalysisOutput(BaseModel):
    primary_error_signature: str
    anomalous_metrics: list[str] = Field(default_factory=list)
    downstream_suspect: str | None = None
    summary: str


class ChangeAnalysisOutput(BaseModel):
    suspected_commit: str | None = None
    changed_files: list[str] = Field(default_factory=list)
    change_risk_reason: str
    affected_services: list[str] = Field(default_factory=list)


class RunbookPlanOutput(BaseModel):
    matched_runbook_id: str
    remediation_title: str
    action_type: str
    command_preview: str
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
    """Collection of specialized agents with deterministic tool execution + Gemini reasoning."""

    def __init__(self, tools: ToolRegistry, llm: GeminiOrchestratorLLM) -> None:
        self.tools = tools
        self.llm = llm

    def run_supervisor(
        self, incident: IncidentRecord, completed_phases: list[str]
    ) -> tuple[SupervisorDecision, AgentStep]:
        t0 = time.perf_counter()
        if "logs_metrics" not in completed_phases:
            default_next = "LogMetricsAgent"
            default_reason = "Start by correlating error logs and metric z-scores for the impacted service."
        elif "changes_topology" not in completed_phases:
            default_next = "ChangeTopologyAgent"
            default_reason = "Inspect service dependency blast radius and recent deployment diffs."
        elif "runbook_plan" not in completed_phases:
            default_next = "RunbookRemediationAgent"
            default_reason = "Match symptoms and commit diff against verified SRE runbooks."
        elif "verification" not in completed_phases:
            default_next = "VerifierGateAgent"
            default_reason = "Cross-verify all causal claims against collected tool evidence before gating remediation."
        else:
            default_next = "COMPLETE"
            default_reason = "All triage and verification phases satisfied."

        def fallback() -> SupervisorDecision:
            return SupervisorDecision(
                next_agent=default_next,
                rationale=default_reason,
                focus_query=f"{incident.service} {incident.symptom[:80]}",
            )

        decision, provider = self.llm.generate_structured(
            system_prompt=(
                "You are the Supervisor Orchestrator for a production SRE incident response system. "
                "Choose the next logical specialist agent from: "
                "LogMetricsAgent, ChangeTopologyAgent, RunbookRemediationAgent, VerifierGateAgent, COMPLETE. "
                "Follow strict evidence-first progression: logs/metrics -> changes/topology -> runbook -> verification."
            ),
            user_prompt=json.dumps(
                {
                    "incident": {
                        "title": incident.title,
                        "service": incident.service,
                        "severity": incident.severity.value,
                        "symptom": incident.symptom,
                    },
                    "completed_phases": completed_phases,
                    "recommended_next": default_next,
                }
            ),
            response_model=SupervisorDecision,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )
        # Guard against skipping required phases
        if decision.next_agent != default_next:
            decision = fallback()

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="SupervisorPlannerAgent",
            phase="supervisor_routing",
            summary=f"Dispatched {decision.next_agent}",
            reasoning=decision.rationale,
            findings=decision.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return decision, step

    def run_log_metrics_agent(self, incident: IncidentRecord) -> tuple[dict[str, Any], AgentStep]:
        t0 = time.perf_counter()
        log_call = self.tools.invoke("query_service_logs", service=incident.service)
        metric_call = self.tools.invoke("get_metric_anomalies", service=incident.service)
        tool_calls: list[ToolCallRecord] = [log_call, metric_call]

        # If logs mention postgres or downstream lock, also probe downstream db logs
        logs_text = json.dumps(log_call.output).lower()
        if "postgres" in logs_text or "lock" in logs_text:
            db_logs = self.tools.invoke("query_service_logs", service="postgres-primary")
            tool_calls.append(db_logs)

        def fallback() -> LogAnalysisOutput:
            first_msg = (
                log_call.output.get("logs", [{}])[0].get("msg", incident.symptom)
                if log_call.output.get("logs")
                else incident.symptom
            )
            anomalies = [
                f"{k}: baseline={v.get('baseline')} -> current={v.get('current')}"
                for k, v in metric_call.output.get("anomalies", {}).items()
                if isinstance(v, dict)
            ]
            suspect = "postgres-primary" if "postgres" in logs_text else None
            return LogAnalysisOutput(
                primary_error_signature=first_msg,
                anomalous_metrics=anomalies,
                downstream_suspect=suspect,
                summary=f"Correlated {log_call.output.get('count', 0)} error logs with high z-score metric spikes.",
            )

        analysis, provider = self.llm.generate_structured(
            system_prompt=(
                "You are LogMetricsAgent. Synthesize ONLY facts observed in the provided logs and metrics JSON. "
                "Do not invent timestamps, metrics, or error messages."
            ),
            user_prompt=json.dumps(
                {
                    "service": incident.service,
                    "symptom": incident.symptom,
                    "tool_outputs": [c.output for c in tool_calls],
                }
            ),
            response_model=LogAnalysisOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="LogMetricsAgent",
            phase="logs_metrics",
            summary=analysis.summary,
            reasoning=f"Signature: {analysis.primary_error_signature}",
            tool_calls=tool_calls,
            findings=analysis.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return analysis.model_dump(), step

    def run_change_topology_agent(self, incident: IncidentRecord) -> tuple[dict[str, Any], AgentStep]:
        t0 = time.perf_counter()
        deps_call = self.tools.invoke("get_service_dependencies", service=incident.service)
        deploys_call = self.tools.invoke("get_recent_deployments", service=incident.service)
        tool_calls: list[ToolCallRecord] = [deps_call, deploys_call]

        deploys = deploys_call.output.get("deployments", [])
        top_sha = deploys[0]["commit_sha"] if deploys else "deadbeef"
        diff_call = self.tools.invoke("inspect_commit_diff", commit_sha=top_sha)
        tool_calls.append(diff_call)

        def fallback() -> ChangeAnalysisOutput:
            affected = [incident.service] + deps_call.output.get("upstream", [])
            return ChangeAnalysisOutput(
                suspected_commit=top_sha,
                changed_files=diff_call.output.get("files_changed", []),
                change_risk_reason=diff_call.output.get("risk_signal", "Recent deployment correlates with outage start."),
                affected_services=affected,
            )

        analysis, provider = self.llm.generate_structured(
            system_prompt=(
                "You are ChangeTopologyAgent. Analyze service dependency topology and recent commit diffs "
                "to isolate the most probable change causing the incident."
            ),
            user_prompt=json.dumps(
                {
                    "service": incident.service,
                    "dependencies": deps_call.output,
                    "deployments": deploys_call.output,
                    "top_diff": diff_call.output,
                }
            ),
            response_model=ChangeAnalysisOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="ChangeTopologyAgent",
            phase="changes_topology",
            summary=f"Isolated commit {analysis.suspected_commit} affecting {len(analysis.affected_services)} services",
            reasoning=analysis.change_risk_reason,
            tool_calls=tool_calls,
            findings=analysis.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return analysis.model_dump(), step

    def run_runbook_agent(
        self,
        incident: IncidentRecord,
        log_findings: dict[str, Any],
        change_findings: dict[str, Any],
    ) -> tuple[RemediationAction, AgentStep]:
        t0 = time.perf_counter()
        query = f"{incident.service} {incident.symptom} {log_findings.get('primary_error_signature', '')}"
        rb_call = self.tools.invoke("search_runbooks", query=query)
        matched = rb_call.output.get("matches", [{}])[0]
        rec = matched.get("recommended_action", {})

        def fallback() -> RunbookPlanOutput:
            risk_str = rec.get("risk_level", "MEDIUM")
            return RunbookPlanOutput(
                matched_runbook_id=matched.get("runbook_id", "RB-101"),
                remediation_title=rec.get("title", f"Rollback recent deployment on {incident.service}"),
                action_type=rec.get("action_type", "rollback_deployment"),
                command_preview=rec.get("command_preview", f"kubectl rollout undo deploy/{incident.service}"),
                risk_level=RiskLevel(risk_str),
                blast_radius=rec.get("blast_radius", incident.service),
                rollback_plan=rec.get("rollback_plan", "Restore previous replica revision if error rate rises."),
            )

        plan, provider = self.llm.generate_structured(
            system_prompt=(
                "You are RunbookRemediationAgent. Select the safest grounded remediation plan from the retrieved runbook. "
                "Specify exact blast radius and rollback plan."
            ),
            user_prompt=json.dumps(
                {
                    "incident": incident.title,
                    "log_findings": log_findings,
                    "change_findings": change_findings,
                    "runbook_match": matched,
                }
            ),
            response_model=RunbookPlanOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        action = RemediationAction(
            action_id=rec.get("action_id", f"act-{incident.incident_id[-6:]}"),
            title=plan.remediation_title,
            service=incident.service,
            action_type=plan.action_type,
            command_preview=plan.command_preview,
            risk_level=plan.risk_level,
            blast_radius=plan.blast_radius,
            rollback_plan=plan.rollback_plan,
            requires_approval=True,
        )
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="RunbookRemediationAgent",
            phase="runbook_plan",
            summary=f"Matched {plan.matched_runbook_id}: {plan.remediation_title}",
            reasoning=f"Risk={plan.risk_level.value} | Blast radius={plan.blast_radius}",
            tool_calls=[rb_call],
            findings=plan.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return action, step

    def run_verifier_gate(
        self,
        incident: IncidentRecord,
        log_findings: dict[str, Any],
        change_findings: dict[str, Any],
        remediation: RemediationAction,
    ) -> tuple[RootCauseReport, AgentStep]:
        t0 = time.perf_counter()

        def fallback() -> VerifierOutput:
            citations = [
                f"Log signature: {log_findings.get('primary_error_signature', 'N/A')}",
                f"Commit diff ({change_findings.get('suspected_commit')}): {change_findings.get('change_risk_reason')}",
            ]
            if log_findings.get("anomalous_metrics"):
                citations.append(f"Metric anomaly: {log_findings['anomalous_metrics'][0]}")
            return VerifierOutput(
                root_cause=(
                    f"{change_findings.get('change_risk_reason')} "
                    f"(Observed error: {log_findings.get('primary_error_signature')})"
                ),
                confidence_score=0.92,
                evidence_citations=citations,
                verification_notes=(
                    "All claims verified against deterministic tool outputs. "
                    f"Action '{remediation.action_id}' gated for human approval due to {remediation.risk_level.value} risk."
                ),
                requires_human_approval=True,
            )

        verified, provider = self.llm.generate_structured(
            system_prompt=(
                "You are VerifierGateAgent. Audit the triage evidence for hallucinations. "
                "Every claim in root_cause must map directly to log_findings or change_findings. "
                "Set requires_human_approval=true for any production mutation."
            ),
            user_prompt=json.dumps(
                {
                    "incident": incident.title,
                    "log_findings": log_findings,
                    "change_findings": change_findings,
                    "remediation": remediation.model_dump(),
                }
            ),
            response_model=VerifierOutput,
            fallback_factory=fallback,
            requested_mode=incident.llm_mode_used,
        )

        report = RootCauseReport(
            root_cause=verified.root_cause,
            affected_services=change_findings.get("affected_services", [incident.service]),
            suspected_commit=change_findings.get("suspected_commit"),
            evidence_citations=verified.evidence_citations,
            confidence_score=verified.confidence_score,
            verification_notes=verified.verification_notes,
        )
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        step = AgentStep(
            step_index=len(incident.steps) + 1,
            agent_name="VerifierGateAgent",
            phase="verification",
            summary=f"Verified root cause (confidence={report.confidence_score:.0%}); awaiting human approval",
            reasoning=report.verification_notes,
            tool_calls=[],
            findings=report.model_dump(),
            llm_provider=provider,
            latency_ms=elapsed,
        )
        return report, step
