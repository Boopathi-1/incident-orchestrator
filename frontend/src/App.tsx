import React, { useEffect, useState } from "react";
import {
  Check,
  ChevronDown,
  ChevronRight,
  Headphones,
  Inbox,
  Mail,
  Package,
  Send,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";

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
  findings: Record<string, unknown>;
  llm_provider: string;
  latency_ms: number;
}

interface RemediationAction {
  action_id: string;
  title: string;
  service: string;
  action_type: string;
  command_preview: string;
  customer_reply_draft: string;
  refund_amount_usd: number;
  risk_level: string;
  blast_radius: string;
  rollback_plan: string;
  approved: boolean | null;
}

interface RootCauseReport {
  root_cause: string;
  suspected_commit?: string;
  evidence_citations: string[];
  confidence_score: number;
  verification_notes: string;
}

interface Ticket {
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

function statusPillClass(status: string): string {
  if (status === "RESOLVED") return "pill pill-success";
  if (status === "AWAITING_APPROVAL") return "pill pill-warn";
  if (status === "REJECTED" || status === "FAILED") return "pill pill-danger";
  return "pill pill-info";
}

function friendlyAgentTitle(agentName: string): string {
  switch (agentName) {
    case "SupervisorPlannerAgent":
      return "Triage Coordinator";
    case "OrderLogisticsAgent":
      return "Order, Carrier & Payment Check";
    case "PolicyEligibilityAgent":
      return "Customer Tier & Store Policy Match";
    case "ResolutionDraftAgent":
      return "Action Plan & Customer Reply Draft";
    case "VerifierGateAgent":
      return "Accuracy & Dollar-Amount Audit";
    case "FulfillmentExecutor":
      return "Fulfillment & Email Dispatch";
    default:
      return agentName;
  }
}

export default function App() {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [active, setActive] = useState<Ticket | null>(null);
  const [health, setHealth] = useState<{ gemini_configured: boolean; model: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [customOrderId, setCustomOrderId] = useState("ORD-8842");
  const [customMessage, setCustomMessage] = useState("");
  const [expandedTools, setExpandedTools] = useState<Record<number, boolean>>({});

  const refreshTickets = async () => {
    const res = await fetch("/api/incidents");
    if (res.ok) setTickets(await res.json());
  };

  useEffect(() => {
    fetch("/api/health").then((r) => r.json()).then(setHealth).catch(() => {});
    fetch("/api/scenarios").then((r) => r.json()).then(setScenarios).catch(() => {});
    refreshTickets();
  }, []);

  const createAndRun = async (payload: {
    title: string;
    service: string;
    severity: string;
    symptom: string;
    scenario_id?: string;
  }) => {
    setLoading(true);
    try {
      const createRes = await fetch("/api/incidents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const created: Ticket = await createRes.json();
      setActive(created);
      const runRes = await fetch(`/api/incidents/${created.incident_id}/run`, { method: "POST" });
      const updated: Ticket = await runRes.json();
      setActive(updated);
      await refreshTickets();
    } finally {
      setLoading(false);
    }
  };

  const handleCustomSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!customMessage.trim()) return;
    await createAndRun({
      title: `Customer inquiry for ${customOrderId.trim() || "ORD-CUSTOM"}`,
      service: customOrderId.trim() || "ORD-CUSTOM",
      severity: "HIGH",
      symptom: customMessage.trim(),
    });
    setCustomMessage("");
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
          operator: "support-lead",
          comment: approved
            ? "Approved by Support Lead and customer notification sent."
            : "Declined for manual specialist follow-up.",
        }),
      });
      const updated: Ticket = await res.json();
      setActive(updated);
      await refreshTickets();
    } finally {
      setLoading(false);
    }
  };

  const specialistSteps = (active?.steps ?? []).filter(
    (s) => s.agent_name !== "SupervisorPlannerAgent"
  );

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <header
        style={{
          background: "#ffffff",
          borderBottom: "1px solid #e5e2dc",
          padding: "14px 28px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div
            style={{
              width: 36,
              height: 36,
              borderRadius: 9,
              background: "#eff6ff",
              border: "1px solid #dbeafe",
              display: "grid",
              placeItems: "center",
            }}
          >
            <Headphones size={18} color="#1d4ed8" />
          </div>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, letterSpacing: "-0.01em" }}>
              ResolveDesk
            </div>
            <div style={{ fontSize: 12, color: "#78716c" }}>
              E-Commerce Customer Support · Multi-Agent Orchestration Workbench
            </div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span className="pill pill-neutral">
            <Sparkles size={12} />
            {health?.gemini_configured ? `Gemini Live (${health.model})` : "Local Deterministic Mode"}
          </span>
        </div>
      </header>

      <div
        style={{
          maxWidth: 1360,
          width: "100%",
          margin: "0 auto",
          padding: "22px 24px",
          display: "grid",
          gridTemplateColumns: "310px 1fr 360px",
          gap: 20,
          alignItems: "start",
        }}
      >
        {/* Left column: Sample Customer Cases & Custom Ticket Composer */}
        <aside style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="card" style={{ padding: 16 }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 4 }}>
              Sample Customer Requests
            </div>
            <div style={{ fontSize: 12, color: "#78716c", marginBottom: 12 }}>
              Click any storefront ticket to watch the agents verify order, carrier, payment, and policy.
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {scenarios.map((sc) => (
                <div
                  key={sc.scenario_id}
                  style={{
                    border: "1px solid #e5e2dc",
                    borderRadius: 10,
                    padding: 12,
                    background: "#faf9f7",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                    <span className="mono" style={{ fontSize: 11, fontWeight: 600, color: "#1d4ed8" }}>
                      {sc.service}
                    </span>
                    <span className="pill pill-neutral">{sc.severity}</span>
                  </div>
                  <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>{sc.title}</div>
                  <div style={{ fontSize: 12, color: "#57534e", marginBottom: 10, lineHeight: 1.4 }}>
                    {sc.description}
                  </div>
                  <button
                    className="btn btn-primary"
                    style={{ width: "100%" }}
                    disabled={loading}
                    onClick={() => createAndRun(sc)}
                  >
                    Triage Customer Ticket
                  </button>
                </div>
              ))}
            </div>
          </div>

          <form className="card" style={{ padding: 16 }} onSubmit={handleCustomSubmit}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 10 }}>
              Simulate Custom Customer Ticket
            </div>
            <label style={{ display: "block", fontSize: 12, color: "#57534e", marginBottom: 4 }}>
              Order ID
            </label>
            <input
              className="input mono"
              value={customOrderId}
              onChange={(e) => setCustomOrderId(e.target.value)}
              placeholder="ORD-8842"
              style={{ marginBottom: 10 }}
            />
            <label style={{ display: "block", fontSize: 12, color: "#57534e", marginBottom: 4 }}>
              Customer Message
            </label>
            <textarea
              className="textarea"
              rows={3}
              value={customMessage}
              onChange={(e) => setCustomMessage(e.target.value)}
              placeholder="e.g., My package arrived broken, can I get a refund?"
              style={{ marginBottom: 10, resize: "vertical" }}
            />
            <button className="btn btn-secondary" style={{ width: "100%" }} disabled={loading || !customMessage.trim()}>
              <Send size={13} /> Submit to Agent Team
            </button>
          </form>

          <div className="card" style={{ padding: 16 }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 8, display: "flex", alignItems: "center", gap: 6 }}>
              <Inbox size={14} /> Ticket Queue ({tickets.length})
            </div>
            {tickets.length === 0 ? (
              <div style={{ fontSize: 12, color: "#78716c" }}>No tickets triaged yet.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {tickets.map((t) => (
                  <button
                    key={t.incident_id}
                    onClick={() => setActive(t)}
                    style={{
                      textAlign: "left",
                      padding: "9px 10px",
                      borderRadius: 8,
                      border: `1px solid ${active?.incident_id === t.incident_id ? "#1d4ed8" : "#e5e2dc"}`,
                      background: active?.incident_id === t.incident_id ? "#eff6ff" : "#ffffff",
                      cursor: "pointer",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
                      <span className="mono" style={{ color: "#1d4ed8", fontWeight: 600 }}>
                        {t.incident_id} · {t.service}
                      </span>
                      <span style={{ color: "#57534e" }}>{t.status}</span>
                    </div>
                    <div style={{ fontSize: 12, fontWeight: 600, marginTop: 3, color: "#161615" }}>
                      {t.title}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </aside>

        {/* Center column: Clear, Step-by-Step Agent Investigation */}
        <main style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {!active ? (
            <div className="card" style={{ padding: 48, textAlign: "center" }}>
              <Package size={32} color="#78716c" style={{ marginBottom: 10 }} />
              <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 6 }}>
                Select a customer request to begin
              </div>
              <div style={{ fontSize: 13, color: "#57534e", maxWidth: 420, margin: "0 auto" }}>
                ResolveDesk breaks every customer inquiry into clear, auditable agent steps: Order &amp; Payment lookup, Policy matching, Reply drafting, and Human Supervisor verification.
              </div>
            </div>
          ) : (
            <>
              <div className="card" style={{ padding: 20 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
                  <div>
                    <div className="mono" style={{ fontSize: 11, color: "#78716c", marginBottom: 4 }}>
                      {active.incident_id} · ORDER {active.service}
                    </div>
                    <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>{active.title}</h2>
                  </div>
                  <span className={statusPillClass(active.status)}>{active.status.replace("_", " ")}</span>
                </div>
                <div
                  style={{
                    marginTop: 14,
                    background: "#faf9f7",
                    border: "1px solid #e5e2dc",
                    borderRadius: 10,
                    padding: "12px 14px",
                    fontSize: 13,
                    color: "#161615",
                    lineHeight: 1.5,
                  }}
                >
                  <div style={{ fontSize: 11, fontWeight: 600, color: "#78716c", marginBottom: 4 }}>
                    CUSTOMER MESSAGE
                  </div>
                  “{active.symptom}”
                </div>
              </div>

              <div className="card" style={{ padding: 20 }}>
                <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 14 }}>
                  What the Agent Team Did ({specialistSteps.length} stages completed)
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                  {specialistSteps.map((step, idx) => {
                    const isOpen = !!expandedTools[step.step_index];
                    return (
                      <div
                        key={step.step_index}
                        style={{
                          border: "1px solid #e5e2dc",
                          borderRadius: 10,
                          padding: 14,
                          background: "#ffffff",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                            <span
                              style={{
                                width: 22,
                                height: 22,
                                borderRadius: 999,
                                background: "#eff6ff",
                                color: "#1d4ed8",
                                fontSize: 11,
                                fontWeight: 700,
                                display: "grid",
                                placeItems: "center",
                              }}
                            >
                              {idx + 1}
                            </span>
                            <span style={{ fontWeight: 700, fontSize: 13 }}>
                              {friendlyAgentTitle(step.agent_name)}
                            </span>
                          </div>
                          <span className="mono" style={{ fontSize: 11, color: "#78716c" }}>
                            {step.llm_provider} · {step.latency_ms}ms
                          </span>
                        </div>
                        <div style={{ fontSize: 13, fontWeight: 600, color: "#161615", marginBottom: 4 }}>
                          {step.summary}
                        </div>
                        <div style={{ fontSize: 12, color: "#57534e", lineHeight: 1.45 }}>
                          {step.reasoning}
                        </div>

                        {step.tool_calls.length > 0 && (
                          <div style={{ marginTop: 10 }}>
                            <button
                              type="button"
                              onClick={() =>
                                setExpandedTools((prev) => ({
                                  ...prev,
                                  [step.step_index]: !prev[step.step_index],
                                }))
                              }
                              style={{
                                background: "none",
                                border: "none",
                                padding: 0,
                                color: "#1d4ed8",
                                fontSize: 12,
                                fontWeight: 600,
                                cursor: "pointer",
                                display: "inline-flex",
                                alignItems: "center",
                                gap: 4,
                              }}
                            >
                              {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                              {isOpen ? "Hide" : "Inspect"} {step.tool_calls.length} store tool check(s)
                            </button>
                            {isOpen && (
                              <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 8 }}>
                                {step.tool_calls.map((tc, i) => (
                                  <pre
                                    key={i}
                                    className="mono"
                                    style={{
                                      margin: 0,
                                      padding: 10,
                                      background: "#f7f6f3",
                                      border: "1px solid #e5e2dc",
                                      borderRadius: 8,
                                      fontSize: 11,
                                      overflowX: "auto",
                                      color: "#161615",
                                    }}
                                  >
                                    {`${tc.tool_name}(${JSON.stringify(tc.arguments)}) -> ${JSON.stringify(tc.output, null, 2)}`}
                                  </pre>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </>
          )}
        </main>

        {/* Right column: Customer Reply Preview + Supervisor Approval Gate */}
        <aside style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {active?.root_cause_report && (
            <div className="card" style={{ padding: 16 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 700, marginBottom: 8 }}>
                <ShieldCheck size={16} color="#047857" />
                Verification Audit ({Math.round(active.root_cause_report.confidence_score * 100)}% grounded)
              </div>
              <p style={{ margin: "0 0 10px", fontSize: 12, color: "#57534e", lineHeight: 1.45 }}>
                {active.root_cause_report.root_cause}
              </p>
              <ul style={{ margin: 0, paddingLeft: 16, fontSize: 12, color: "#57534e", lineHeight: 1.45 }}>
                {active.root_cause_report.evidence_citations.map((c, idx) => (
                  <li key={idx} style={{ marginBottom: 4 }}>{c}</li>
                ))}
              </ul>
            </div>
          )}

          {active?.proposed_remediation && (
            <div className="card" style={{ padding: 16, borderColor: active.status === "AWAITING_APPROVAL" ? "#f59e0b" : "#e5e2dc" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <span style={{ fontSize: 13, fontWeight: 700 }}>Supervisor Approval Gate</span>
                <span className="pill pill-warn">{active.proposed_remediation.risk_level} RISK</span>
              </div>
              <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>
                {active.proposed_remediation.title}
              </div>
              <div className="mono" style={{ background: "#f7f6f3", border: "1px solid #e5e2dc", borderRadius: 8, padding: 9, fontSize: 11, marginBottom: 10, color: "#161615" }}>
                {active.proposed_remediation.command_preview}
              </div>
              <div style={{ fontSize: 12, color: "#57534e", marginBottom: 12 }}>
                Impact: {active.proposed_remediation.blast_radius}
              </div>

              {active.proposed_remediation.customer_reply_draft && (
                <div style={{ marginBottom: 14 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, fontWeight: 700, marginBottom: 6 }}>
                    <Mail size={14} color="#1d4ed8" /> Draft Reply to Customer
                  </div>
                  <div
                    style={{
                      background: "#faf9f7",
                      border: "1px solid #e5e2dc",
                      borderRadius: 8,
                      padding: 12,
                      fontSize: 12,
                      lineHeight: 1.5,
                      whiteSpace: "pre-wrap",
                      color: "#161615",
                    }}
                  >
                    {active.proposed_remediation.customer_reply_draft}
                  </div>
                </div>
              )}

              {active.status === "AWAITING_APPROVAL" ? (
                <div style={{ display: "flex", gap: 8 }}>
                  <button className="btn btn-approve" style={{ flex: 1 }} disabled={loading} onClick={() => handleDecision(true)}>
                    <Check size={14} /> Approve &amp; Send
                  </button>
                  <button className="btn btn-decline" disabled={loading} onClick={() => handleDecision(false)}>
                    <X size={14} /> Decline
                  </button>
                </div>
              ) : (
                <div className={statusPillClass(active.status)} style={{ width: "100%", justifyContent: "center", padding: "7px 10px" }}>
                  {active.status === "RESOLVED"
                    ? "Executed & customer reply dispatched"
                    : `Decision: ${active.status}`}
                </div>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
