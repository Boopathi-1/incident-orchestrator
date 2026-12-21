"""Realistic E-Commerce Storefront database: orders, shipments, payments, customers & support policies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ScenarioDefinition:
    """Built-in customer support tickets for live e-commerce triage."""

    scenario_id: str
    title: str
    service: str  # Order ID
    severity: str
    symptom: str
    description: str


SCENARIOS: list[ScenarioDefinition] = [
    ScenarioDefinition(
        scenario_id="damaged-electronics",
        title="Damaged item on arrival — Noise-Cancelling Headphones",
        service="ORD-8842",
        severity="HIGH",
        symptom=(
            "Hi, my headphones from order ORD-8842 arrived today with a cracked right earcup "
            "and torn outer box. Can you send an express replacement or refund me?"
        ),
        description="VIP customer · $249.00 · Delivered 2 days ago with carrier transit-damage flag.",
    ),
    ScenarioDefinition(
        scenario_id="duplicate-charge",
        title="Duplicate card charge & missing SAVE20 promo discount",
        service="ORD-9104",
        severity="URGENT",
        symptom=(
            "I checked my bank statement for order ORD-9104 and see two $165 charges! "
            "Also my SAVE20 promo code did not apply at checkout. Please fix this right away."
        ),
        description="Billing dispute · 1 captured charge + 1 stuck pre-auth + eligible $33 promo adjustment.",
    ),
    ScenarioDefinition(
        scenario_id="address-change-transit",
        title="Urgent shipping address correction before carrier pickup",
        service="ORD-9220",
        severity="NORMAL",
        symptom=(
            "I accidentally left my old apartment #4B on order ORD-9220 placed 40 minutes ago. "
            "Please update delivery to 742 Evergreen Ave, Apt 12C before it ships!"
        ),
        description="Fulfillment intercept · $420.00 · Warehouse status PACKED_AWAITING_CARRIER.",
    ),
]


ORDERS_BY_ID: dict[str, dict[str, Any]] = {
    "ORD-8842": {
        "order_id": "ORD-8842",
        "customer_id": "CUST-1042",
        "placed_at": "2026-12-17T14:20:00Z",
        "items": [{"sku": "SKU-ANC-900", "name": "StudioQuiet ANC Headphones", "qty": 1, "price_usd": 249.0}],
        "total_usd": 249.0,
        "promo_applied": None,
        "fulfillment_status": "DELIVERED",
        "days_since_delivery": 2,
    },
    "ORD-9104": {
        "order_id": "ORD-9104",
        "customer_id": "CUST-2088",
        "placed_at": "2026-12-20T19:05:00Z",
        "items": [{"sku": "SKU-KEY-PRO", "name": "TactilePro Mechanical Keyboard", "qty": 1, "price_usd": 165.0}],
        "total_usd": 165.0,
        "promo_applied": None,
        "promo_attempted": "SAVE20",
        "fulfillment_status": "IN_TRANSIT",
        "days_since_delivery": 0,
    },
    "ORD-9220": {
        "order_id": "ORD-9220",
        "customer_id": "CUST-3115",
        "placed_at": "2026-12-21T07:10:00Z",
        "items": [{"sku": "SKU-CHAIR-ERG", "name": "ErgoMesh Task Chair", "qty": 1, "price_usd": 420.0}],
        "total_usd": 420.0,
        "promo_applied": "WELCOME10",
        "fulfillment_status": "PACKED_AWAITING_CARRIER",
        "shipping_address": "742 Evergreen Ave, Apt 4B, Austin, TX",
        "days_since_delivery": 0,
    },
}


SHIPMENTS_BY_ORDER: dict[str, dict[str, Any]] = {
    "ORD-8842": {
        "order_id": "ORD-8842",
        "carrier": "FedEx Express",
        "tracking_number": "FX-774190221",
        "status": "DELIVERED",
        "carrier_events": [
            "2026-12-18T22:10Z Hub Scan — Package outer carton flagged damaged at Memphis sort",
            "2026-12-19T11:42Z Delivered — Front porch",
        ],
    },
    "ORD-9104": {
        "order_id": "ORD-9104",
        "carrier": "UPS Ground",
        "tracking_number": "1Z999AA10123456784",
        "status": "IN_TRANSIT",
        "carrier_events": ["2026-12-21T03:15Z Departed regional facility"],
    },
    "ORD-9220": {
        "order_id": "ORD-9220",
        "carrier": "DHL Parcel",
        "tracking_number": "DHL-PENDING-8812",
        "status": "PACKED_AWAITING_CARRIER",
        "pickup_cutoff_minutes": 35,
        "carrier_events": ["2026-12-21T07:32Z Label printed in Dallas Fulfillment Center — awaiting pickup"],
    },
}


PAYMENTS_BY_ORDER: dict[str, dict[str, Any]] = {
    "ORD-8842": {
        "order_id": "ORD-8842",
        "transactions": [
            {"txn_id": "TXN-8842-A", "type": "CAPTURE", "amount_usd": 249.0, "status": "SETTLED"}
        ],
        "duplicate_auth_detected": False,
    },
    "ORD-9104": {
        "order_id": "ORD-9104",
        "transactions": [
            {"txn_id": "TXN-9104-A", "type": "CAPTURE", "amount_usd": 165.0, "status": "SETTLED"},
            {"txn_id": "TXN-9104-B", "type": "PRE_AUTH", "amount_usd": 165.0, "status": "PENDING_DUPLICATE"},
        ],
        "duplicate_auth_detected": True,
        "eligible_promo_credit_usd": 33.0,
    },
    "ORD-9220": {
        "order_id": "ORD-9220",
        "transactions": [
            {"txn_id": "TXN-9220-A", "type": "CAPTURE", "amount_usd": 420.0, "status": "SETTLED"}
        ],
        "duplicate_auth_detected": False,
    },
}


CUSTOMERS_BY_ID: dict[str, dict[str, Any]] = {
    "CUST-1042": {
        "customer_id": "CUST-1042",
        "name": "Maya Lin",
        "tier": "VIP_PLUS",
        "lifetime_orders": 19,
        "return_abuse_risk": "LOW",
    },
    "CUST-2088": {
        "customer_id": "CUST-2088",
        "name": "Daniel Brooks",
        "tier": "STANDARD",
        "lifetime_orders": 4,
        "return_abuse_risk": "LOW",
    },
    "CUST-3115": {
        "customer_id": "CUST-3115",
        "name": "Sofia Patel",
        "tier": "VIP",
        "lifetime_orders": 11,
        "return_abuse_risk": "LOW",
    },
}


SUPPORT_POLICIES: list[dict[str, Any]] = [
    {
        "policy_id": "POL-DAMAGE-01",
        "title": "Damaged-on-Arrival Replacement & Refund Policy",
        "keywords": ["damaged", "cracked", "broken", "earcup", "torn", "replacement", "headphones", "ord-8842"],
        "rules": [
            "Items reported damaged within 14 days of delivery with carrier damage scan qualify for immediate express replacement OR 100% refund.",
            "Orders above $100 require Support Supervisor sign-off before issuing replacement/refund.",
        ],
        "recommended_action": {
            "action_id": "act-replace-ord8842",
            "title": "Dispatch express replacement & prepaid return label ($249.00)",
            "action_type": "issue_express_replacement",
            "command_preview": "create_replacement_order(ORD-8842, express=True) + email_prepaid_label(CUST-1042)",
            "refund_amount_usd": 249.0,
            "risk_level": "HIGH",
            "blast_radius": "1 unit inventory allocation (SKU-ANC-900) + $249.00 carrier claim",
            "rollback_plan": "Cancel replacement shipment prior to warehouse scan if customer prefers refund instead.",
            "customer_reply_draft": (
                "Hi Maya,\n\nI'm very sorry your StudioQuiet ANC Headphones (Order ORD-8842) arrived with a damaged earcup—our carrier logs also flagged outer box damage in transit.\n\n"
                "Because you're within our 14-day arrival guarantee, I've queued a complimentary **express replacement** ($249.00 value) and a prepaid return label for the damaged unit. "
                "As soon as our supervisor signs off, you'll receive the new tracking link within 15 minutes.\n\nBest,\nResolveDesk Support"
            ),
        },
    },
    {
        "policy_id": "POL-BILLING-02",
        "title": "Duplicate Authorization & Retroactive Promo Credit Policy",
        "keywords": ["charged", "twice", "duplicate", "billing", "promo", "save20", "discount", "ord-9104"],
        "rules": [
            "Pending duplicate pre-authorizations (PENDING_DUPLICATE) must be voided immediately at the payment gateway.",
            "If an eligible 20% promo code (SAVE20) failed at checkout, issue a retroactive partial refund for the difference.",
        ],
        "recommended_action": {
            "action_id": "act-void-credit-ord9104",
            "title": "Void duplicate $165 pre-auth & refund $33.00 SAVE20 promo credit",
            "action_type": "void_auth_and_partial_refund",
            "command_preview": "gateway.void_auth(TXN-9104-B, $165.00) + gateway.partial_refund(TXN-9104-A, $33.00)",
            "refund_amount_usd": 33.0,
            "risk_level": "MEDIUM",
            "blast_radius": "Payment gateway void ($165 pending) + $33.00 settled credit to customer card",
            "rollback_plan": "Re-invoice promo delta only if order is cancelled prior to delivery.",
            "customer_reply_draft": (
                "Hi Daniel,\n\nThanks for flagging this! I checked your payment ledger for Order ORD-9104 and confirmed two things:\n"
                "1. You have only one settled charge ($165.00) plus a stuck duplicate pending hold ($165.00), which I am voiding immediately so it drops off your statement.\n"
                "2. Your 20% SAVE20 discount was eligible, so I'm issuing a **$33.00 partial refund** back to your original card (arrives in 2-3 business days).\n\nBest,\nResolveDesk Support"
            ),
        },
    },
    {
        "policy_id": "POL-SHIP-03",
        "title": "Pre-Dispatch Warehouse Address Reroute Policy",
        "keywords": ["address", "apartment", "shipping", "reroute", "dispatch", "ship", "ord-9220"],
        "rules": [
            "Orders in PACKED_AWAITING_CARRIER status can be intercepted before pickup cutoff to update apartment/street details.",
            "No fee is charged for pre-dispatch label regeneration.",
        ],
        "recommended_action": {
            "action_id": "act-reroute-ord9220",
            "title": "Intercept warehouse label & update address to Apt 12C",
            "action_type": "intercept_and_relabel_shipment",
            "command_preview": "warehouse.hold_parcel(ORD-9220) -> update_address('742 Evergreen Ave, Apt 12C') -> regenerate_label()",
            "refund_amount_usd": 0.0,
            "risk_level": "MEDIUM",
            "blast_radius": "1 parcel label regeneration at Dallas Fulfillment Center (35m before carrier pickup)",
            "rollback_plan": "Restore original label if carrier already scanned parcel onto truck.",
            "customer_reply_draft": (
                "Hi Sofia,\n\nGood catch—Order ORD-9220 is still at our Dallas warehouse awaiting DHL pickup (cutoff in 35 minutes). "
                "I've placed a pre-dispatch intercept to update your delivery address to **742 Evergreen Ave, Apt 12C** and regenerate the shipping label at no extra charge.\n\nBest,\nResolveDesk Support"
            ),
        },
    },
]
