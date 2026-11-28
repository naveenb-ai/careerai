# Frontend Audit

**Phase:** Zero, read-only
**Evidence basis:** React/TypeScript internship page, API client, auth storage, interaction services, and recommendation response usage.

## Executive assessment

The frontend has a clear recommendation-first flow and uses server-authoritative recommendation data rather than rendering a stale cached snapshot. It supports refresh, filters, search, save/unsave, external apply navigation, dismissal, explanation loading, and skill-gap navigation. The main risks are browser storage of bearer tokens, fire-and-forget interaction logging, duplicated role/category keyword logic, loose `any` typing at API boundaries, and user-facing placeholder behavior.

## Recommendation journey

On mount, `Internships.tsx` loads recommendations, saved applications, and stats in parallel. Recommendation results are filtered for required identifiers and application URLs. The component explicitly removes `cached_recs` and does not fall back to a persisted snapshot when the API fails, which prevents displaying jobs whose active state has changed.

Refresh calls the recommendation refresh endpoint, updates the session ID, triggers an agent event, reloads recommendations, and refreshes stats. The UI has loading, success, error, and retry states. The backend refresh endpoint's delete-before-rebuild behavior remains an availability risk outside the component.

## Interaction and personalization contract

The frontend sends job-viewed, clicked, saved, and dismissed events with session ID, surfaced rank, and score-at-time context when available. The interaction service is fire-and-forget, so a failed event does not block navigation or saving. This is appropriate for UX but means analytics loss is silent unless the service reports telemetry.

Dismissal removes the card locally and logs `job_dismissed`; recommendation-engine hard suppression will apply only if the backend event is successfully persisted. The frontend does not wait for dismissal confirmation before removing the item, which is a good immediate UX but should display or retry a failed event if durable suppression is a product requirement.

## Score usage

Cards display `match_percentage`. Event context uses `ranking_score` when present, otherwise the display match. This is consistent with the backend's persisted ordering model, but the API contract currently exposes ranking score despite the stated non-display invariant. Search results use a separate server `search_scores` mapping and default to zero when no recommendation exists.

## Authentication and storage

The axios interceptor reads the bearer token from localStorage, and login stores it there. A 401 response removes the token and redirects to login. This is simple and common, but localStorage makes tokens accessible to JavaScript running in the origin. A hardened production design should consider secure, HttpOnly, SameSite cookies or a documented threat-model exception with strong XSS controls.

## UI logic and duplication

Role detection and category filtering use hardcoded frontend keyword maps. The backend has its own role/domain inference, so labels can disagree with authoritative backend analysis. The page also contains hardcoded source logo mappings and default strings such as `Company`, `Position`, `Remote`, `Competitive`, and `Recently` when fields are absent.

The card uses `alert()` and `window.confirm()` for important workflows, including apply closure reporting and explanation failures. The learning-resource action explicitly says resources are coming soon, indicating an unfinished feature path.

## Error and type safety

Many API objects are typed as `any`, and several catch blocks intentionally ignore errors. This allows backend/frontend contract drift to compile unnoticed. Recommendation response, interaction payload, application response, and search result shapes should have shared or generated schemas.

## Findings

| ID | Severity | Finding |
|---|---|---|
| FE-01 | P1 | Bearer JWT is stored in localStorage, increasing XSS impact. |
| FE-02 | P1 | Interaction logging is fire-and-forget with no visible retry/telemetry path. |
| FE-03 | P1 | Frontend role/category keyword maps can disagree with backend authoritative classification. |
| FE-04 | P2 | API boundaries use many `any` types, hiding schema drift. |
| FE-05 | P2 | Empty catch blocks suppress search, stats, and save failure details. |
| FE-06 | P2 | Dismissal removes a card before durable event success is known. |
| FE-07 | P3 | Hardcoded source logos and fallback display values need centralized configuration. |
| FE-08 | P3 | `alert`/`confirm` and “coming soon” learning action are placeholder UX. |
| FE-09 | P3 | `cached_recs` is removed but legacy storage behavior remains in the code path. |

## Strengths

The page avoids stale recommendation snapshots, offers clear loading and refresh states, preserves optimistic save UX with rollback, includes exposure context for behavior analytics, and displays persisted matched/missing skills consistently with recommendation scores.
