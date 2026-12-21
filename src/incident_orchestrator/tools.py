"""Deterministic E-Commerce Support tool registry with audit timing and HITL safety gate."""

from __future__ import annotations

import time
from typing import Any, Callable

from .models import ToolCallRecord
from .telemetry_store import (
    CUSTOMERS_BY_ID,
    ORDERS_BY_ID,
    PAYMENTS_BY_ORDER,
    SHIPMENTS_BY_ORDER,
    SUPPORT_POLICIES,
)


class ToolRegistry:
    """Executes e-commerce customer support tools and records execution telemetry."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., dict[str, Any]]] = {
            "lookup_order": self.lookup_order,
            "get_shipment_tracking": self.get_shipment_tracking,
            "get_payment_ledger": self.get_payment_ledger,
            "lookup_customer_profile": self.lookup_customer_profile,
            "search_support_policies": self.search_support_policies,
        }

    def list_tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def invoke(self, tool_name: str, **kwargs: Any) -> ToolCallRecord:
        start = time.perf_counter()
        fn = self._tools.get(tool_name)
        if fn is None:
            return ToolCallRecord(
                tool_name=tool_name,
                arguments=kwargs,
                output={},
                duration_ms=0.0,
                success=False,
                error=f"Unknown tool: {tool_name}",
            )
        try:
            output = fn(**kwargs)
            elapsed = (time.perf_counter() - start) * 1000.0
            return ToolCallRecord(
                tool_name=tool_name,
                arguments=kwargs,
                output=output,
                duration_ms=round(elapsed, 2),
                success=True,
            )
        except Exception as exc:  # pragma: no cover
            elapsed = (time.perf_counter() - start) * 1000.0
            return ToolCallRecord(
                tool_name=tool_name,
                arguments=kwargs,
                output={},
                duration_ms=round(elapsed, 2),
                success=False,
                error=str(exc),
            )

    def lookup_order(self, order_id: str) -> dict[str, Any]:
        key = order_id.strip().upper()
        if key in ORDERS_BY_ID:
            return ORDERS_BY_ID[key]
        return {
            "order_id": key,
            "customer_id": "CUST-GUEST",
            "placed_at": "2026-12-19T10:00:00Z",
            "items": [{"sku": "SKU-GEN-01", "name": "Storefront Item", "qty": 1, "price_usd": 89.0}],
            "total_usd": 89.0,
            "fulfillment_status": "IN_TRANSIT",
            "days_since_delivery": 0,
        }

    def get_shipment_tracking(self, order_id: str) -> dict[str, Any]:
        key = order_id.strip().upper()
        if key in SHIPMENTS_BY_ORDER:
            return SHIPMENTS_BY_ORDER[key]
        return {
            "order_id": key,
            "carrier": "UPS Ground",
            "tracking_number": f"1Z-CUSTOM-{key}",
            "status": "IN_TRANSIT",
            "carrier_events": ["2026-12-21T06:00Z Out for regional hub sort"],
        }

    def get_payment_ledger(self, order_id: str) -> dict[str, Any]:
        key = order_id.strip().upper()
        if key in PAYMENTS_BY_ORDER:
            return PAYMENTS_BY_ORDER[key]
        return {
            "order_id": key,
            "transactions": [{"txn_id": f"TXN-{key}", "type": "CAPTURE", "amount_usd": 89.0, "status": "SETTLED"}],
            "duplicate_auth_detected": False,
        }

    def lookup_customer_profile(self, customer_id: str) -> dict[str, Any]:
        return CUSTOMERS_BY_ID.get(
            customer_id,
            {
                "customer_id": customer_id,
                "name": "Valued Customer",
                "tier": "STANDARD",
                "lifetime_orders": 2,
                "return_abuse_risk": "LOW",
            },
        )

    def search_support_policies(self, query: str) -> dict[str, Any]:
        q_tokens = set(query.lower().replace("-", " ").split())
        scored: list[tuple[int, dict[str, Any]]] = []
        for pol in SUPPORT_POLICIES:
            overlap = len(q_tokens.intersection(set(pol["keywords"])))
            if overlap > 0:
                scored.append((overlap, pol))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        matches = [item[1] for item in scored] or [SUPPORT_POLICIES[0]]
        return {"query": query, "matches": matches[:2]}

    def execute_remediation(
        self, action_id: str, service: str, action_type: str, approved: bool
    ) -> dict[str, Any]:
        """Safety-gated action executor: strictly refuses unapproved customer refunds/replacements."""
        if not approved:
            raise PermissionError(
                f"Safety Gate Violation: Support action '{action_id}' cannot execute without supervisor approval."
            )
        return {
            "action_id": action_id,
            "order_id": service,
            "action_type": action_type,
            "executed": True,
            "post_check": "Action committed and customer email confirmation dispatched.",
        }
