# CareerAI — Phase Zero Master Technical Audit

**Project:** `ai-internship-system`
**Audit mode:** Read-only static inspection
**Date:** 2026-10-22
**Scope:** Backend, frontend, database, recommendation engine, scraping/freshness, integrations, production readiness, hardcoded behavior, and remediation planning.

## Executive conclusion

CareerAI has a substantial end-to-end implementation rather than a thin prototype. The primary internship journey is present: users authenticate, maintain resume/profile data, receive persisted recommendations, view skill matches, save or dismiss listings, navigate to external applications, and generate explanations. The backend combines FastAPI, SQLAlchemy, PostgreSQL/pgvector, sentence-transformer embeddings, behavior events, scraper ingestion, and deterministic fallbacks around LLM features.

The system is not yet production-ready. The most important risks are stale internship lifecycle behavior, migration/runtime drift, process-local scheduling, misleading health status, disabled rate limiting by default, localStorage bearer tokens, possible SSRF in resume analysis, and inconsistent contracts around ranking score and skill extraction. No code, schema, dependency, or data changes were made during Phase Zero.

## Audit boundary and evidence

Evidence came from static inspection of application code, models, migrations, routes, services, scraper sources, frontend recommendation flows, configuration, and verification scripts. The audit did not expose secrets or read `.env` values. No production database mutation was performed. Runtime migration state, actual database indexes, deployment topology, and external provider behavior remain verification items.

## System map

The backend starts a FastAPI application, imports models, creates missing metadata tables, configures CORS, registers route modules, starts a background scraper check, preloads the embedding model, and starts a process-local scheduler. Authenticated routes use bearer JWTs. Internships are scraped from three active sources, cleaned, deduplicated, skill-extracted, persisted, and embedded separately. Recommendation refresh builds a user profile, retrieves active non-dismissed candidates, computes semantic and structured scores, persists recommendation rows, and returns results ordered by ranking score. Frontend cards display match percentage and matched/missing skills while logging interaction events.

## Severity model

P0 means immediate catastrophic risk or a release-blocking security/data-loss issue. P1 means a high-impact correctness, security, availability, or operational issue that should be addressed before production. P2 means important reliability, maintainability, or performance debt. P3 means lower-risk cleanup, consistency, or future scaling work.

## Consolidated findings

### P1 findings

**P1-01 — Stale internships can remain active indefinitely.** The freshness service only retires on HTTP 404/410 or exact closed-page markers, checks at most 50 listings per run, and does not infer closure from source absence. Blocked, generic, JavaScript-rendered, or silently removed source pages remain active. This is the root cause of the reported expired-internship behavior.

**P1-02 — Migration control is ambiguous.** `Base.metadata.create_all()` runs on application import/startup even though Alembic migrations exist. This can make an incomplete schema appear usable and lets runtime behavior drift from migration history.

**P1-03 — Verification harness is stale.** `verify_phase4.py` expects Alembic revision 014 as head although 015 exists, and asserts `ranking_score` is absent while the response schema and route expose it. Its results cannot be trusted without correction.

**P1-04 — Ranking-score contract is contradictory.** Engine comments state ranking score is never displayed, while the Pydantic schema, route, and frontend use it in response/event context. Decide whether it is public and update all layers together.

**P1-05 — Production and evaluation skill extraction paths differ.** Ingestion uses scraper `SkillExtractor`; offline evaluation uses `LLMSkillExtractor`. Evaluation therefore does not measure the production path. The scraper LLM result is also not clearly taxonomy-grounded.

**P1-06 — Scheduler is process-local.** Threading locks and status do not coordinate across multiple API workers or deployments. Duplicate scrapes and concurrent refreshes are possible unless topology enforces one scheduler.

**P1-07 — Production defaults are unsafe.** Rate limiting defaults to false and logging to DEBUG. The health endpoint reports top-level healthy even if database status is disconnected.

**P1-08 — Frontend bearer token is stored in localStorage.** This expands the impact of same-origin XSS. The deployment needs an explicit token-storage threat-model decision.

**P1-09 — Resume-analysis URL path needs SSRF review.** Static inspection found no clear URL allowlist in the analysis service. Confirm whether external URLs are accepted and enforce scheme, host, redirect, and private-network protections.

**P1-10 — Behavior semantics may misattribute rejected/withdrawn applications.** The behavior builder treats these outcomes as positive signals, potentially recommending roles similar to jobs the user did not successfully pursue.

### P2 findings

**P2-01 — Recommendation refresh deletes before rebuild.** A mid-refresh error can leave zero or partial rows.

**P2-02 — `skills_extracted` is never set by orchestrator.** The flag cannot be used as pipeline truth.

**P2-03 — Candidate fallback may score an unbounded active set.** Candidate limits should apply across all retrieval paths.

**P2-04 — Embedding cache is unbounded and uses print diagnostics.** It can grow for process lifetime and bypasses structured/redacted logging.

**P2-05 — Explanation cache invalidation is narrow.** Resume version alone may not capture changed internship data, scoring logic, behavior, or user skills.

**P2-06 — Interaction events are fire-and-forget.** User behavior can be silently lost, weakening personalization and dismissal durability.

**P2-07 — Missing database constraints/indexes require confirmation.** Application status is free-form; notification uniqueness is conventional; dismissal lookup needs a composite index.

**P2-08 — Frontend API boundaries use `any` and suppress errors.** Contract drift can reach production without compile-time detection.

