import React, { useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, Cpu, Play, ShieldAlert, Terminal, XCircle } from "lucide-react";

interface Scenario {
  scenario_id: string;
  title: string;
  service: string;
  severity: string;
  symptom: string;
  description: string;
}

interface ToolCall {
  tool_name: string;
  arguments: Record<string, unknown>;
  output: Record<string, unknown>;
  duration_ms: number;
  success: boolean;
}

interface AgentStep {
  step_index: number;
  agent_name: string;
  phase: string;
  summary: string;
  reasoning: string;
  tool_calls: ToolCall[];
  llm_provider: string;
  latency_ms: number;
}

interface RemediationAction {
  action_id: string;
  title: string;
  service: string;
  action_type: string;
  command_preview: string;
  risk_level: string;
  blast_radius: string;
  rollback_plan: string;
  approved: boolean | null;
  execution_result?: Record<string, unknown> | null;
}

interface RootCauseReport {
  root_cause: string;
  affected_services: string[];
  suspected_commit?: string;
  evidence_citations: string[];
  confidence_score: number;
  verification_notes: string;
}

interface Incident {
  incident_id: string;
  title: string;
  service: string;
  severity: string;
  symptom: string;
  status: string;
  steps: AgentStep[];
  root_cause_report?: RootCauseReport | null;
  proposed_remediation?: RemediationAction | null;
}

