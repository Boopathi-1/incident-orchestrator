# ResolveDesk — E-Commerce Customer Support Agentic Orchestrator (Gemini)

**Live Demo:** https://resolvedesk-ai.vercel.app

A stateful **Multi-Agent Customer Support Orchestration** platform for an e-commerce storefront, built with **Google Gemini (`google-genai`)**, **FastAPI**, **SQLite checkpoints**, **SSE live streaming**, and a **human-crafted light-mode React + TypeScript helpdesk console**.

When a customer opens a ticket (damaged delivery, duplicate card authorization, or pre-dispatch address change), a **Supervisor Planner** routes the ticket through four specialized agents—checking orders, carrier tracking, payment ledgers, customer profiles, and store policies—before drafting a grounded customer reply and pausing at a **Human-in-the-Loop Supervisor Gate** prior to issuing refunds or replacements.

## Architecture

```mermaid
flowchart LR
    UI["Helpdesk Console (React + TS)"] -- "REST + SSE" --> API["FastAPI Orchestrator"]
    API --> SUP["SupervisorPlannerAgent (Gemini)"]
    SUP --> ORD["OrderLogisticsAgent"]
    SUP --> POL["PolicyEligibilityAgent"]
    SUP --> RES["ResolutionDraftAgent"]
    SUP --> VER["VerifierGateAgent"]
    ORD --> TOOLS["Order / Carrier / Payment Tools"]
    POL --> TOOLS
    VER --> HITL{"Support Lead Gate"}
    HITL -- "Approve & Send" --> EXEC["FulfillmentExecutor"]
    HITL -- "Decline" --> REJ["REJECTED (No Payout)"]
    API --> DB[("SQLite Checkpoints")]
```

## Key Engineering Highlights
- **Transparent Multi-Agent Orchestration:** Every agent step records plain-English reasoning, exact tool calls (`lookup_order`, `get_shipment_tracking`, `get_payment_ledger`, `lookup_customer_profile`, `search_support_policies`), latency, and Gemini vs. fallback attribution.
- **Safety-Gated Financial & Fulfillment Actions:** `ToolRegistry.execute_remediation` rejects unapproved refunds or replacements until a Support Lead signs off.
- **State Checkpointing & Custom Tickets:** Supports both realistic preset storefront cases (`ORD-8842`, `ORD-9104`, `ORD-9220`) and free-form customer support requests.

## Quickstart
```bash
pip install -r requirements.txt
uvicorn incident_orchestrator.api:app --app-dir src --reload --port 8001
cd frontend && npm install && npm run build
pytest -v
```
