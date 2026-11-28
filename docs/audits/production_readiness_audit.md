# Production Readiness Audit

**Phase:** Zero, read-only
**Evidence basis:** Application startup, configuration, database/migrations, scheduler, security, observability, frontend integration, and static verification artifacts.

## Executive assessment

CareerAI is feature-rich and has several production-oriented safeguards, including token-type validation, bounded freshness checks, isolated scraper failures, deterministic LLM fallbacks, and explicit health information. It is not production-ready without a hardening phase. The highest risks are misleading health/readiness semantics, migration control through `create_all()`, process-local scheduling, disabled rate limiting by default, debug logging, token storage, contract drift, and stale-listing behavior.

## Release blockers (P0/P1)

P0: No evidence of a confirmed catastrophic data-loss or remote-code-execution issue was established by static inspection. A runtime security and deployment review is still required before making that conclusion operationally binding.

P1 blockers are: production schema control is ambiguous because `create_all()` runs at startup; the scheduler is process-local and can duplicate work across workers; rate limiting is disabled by default; the health endpoint can report `healthy` while database connectivity is disconnected; the frontend stores bearer tokens in localStorage; resume-analysis URL handling needs SSRF verification; stale jobs can remain active indefinitely; and verification scripts are already inconsistent with the current migration/schema state.

## Reliability

Recommendation refresh deletes existing rows before rebuilding, creating a potential empty/partial state on failure. Scraper failures are isolated, but source omission is not interpreted as closure. Interaction logging is best-effort and silently drops events. Startup preload and scraper subprocess failures are printed rather than surfaced through readiness.

## Security

Positive controls include bcrypt password hashing, explicit access/reset token types, reset-token invalidation, extra-field rejection for interaction payloads, and user identity derived from the bearer token. Risks include localStorage JWT storage, possible SSRF in resume analysis, disabled rate limiting, service-key handling in document analysis, and debug prints that may include user-derived values.

## Operations and observability

`LOG_LEVEL="DEBUG"` is the default. Several paths use `print()` instead of structured logs. Scheduler status is process-local and not durable. The health endpoint includes scheduler counts and model state but returns an unconditional top-level healthy status. There is no static evidence of a deployment-level migration gate, durable job queue, central metrics, or alerting thresholds.

## Performance and scaling

The embedding model is preloaded and cached, which reduces first-request latency and redundant embedding work. The global cache is unbounded, and fallback recommendation candidate retrieval may be broad. The scheduler and scraper design assume a single process. Dismissal and interaction queries need appropriate indexes as event volume grows.

## Testing and verification

`verify_phase4.py` is stale: it expects migration 014 as head and expects ranking score to be absent from a schema that includes it. It also mutates database state and is unsuitable for production data. Offline evaluation uses a different skill extractor than production ingestion. These make current pass/fail signals unreliable.

## Readiness scorecard

| Area | Status | Rationale |
|---|---|---|
| Core application structure | Amber | Clear modules, but contract drift exists. |
| Authentication | Amber | Good token-type checks; storage and reset-route runtime review remain. |
| Database migrations | Red | `create_all()` plus stale verification script. |
| Recommendation correctness | Amber | Strong architecture; refresh atomicity and score contract unresolved. |
| Internship freshness | Red | Conservative policy permits persistent stale listings. |
| Scraper operations | Amber | Isolated failures; single-process and source dependency risks. |
| Frontend UX | Amber | Good loading/optimistic states; placeholders and silent errors remain. |
| Observability | Red | Print logging, unconditional healthy status, process-local state. |
| Security posture | Red/Amber | LocalStorage JWT and SSRF review are material risks. |

## Release gates

Before production, require a migration-only deployment gate, truthful liveness/readiness endpoints, explicit single-scheduler or distributed-job architecture, production-safe configuration, rate limiting, security review of resume analysis, token-storage decision, contract tests, atomic recommendation refresh, indexed interaction queries, and a source-aware stale-listing policy.
