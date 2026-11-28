# Backend Architecture Audit

**Phase:** Zero, read-only
**Evidence basis:** Static inspection of FastAPI routes, services, models, configuration, scheduler, authentication, and startup code. No application changes or runtime data mutation performed.

## Executive assessment

The backend has a coherent FastAPI/SQLAlchemy service architecture with explicit route modules, service-layer recommendation logic, a scraper orchestrator, Alembic migrations, and fallback behavior for external LLM failures. The primary risks are operational rather than structural: `Base.metadata.create_all()` executes at import/startup, default configuration is development-oriented, long-running/background work is process-local, and several observability and contract inconsistencies remain.

## Architecture and lifecycle

`backend/app/main.py` imports all models and calls `Base.metadata.create_all(bind=engine)` before application startup. This can mask migration drift and makes schema creation a side effect of importing the application. Alembic migrations exist through revision 015, so production startup should normally validate/apply migrations through a controlled deployment process rather than creating tables opportunistically.

Startup launches three background behaviors: a scraper-empty check using `subprocess.Popen`, embedding-model preload in a daemon thread, and the in-process scraper scheduler. These tasks are non-blocking, which avoids delaying health checks, but failures are mostly logged rather than surfaced to deployment orchestration.

## Configuration and environment

`config.py` correctly loads the project `.env` path and normalizes an async PostgreSQL URL to the synchronous SQLAlchemy driver. Required secrets include `DATABASE_URL` and `JWT_SECRET`. However, defaults are not production-safe: `RATE_LIMIT_ENABLED=False` and `LOG_LEVEL="DEBUG"`. The frontend default allows localhost origins, and CORS uses a fixed set of local origins plus `FRONTEND_URL`.

The LLM feature flags and model names are configurable. `LLM_EXTRACTION_TIMEOUT_S` is declared, but static inspection of the LLM extraction client did not confirm that the value reaches the provider request, creating configuration drift.

## Authentication and password reset

`AuthService.verify_token()` decodes the access token and explicitly checks `payload["type"] == "access"`, preventing reset tokens from being accepted as bearer tokens. Reset-token validation also checks the JWT type, database record, `used` state, and expiry. Generating a new reset token deletes prior unused tokens for the user, reducing token replay exposure.

Password reset callers are documented to return HTTP 200 regardless of whether the email exists, preventing straightforward email enumeration. The remaining verification requirement is transactional/runtime: confirm reset-token consumption and password change occur atomically in the route that performs the reset.

## Database session and error handling

Request sessions are created through `get_db()` and closed in `finally`. The scraper orchestrator uses explicit rollback after per-listing failures, which prevents one failed item from poisoning the session. Event ingestion intentionally uses best-effort logging and does not make interaction logging a request-path failure.

The recommendation refresh path deletes persisted recommendations before rebuilding them. A mid-refresh exception could therefore leave an empty or partial recommendation set unless the entire operation is transactionally rolled back. This is an availability concern deserving a controlled failure test.

## Scheduler and background execution

The scheduler is threading-based, with a process-memory status object and a lock. This is adequate for one process but does not provide distributed coordination, durable run history, or cross-worker mutual exclusion. Running multiple API workers can produce multiple schedulers and duplicate scrape work unless deployment guarantees a single scheduler process.

The orchestrator uses three scraper workers, then serializes database writes. This correctly avoids sharing SQLAlchemy sessions across scraper threads. The `MAX_WORKERS=3` cap is an explicit anti-blocking decision.

## Security and privacy observations

JWTs are stored by the frontend in localStorage, increasing exposure to any successful same-origin XSS. Resume analysis uses a Supabase service key and accepts uploaded files; the upload and analysis path should be reviewed for content limits, parser isolation, and any URL-fetch behavior. Static inspection identified no allowlist protecting a possible remote URL analysis path, so SSRF review remains a P1 verification item if that path is externally reachable.

Debug `print()` calls appear in startup and embedding cache paths. They bypass structured logging and may expose user-derived text. Production logging should use levels, redaction, and centralized collection.

## Findings

| ID | Severity | Finding |
|---|---|---|
| BE-01 | P1 | `create_all()` at startup can mask Alembic migration drift and should not be the production schema control plane. |
| BE-02 | P1 | Threading scheduler state is process-local; multi-worker deployments can duplicate scheduled scraping. |
| BE-03 | P1 | Production defaults disable rate limiting and enable DEBUG logging. |
| BE-04 | P1 | Potential SSRF exposure in resume-analysis URL path requires route-level confirmation and allowlisting. |
| BE-05 | P2 | Recommendation refresh delete-before-rebuild can temporarily remove all recommendations on failure. |
| BE-06 | P2 | Background startup failures are logged but not represented as readiness failures. |
| BE-07 | P2 | LLM timeout configuration appears unwired to provider invocation. |
| BE-08 | P3 | Print-based diagnostics bypass structured logging and may include user-derived text. |

## Strengths

The backend has clear route/service separation, explicit token-type checks, isolated scraper failures, request-scoped database sessions, a conservative availability checker, and deterministic fallbacks for LLM-dependent features. These patterns provide a workable base for Phase 1 hardening.
