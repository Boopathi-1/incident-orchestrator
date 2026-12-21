"""Simulated production telemetry, service dependency graph, git history & SRE runbooks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ScenarioDefinition:
    """Built-in production incident scenario for realistic triage & demo."""

    scenario_id: str
    title: str
    service: str
    severity: str
    symptom: str
    description: str


SCENARIOS: list[ScenarioDefinition] = [
    ScenarioDefinition(
        scenario_id="db-pool-exhaustion",
        title="Checkout API 504 timeouts & Postgres connection pool saturation",
        service="checkout-api",
        severity="SEV1",
        symptom="P99 latency jumped from 140ms to 11,800ms; 42% HTTP 504 errors on POST /v2/orders.",
        description="Triggered after PR #418 lowered pool timeout while a migration held an ACCESS EXCLUSIVE lock.",
    ),
    ScenarioDefinition(
        scenario_id="jwks-rotation-500",
        title="Auth Gateway 500 storm after JWKS signing key rotation",
        service="auth-gateway",
        severity="SEV1",
        symptom="Token verification failing with KeyError('kid_2026_12') across 68% of API requests.",
        description="New signing key rotated in KMS, but auth-gateway negative-cached JWKS miss for 24h.",
    ),
    ScenarioDefinition(
        scenario_id="redis-stampede",
        title="Catalog Service memory OOM & Redis cache stampede",
        service="catalog-service",
        severity="SEV2",
        symptom="Redis CPU pegged at 99%, catalog pods OOMKilled every 4 minutes under flash-sale traffic.",
        description="Deploy removed jittered TTL & singleflight lock on hot SKU cache keys.",
    ),
]


SERVICE_DEPENDENCIES: dict[str, dict[str, list[str]]] = {
    "checkout-api": {
        "upstream": ["api-gateway", "web-storefront"],
        "downstream": ["postgres-primary", "payment-worker", "inventory-svc"],
    },
    "auth-gateway": {
        "upstream": ["api-gateway", "mobile-bff"],
        "downstream": ["kms-signer", "session-redis"],
    },
    "catalog-service": {
        "upstream": ["web-storefront", "search-indexer"],
        "downstream": ["catalog-redis", "postgres-read-replica"],
    },
    "payment-worker": {
        "upstream": ["checkout-api"],
        "downstream": ["stripe-adapter", "postgres-primary"],
    },
}


LOGS_BY_SERVICE: dict[str, list[dict[str, Any]]] = {
    "checkout-api": [
        {
            "ts": "2026-12-21T07:10:02Z",
            "level": "ERROR",
            "endpoint": "POST /v2/orders",
            "msg": "PoolExhaustedError: Timeout acquiring Postgres connection from pool (max=20, active=20, waiting=184, wait_ms=5000)",
            "trace_id": "tr-9811a",
        },
        {
            "ts": "2026-12-21T07:10:04Z",
            "level": "ERROR",
            "endpoint": "POST /v2/orders",
            "msg": "psycopg2.errors.LockNotAvailable: canceling statement due to lock timeout on table 'orders_ledger'",
            "trace_id": "tr-9812b",
        },
        {
            "ts": "2026-12-21T07:10:09Z",
            "level": "WARN",
            "endpoint": "GET /healthz/ready",
            "msg": "DB readiness probe degraded: 4920ms response time",
            "trace_id": "tr-9819c",
        },
    ],
    "postgres-primary": [
        {
            "ts": "2026-12-21T07:08:51Z",
            "level": "WARN",
            "endpoint": "pg_stat_activity",
            "msg": "PID 4412 holding ACCESS EXCLUSIVE lock on 'orders_ledger' for 142s (ALTER TABLE orders_ledger ADD COLUMN promo_meta JSONB)",
            "trace_id": "pg-lock-01",
        },
    ],
    "auth-gateway": [
        {
            "ts": "2026-12-21T07:02:11Z",
            "level": "ERROR",
            "endpoint": "POST /oauth/verify",
            "msg": "JWKSKeyNotFound: kid='kid_2026_12' missing in cached keyset (cache_ttl_remaining=86100s)",
            "trace_id": "tr-4401a",
        },
        {
            "ts": "2026-12-21T07:02:15Z",
            "level": "ERROR",
            "endpoint": "POST /oauth/verify",
            "msg": "CircuitBreaker bypassed: negative cache returned stale empty key for kid='kid_2026_12'",
            "trace_id": "tr-4401d",
        },
    ],
    "catalog-service": [
        {
            "ts": "2026-12-21T06:55:00Z",
            "level": "ERROR",
            "endpoint": "GET /v1/skus/{id}",
            "msg": "Cache miss storm on key 'sku:featured:top100' - 1,420 concurrent origin DB queries triggered simultaneously",
            "trace_id": "tr-7710a",
        },
        {
            "ts": "2026-12-21T06:56:12Z",
            "level": "CRITICAL",
            "endpoint": "pod/catalog-7f9b",
            "msg": "OOMKilled: container memory 2048Mi exceeded during response serialization burst",
            "trace_id": "tr-7714z",
        },
    ],
}


METRICS_BY_SERVICE: dict[str, dict[str, Any]] = {
    "checkout-api": {
        "p99_latency_ms": {"baseline": 145, "current": 11800, "z_score": 9.4},
        "error_rate_pct": {"baseline": 0.2, "current": 42.3, "z_score": 11.2},
        "db_pool_waiters": {"baseline": 0, "current": 184, "z_score": 14.0},
    },
    "auth-gateway": {
        "p99_latency_ms": {"baseline": 18, "current": 34, "z_score": 1.6},
        "error_rate_pct": {"baseline": 0.05, "current": 68.4, "z_score": 18.7},
        "jwks_cache_hit_pct": {"baseline": 99.9, "current": 100.0, "note": "stale negative cache hit"},
    },
    "catalog-service": {
        "p99_latency_ms": {"baseline": 42, "current": 3950, "z_score": 8.9},
        "redis_cpu_pct": {"baseline": 24, "current": 99.1, "z_score": 7.8},
        "pod_restarts_15m": {"baseline": 0, "current": 7, "z_score": 12.1},
    },
}


DEPLOYMENTS_BY_SERVICE: dict[str, list[dict[str, Any]]] = {
    "checkout-api": [
        {
            "deploy_id": "dep-20261221-0707",
            "commit_sha": "a91f402",
            "author": "devops-bot",
            "deployed_at": "2026-12-21T07:07:30Z",
            "summary": "PR #418: Lower DB pool max_size 60->20 + run migration 20261221_add_promo_meta.sql",
        },
        {
            "deploy_id": "dep-20261220-1820",
            "commit_sha": "88c210e",
            "author": "maya.r",
            "deployed_at": "2026-12-20T18:20:00Z",
            "summary": "PR #415: Add idempotency header metric tag",
        },
    ],
    "auth-gateway": [
        {
            "deploy_id": "dep-20261221-0700",
            "commit_sha": "f32b910",
            "author": "sec-platform",
            "deployed_at": "2026-12-21T07:00:05Z",
            "summary": "KMS key rotation to kid_2026_12 + negative cache TTL config update",
        }
    ],
    "catalog-service": [
        {
            "deploy_id": "dep-20261221-0650",
            "commit_sha": "c74d118",
            "author": "alex.k",
            "deployed_at": "2026-12-21T06:50:12Z",
            "summary": "PR #309: Simplify SKU cache wrapper (removed singleflight mutex & jitter)",
        }
    ],
}


COMMIT_DIFFS: dict[str, dict[str, Any]] = {
    "a91f402": {
        "commit_sha": "a91f402",
        "files_changed": ["config/db.yaml", "migrations/20261221_add_promo_meta.sql"],
        "diff": (
            "- db_pool_max: 60\n+ db_pool_max: 20\n"
            "+ ALTER TABLE orders_ledger ADD COLUMN promo_meta JSONB DEFAULT '{}' NOT NULL;"
        ),
        "risk_signal": "HIGH: Non-concurrent DDL lock on hot 'orders_ledger' table combined with 3x smaller pool.",
    },
    "f32b910": {
        "commit_sha": "f32b910",
        "files_changed": ["src/auth/jwks_cache.py"],
        "diff": (
            "- NEGATIVE_CACHE_TTL_SEC = 15\n+ NEGATIVE_CACHE_TTL_SEC = 86400\n"
            "+ # Cache missing kid responses to avoid KMS spikes"
        ),
        "risk_signal": "HIGH: 24h negative cache pins missing kid during key rotation instead of refreshing JWKS.",
    },
    "c74d118": {
        "commit_sha": "c74d118",
        "files_changed": ["src/catalog/cache.py"],
        "diff": (
            "- async with singleflight_lock(key):\n"
            "-     ttl = BASE_TTL + random.randint(0, 60)\n"
            "+ ttl = BASE_TTL"
        ),
        "risk_signal": "HIGH: Synchronized TTL expiration + removed singleflight causes origin stampede.",
    },
}


RUNBOOKS: list[dict[str, Any]] = [
    {
        "runbook_id": "RB-101",
        "title": "Postgres Lock Contention & Connection Pool Exhaustion",
        "keywords": ["pool", "postgres", "lock", "504", "orders_ledger", "timeout", "checkout"],
        "steps": [
            "1. Identify blocking DDL PID in pg_stat_activity.",
            "2. Terminate blocking migration or rollback offending deployment.",
            "3. Restore DB pool size to baseline (60) and verify readiness probes recover.",
        ],
        "recommended_action": {
            "action_id": "act-rollback-checkout",
            "title": "Rollback PR #418 & terminate blocking DDL lock",
            "action_type": "rollback_deployment",
            "command_preview": "kubectl rollout undo deploy/checkout-api --to-revision=415 && pg_terminate_backend(4412)",
            "risk_level": "HIGH",
            "blast_radius": "checkout-api & postgres-primary active transactions (~184 queued requests)",
            "rollback_plan": "Re-apply migration during maintenance window using nullable column + batched backfill.",
        },
    },
    {
        "runbook_id": "RB-204",
        "title": "JWKS Signing Key Rotation Cache Poisoning",
        "keywords": ["jwks", "kid", "auth", "500", "token", "rotation", "oauth"],
        "steps": [
            "1. Flush JWKS negative cache in auth-gateway Redis cluster.",
            "2. Rollback negative-cache TTL from 86400s to 15s.",
            "3. Verify /oauth/verify error rate drops below 0.5%.",
        ],
        "recommended_action": {
            "action_id": "act-flush-jwks",
            "title": "Flush JWKS negative cache & restore 15s TTL",
            "action_type": "flush_cache_and_rollback_config",
            "command_preview": "redis-cli DEL jwks:negative:* && kubectl set env deploy/auth-gateway NEGATIVE_CACHE_TTL_SEC=15",
            "risk_level": "MEDIUM",
            "blast_radius": "auth-gateway pods (brief KMS burst of ~20 req/s during warm-up)",
            "rollback_plan": "Pin previous signing key kid_2026_11 as secondary validator if KMS degrades.",
        },
    },
    {
        "runbook_id": "RB-309",
        "title": "Redis Cache Stampede & Pod OOM Recovery",
        "keywords": ["redis", "stampede", "oom", "catalog", "cache", "ttl", "singleflight"],
        "steps": [
            "1. Rollback PR #309 to re-enable singleflight lock and jittered TTL.",
            "2. Scale catalog-service replicas temporarily +2 to absorb backlog.",
            "3. Monitor Redis CPU & pod memory stabilization.",
        ],
        "recommended_action": {
            "action_id": "act-rollback-catalog",
            "title": "Rollback PR #309 to restore singleflight & TTL jitter",
            "action_type": "rollback_deployment",
            "command_preview": "kubectl rollout undo deploy/catalog-service --to-revision=308 && kubectl scale deploy/catalog-service --replicas=6",
            "risk_level": "MEDIUM",
            "blast_radius": "catalog-service pods rolling restart (zero downtime with PodDisruptionBudget)",
            "rollback_plan": "Serve stale-while-revalidate from CDN edge if Redis saturates again.",
        },
    },
]