export default function App() {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [active, setActive] = useState<Incident | null>(null);
  const [health, setHealth] = useState<{ gemini_configured: boolean; model: string } | null>(null);
  const [loading, setLoading] = useState(false);

  const refreshList = async () => {
    const res = await fetch("/api/incidents");
    if (res.ok) setIncidents(await res.json());
  };

  useEffect(() => {
    fetch("/api/health").then((r) => r.json()).then(setHealth).catch(() => {});
    fetch("/api/scenarios").then((r) => r.json()).then(setScenarios).catch(() => {});
    refreshList();
  }, []);

  const launchScenario = async (sc: Scenario) => {
    setLoading(true);
    try {
      const createRes = await fetch("/api/incidents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: sc.title,
          service: sc.service,
          severity: sc.severity,
          symptom: sc.symptom,
          scenario_id: sc.scenario_id,
        }),
      });
      const created: Incident = await createRes.json();
      setActive(created);

      const runRes = await fetch(`/api/incidents/${created.incident_id}/run`, { method: "POST" });
      const updated: Incident = await runRes.json();
      setActive(updated);
      await refreshList();
    } finally {
      setLoading(false);
    }
  };

  const handleDecision = async (approved: boolean) => {
    if (!active) return;
    setLoading(true);
    try {
      const res = await fetch(`/api/incidents/${active.incident_id}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          approved,
          operator: "oncall-sre",
          comment: approved ? "Verified evidence and approved remediation." : "Declined via SRE console.",
        }),
      });
      const updated: Incident = await res.json();
      setActive(updated);
      await refreshList();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ maxWidth: 1220, margin: "0 auto", padding: "24px 20px" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24, borderBottom: "1px solid #1e293b", paddingBottom: 16 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <Cpu size={28} color="#38bdf8" />
          <div>
            <h1 style={{ margin: 0, fontSize: 22 }}>IncidentOrchestrator</h1>
            <p style={{ margin: 0, fontSize: 13, color: "#94a3b8" }}>
              Stateful Gemini Multi-Agent Incident Triage &amp; Human-in-the-Loop Runbook Control Plane
            </p>
          </div>
        </div>
        <div style={{ fontSize: 12, padding: "6px 12px", borderRadius: 999, background: "#111827", border: "1px solid #334155" }}>
          {health?.gemini_configured ? `Gemini Live (${health.model})` : "Deterministic Fallback Mode"}
        </div>
      </header>

      <section style={{ marginBottom: 24 }}>
        <h2 style={{ fontSize: 15, color: "#cbd5e1", marginBottom: 10 }}>Trigger Production Scenario</h2>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 14 }}>
          {scenarios.map((sc) => (
            <div key={sc.scenario_id} style={{ background: "#111827", border: "1px solid #1e293b", borderRadius: 12, padding: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                <span style={{ fontSize: 11, fontWeight: 700, color: "#f87171" }}>{sc.severity} · {sc.service}</span>
              </div>
              <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 6 }}>{sc.title}</div>
              <p style={{ fontSize: 12, color: "#94a3b8", margin: "0 0 12px" }}>{sc.description}</p>
              <button
                disabled={loading}
                onClick={() => launchScenario(sc)}
                style={{ display: "inline-flex", alignItems: "center", gap: 6, background: "#0284c7", color: "#fff", border: "none", borderRadius: 8, padding: "8px 14px", cursor: "pointer", fontSize: 13 }}
              >
                <Play size={14} /> Run Multi-Agent Triage
              </button>
            </div>
          ))}
        </div>
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "280px 1fr", gap: 20 }}>
        <aside style={{ background: "#111827", border: "1px solid #1e293b", borderRadius: 12, padding: 14, height: "fit-content" }}>
          <h3 style={{ margin: "0 0 10px", fontSize: 14, color: "#cbd5e1" }}>Recent Incidents</h3>
          {incidents.length === 0 && <p style={{ fontSize: 12, color: "#64748b" }}>No incidents yet.</p>}
          {incidents.map((inc) => (
            <button
              key={inc.incident_id}
              onClick={() => setActive(inc)}
              style={{
                width: "100%",
                textAlign: "left",
                background: active?.incident_id === inc.incident_id ? "#1e293b" : "transparent",
                color: "#e2e8f0",
                border: "1px solid #1e293b",
                borderRadius: 8,
                padding: 10,
                marginBottom: 8,
                cursor: "pointer",
              }}
            >
              <div style={{ fontSize: 11, color: "#38bdf8" }}>{inc.incident_id} · {inc.status}</div>
              <div style={{ fontSize: 12, fontWeight: 600, marginTop: 2 }}>{inc.service}</div>
            </button>
          ))}
        </aside>

        <main>
          {!active ? (
            <div style={{ background: "#111827", border: "1px dashed #334155", borderRadius: 12, padding: 40, textAlign: "center", color: "#64748b" }}>
              Select a production scenario above to watch Supervisor + Specialist Agents diagnose and propose a gated remediation.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div style={{ background: "#111827", border: "1px solid #1e293b", borderRadius: 12, padding: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <h2 style={{ margin: 0, fontSize: 18 }}>{active.title}</h2>
                  <span style={{ fontSize: 12, padding: "4px 10px", borderRadius: 999, background: "#1e293b", color: "#38bdf8" }}>
                    {active.status}
                  </span>
                </div>
                <p style={{ margin: "8px 0 0", fontSize: 13, color: "#94a3b8" }}>{active.symptom}</p>
              </div>

              {active.root_cause_report && (
                <div style={{ background: "#0f172a", border: "1px solid #1d4ed8", borderRadius: 12, padding: 16 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8, color: "#60a5fa", fontWeight: 600 }}>
                    <Activity size={16} /> Verified Root Cause (Confidence: {Math.round(active.root_cause_report.confidence_score * 100)}%)
                  </div>
                  <p style={{ margin: "0 0 10px", fontSize: 13 }}>{active.root_cause_report.root_cause}</p>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: "#cbd5e1" }}>
                    {active.root_cause_report.evidence_citations.map((c, idx) => (
                      <li key={idx}>{c}</li>
                    ))}
                  </ul>
                </div>
              )}

              {active.proposed_remediation && (
                <div style={{ background: "#111827", border: "1px solid #f59e0b", borderRadius: 12, padding: 16 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, color: "#fbbf24", fontWeight: 600, marginBottom: 8 }}>
                    <ShieldAlert size={18} /> HITL Remediation Gate · Risk: {active.proposed_remediation.risk_level}
                  </div>
                  <div style={{ fontSize: 14, fontWeight: 600 }}>{active.proposed_remediation.title}</div>
                  <pre style={{ background: "#020617", padding: 10, borderRadius: 8, fontSize: 12, overflowX: "auto", color: "#a5f3fc" }}>
                    {active.proposed_remediation.command_preview}
                  </pre>
                  <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 12 }}>
                    Blast Radius: {active.proposed_remediation.blast_radius} | Rollback: {active.proposed_remediation.rollback_plan}
                  </div>
                  {active.status === "AWAITING_APPROVAL" ? (
                    <div style={{ display: "flex", gap: 10 }}>
                      <button onClick={() => handleDecision(true)} disabled={loading} style={{ display: "inline-flex", alignItems: "center", gap: 6, background: "#16a34a", color: "#fff", border: "none", borderRadius: 8, padding: "8px 14px", cursor: "pointer" }}>
                        <CheckCircle2 size={15} /> Approve &amp; Execute
                      </button>
                      <button onClick={() => handleDecision(false)} disabled={loading} style={{ display: "inline-flex", alignItems: "center", gap: 6, background: "#dc2626", color: "#fff", border: "none", borderRadius: 8, padding: "8px 14px", cursor: "pointer" }}>
                        <XCircle size={15} /> Reject
                      </button>
                    </div>
                  ) : (
                    <div style={{ fontSize: 12, color: "#4ade80" }}>
                      Decision recorded ({active.status}).
                    </div>
                  )}
                </div>
              )}

              <div style={{ background: "#111827", border: "1px solid #1e293b", borderRadius: 12, padding: 16 }}>
                <h3 style={{ margin: "0 0 12px", fontSize: 14, display: "flex", alignItems: "center", gap: 6 }}>
                  <Terminal size={15} /> Agent Execution Trace ({active.steps.length} checkpointed steps)
                </h3>
                {active.steps.map((s) => (
                  <div key={s.step_index} style={{ borderLeft: "2px solid #334155", paddingLeft: 12, marginBottom: 14 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                      <strong style={{ color: "#38bdf8" }}>#{s.step_index} {s.agent_name}</strong>
                      <span style={{ color: "#64748b" }}>{s.llm_provider} · {s.latency_ms}ms</span>
                    </div>
                    <div style={{ fontSize: 13, marginTop: 2 }}>{s.summary}</div>
                    <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 2 }}>{s.reasoning}</div>
                    {s.tool_calls.length > 0 && (
                      <div style={{ marginTop: 6, display: "flex", flexWrap: "wrap", gap: 6 }}>
                        {s.tool_calls.map((tc, i) => (
                          <span key={i} style={{ fontSize: 11, background: "#0f172a", border: "1px solid #1e293b", borderRadius: 6, padding: "2px 8px", color: "#cbd5e1" }}>
                            {tc.tool_name} ({tc.duration_ms}ms)
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