### P3 findings

**P3-01 — Exact closure markers are brittle.** Source-specific adapters or normalized status extraction would be more robust.

**P3-02 — Scraper extractor threshold contradicts its documentation.** The code returns at two skills although documentation says fewer than three.

**P3-03 — Raw SQL ID interpolation reduces parameterization consistency.** Current values appear database-derived, but future changes could create injection risk.

**P3-04 — Frontend contains duplicated keyword taxonomies, static logos, fallback labels, alerts, and a “coming soon” learning action.**

**P3-05 — Refresh and GET exposure analytics are asymmetric.**

## Root-cause model for expired/stale internships

The stale state is an expected outcome of the current conservative lifecycle design. A listing is initially active and remains active unless the scraper revisits it successfully or the checker receives strong closure proof. The scraper does not treat absence from a subsequent source result as closure. The checker refuses to classify 403, 429, 5xx, request failures, generic redirects, or pages without exact markers as closed. The candidate queue is bounded to 50 and rechecks only after 24 hours. As a result, an expired job can survive every available signal: it may disappear silently, return an anti-bot page, render closure only in JavaScript, use different wording, or simply wait behind the bounded queue.

The correct remediation is not to retire every missed listing immediately. Introduce source-aware consecutive-miss tracking, response classification, last-seen age, and a grace policy. Treat strong 404/410/closed markers as immediate retirement; treat repeated source absence or confirmed expired timestamps as staged retirement; preserve uncertain blocked/error states for retry and monitoring.

## End-to-end journey traces

### User to recommendation card

A user logs in and receives an access JWT. The frontend axios client adds it to recommendation requests. The route verifies token type and user existence, loads persisted recommendations, orders by ranking score, and returns a session ID. The frontend clears legacy cached recommendations, stores current rows, and renders match percentage and skills. Risk points are schema drift, empty-state behavior after refresh failure, and stale persisted rows after partial rebuild.

### Card to personalization

Viewing skill gap, clicking apply, saving, and dismissing trigger interaction calls. The backend whitelists event types, resolves user identity from the token, verifies internship existence, and appends an event. The behavior builder later uses event weights in a hybrid vector, while dismissal suppression excludes dismissed internships. Risk points are fire-and-forget delivery, missing composite index, and rejected/withdrawn semantic handling.

### Scrape to recommendation

Sources fetch listings in parallel. The orchestrator cleans and fingerprints them, extracts skills, writes internship and skill rows serially, and updates active/freshness fields. Embedding is performed separately. Recommendation refresh reads active listings and skills, builds structured analysis, computes embeddings and weighted scores, and persists rows. Risk points are stale extraction path measurement, missing `skills_extracted` update, separate embedding pipeline coordination, and source absence not meaning closure.

### Resume upload to analysis

The upload service validates file type and a 5 MB size limit, stores the file, and resume analysis uses document parsers and Supabase service credentials. The URL analysis boundary requires explicit SSRF confirmation and a security test suite.

## Phase 1–5 remediation roadmap

### Phase 1 — Correctness and release safety

Make Alembic the sole schema deployment authority and remove or gate startup `create_all()`. Correct `verify_phase4.py` for migration 015 and the chosen ranking-score contract. Make health/readiness truthful, enable production-safe rate limiting and logging defaults, set `skills_extracted` on successful ingestion, and add contract tests for recommendations, auth, interactions, and freshness.

### Phase 2 — Freshness and data integrity

Add source-aware last-seen/missed-run metadata and consecutive-miss policy. Expand closure classification with source adapters and structured expiry dates where available. Add database indexes and uniqueness constraints after safe inspection, constrain application statuses, and make skill replacement transactional. Add monitoring for stale-active age distribution and checker response classes.

### Phase 3 — Security and operational hardening

Complete SSRF review and enforce URL allowlists/private-network protections. Decide token storage architecture, add CSP and XSS defenses, enable rate limiting, review service-key boundaries, replace print diagnostics with redacted structured logging, and move scheduler execution to a single durable worker or distributed lock.

### Phase 4 — Recommendation and evaluation integrity

Unify production and offline extraction adapters, ground all skill output through the taxonomy, wire the configured LLM timeout, version scoring weights, align behavior semantics, bound every candidate path, and make refresh replacement atomic. Version explanation-cache inputs beyond resume version.

### Phase 5 — Scale and product polish

Introduce shared/generated frontend/backend types, centralize taxonomy and role inference, add durable event delivery or telemetry, add cache eviction, improve source coverage through compliant adapters, replace alerts/placeholders, and establish dashboards for recommendation quality, stale listings, scraper health, and interaction completeness.

## Read-only Phase Zero closeout checklist

Before implementation begins, confirm live Alembic revision and database indexes in a safe environment, confirm deployment worker topology, inspect resume-analysis route inputs, run only non-mutating tests, and establish baseline metrics for active listings by age/source, closure-check response classes, recommendation refresh failures, event delivery, and extraction quality.

## Audit conclusion

The codebase contains meaningful engineering work and several sound architectural decisions, especially persisted recommendation explanations, hybrid personalization, conservative closure handling, isolated scraper failures, and deterministic fallbacks. The highest-priority work is to make the system truthful and operationally controlled: truthful freshness, truthful health status, truthful verification, truthful schema contracts, and controlled deployment/runtime behavior. Phase Zero is complete as a read-only assessment; remediation should begin only after this baseline is accepted.
