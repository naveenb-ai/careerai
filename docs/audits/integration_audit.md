# Integration Audit

**Phase:** Zero, read-only
**Evidence basis:** Frontend services, FastAPI routes, recommendation schemas/models, interaction ingestion, scraping, LLM, and storage integration points.

## Executive assessment

The primary recommendation journey is connected end to end: authenticated frontend request, recommendation retrieval, persisted ranking, card rendering, interaction logging, dismissal suppression, and explanation/skill-gap detail. The integration layer is not contract-clean: `ranking_score` is exposed contrary to comments and verification assertions, frontend objects are mostly `any`, interaction events are best-effort, and evaluation does not exercise the production scraper extraction path.

## Recommendation integration trace

The frontend calls recommendation GET on mount and refresh POST on demand. The backend resolves the authenticated user, reads persisted recommendations, orders by `ranking_score` with match-percentage fallback, and returns a generated session ID. The frontend stores the session ID and attaches it to subsequent job interaction events.

Persisted recommendation rows include internship metadata, similarity score, display match percentage, ranking score, matched skills, and missing skills. The UI displays match percentage and skill lists. The backend route also supplies ranking score, which is currently available to the client and used for event score-at-time context.

## Interaction trace

Frontend events are sent to `POST /api/interactions/log`. The backend obtains user identity from the bearer token, rejects unsupported event types, verifies internship existence, and passes the event to best-effort `log_event`. Dismissals are then consumed by the recommendation engine's hard-exclusion query. This is logically connected but not durable from the client's perspective because the frontend does not await or retry the fire-and-forget call.

The refresh endpoint generates a session ID but does not appear to log the same recommendations-served exposure event as the GET path. This creates analytics asymmetry after refresh.

## Scraping-to-recommendation trace

Active source adapters produce listings. The orchestrator cleans, fingerprints, extracts skills, stores internship and `InternshipSkill` rows, and separately relies on an embedding pipeline. Recommendations use persisted internship embeddings and skills. The `skills_extracted` flag is not set by the orchestrator, and the production extractor differs from the offline evaluator, weakening confidence in measured extraction quality.

## Auth integration

Auth service verifies JWT signature through the security utility and requires token type `access`. The frontend stores token in localStorage and the axios interceptor injects it. A 401 removes the token and redirects to login. Reset tokens are checked against type and database record. Runtime confirmation remains needed for route-level reset transaction semantics.

## LLM and storage integration

LLM extraction and explanation services have deterministic fallbacks and feature flags. The configured extraction timeout is not visibly wired into the Groq call. Resume analysis uses Supabase service credentials and document parsers; the URL-based analysis path requires explicit SSRF review and allowlisting.

## Contract drift

The most significant direct drift is `ranking_score`: the engine comments describe it as never displayed, the schema includes it, the route populates it, and the verification script asserts it should be absent. Migration verification similarly expects 014 while 015 is present. These inconsistencies make automated acceptance checks unreliable.

## Findings

| ID | Severity | Finding |
|---|---|---|
| INT-01 | P1 | Ranking-score visibility contract conflicts across engine comments, schema, route, frontend, and verification. |
| INT-02 | P1 | Offline evaluation does not measure the extractor used by production ingestion. |
| INT-03 | P1 | LLM extraction timeout configuration is not visibly connected to provider call. |
| INT-04 | P1 | Resume-analysis URL path needs SSRF boundary verification. |
| INT-05 | P2 | Interaction events are fire-and-forget with no user-visible delivery telemetry. |
| INT-06 | P2 | Refresh exposure analytics differ from GET exposure analytics. |
| INT-07 | P2 | Frontend uses `any` at most cross-system boundaries. |
| INT-08 | P3 | Shared role/taxonomy contract is absent; frontend and backend duplicate classification logic. |

## Integration acceptance criteria for Phase 1

Choose and document whether ranking score is a public field. Update schema, route, frontend, and verification together. Make evaluator use the same extraction adapter as ingestion. Add contract tests for recommendation response, interaction payload, auth failures, stale-listing lifecycle, and explanation grounding.
