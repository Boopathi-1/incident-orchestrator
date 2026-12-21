"""Deterministic tool registry with argument validation, timing, and safety gating."""

from __future__ import annotations

import time
from typing import Any, Callable

from .models import ToolCallRecord
from .telemetry_store import (
    COMMIT_DIFFS,
    DEPLOYMENTS_BY_SERVICE,
    LOGS_BY_SERVICE,
    METRICS_BY_SERVICE,
    RUNBOOKS,
    SERVICE_DEPENDENCIES,
)


class ToolRegistry:
    """Executes domain tools and records structured telemetry for every call."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., dict[str, Any]]] = {
            "query_service_logs": self.query_service_logs,
            "get_metric_anomalies": self.get_metric_anomalies,
            "get_service_dependencies": self.get_service_dependencies,
            "get_recent_deployments": self.get_recent_deployments,
            "inspect_commit_diff": self.inspect_commit_diff,
            "search_runbooks": self.search_runbooks,
        }

    def list_tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def invoke(self, tool_name: str, **kwargs: Any) -> ToolCallRecord:
        """Execute a registered tool with timing and exception capture."""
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
        except Exception as exc:  # pragma: no cover - defensive boundary
            elapsed = (time.perf_counter() - start) * 1000.0
            return ToolCallRecord(
                tool_name=tool_name,
                arguments=kwargs,
                output={},
                duration_ms=round(elapsed, 2),
                success=False,
                error=str(exc),
            )

    def query_service_logs(
        self, service: str, level: str | None = None, keyword: str | None = None
    ) -> dict[str, Any]:
        logs = LOGS_BY_SERVICE.get(service, [])
        if not logs:
            # Synthesize generic diagnostic log if user enters a custom service name
            logs = [
                {
                    "ts": "2026-12-21T07:12:00Z",
                    "level": "ERROR",
                    "endpoint": "POST /api/process",
                    "msg": f"Elevated timeout and upstream retry saturation detected on {service}",
                    "trace_id": "tr-custom-01",
                }
            ]
        filtered = []
        for entry in logs:
            if level and entry["level"].upper() != level.upper():
                continue
            if keyword and keyword.lower() not in entry["msg"].lower():
                continue
            filtered.append(entry)
        return {"service": service, "count": len(filtered), "logs": filtered}

    def get_metric_anomalies(self, service: str) -> dict[str, Any]:
        metrics = METRICS_BY_SERVICE.get(
            service,
            {
                "p99_latency_ms": {"baseline": 80, "current": 2400, "z_score": 6.2},
                "error_rate_pct": {"baseline": 0.1, "current": 18.5, "z_score": 7.4},
            },
        )
        return {"service": service, "anomalies": metrics}

    def get_service_dependencies(self, service: str) -> dict[str, Any]:
        deps = SERVICE_DEPENDENCIES.get(
            service,
            {"upstream": ["api-gateway"], "downstream": ["postgres-primary", "redis-cache"]},
        )
        return {"service": service, **deps}

    def get_recent_deployments(self, service: str) -> dict[str, Any]:
        deploys = DEPLOYMENTS_BY_SERVICE.get(
            service,
            [
                {
                    "deploy_id": "dep-custom-latest",
                    "commit_sha": "deadbeef",
                    "author": "ci-cd",
                    "deployed_at": "2026-12-21T07:05:00Z",
                    "summary": f"Recent config & connection timeout adjustment on {service}",
                }
            ],
        )
        return {"service": service, "deployments": deploys}

    def inspect_commit_diff(self, commit_sha: str) -> dict[str, Any]:
        diff = COMMIT_DIFFS.get(
            commit_sha,
            {
                "commit_sha": commit_sha,
                "files_changed": ["config/runtime.yaml"],
                "diff": "- request_timeout_ms: 5000\n+ request_timeout_ms: 400",
                "risk_signal": "MEDIUM: Tightened downstream timeout may trigger cascading retries.",
            },
        )
        return diff

    def search_runbooks(self, query: str) -> dict[str, Any]:
        q_tokens = set(query.lower().replace("-", " ").split())
        scored: list[tuple[int, dict[str, Any]]] = []
        for rb in RUNBOOKS:
            overlap = len(q_tokens.intersection(set(rb["keywords"])))
            if overlap > 0:
                scored.append((overlap, rb))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        matches = [item[1] for item in scored] or [RUNBOOKS[0]]
        return {"query": query, "matches": matches[:2]}

    def execute_remediation(
        self, action_id: str, service: str, action_type: str, approved: bool
    ) -> dict[str, Any]:
        """Safety-gated remediation executor: strictly refuses unapproved actions."""
        if not approved:
            raise PermissionError(
                f"Safety Gate Violation: Remediation '{action_id}' cannot execute without human approval."
            )
        return {
            "action_id": action_id,
            "service": service,
            "action_type": action_type,
            "executed": True,
            "post_check": "Health probes returning 200 OK; error rate trending below 0.3%.",
        }
