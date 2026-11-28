# Scraping and Freshness Audit

**Phase:** Zero, read-only
**Evidence basis:** Scraper orchestrator, active source adapters, extractor paths, freshness service, scheduler, and internship lifecycle fields.

## Executive assessment

The scraping subsystem intentionally uses three active sources: Internshala, Unstop, and Shine. LinkedIn, Indeed, Naukri, Wellfound, and Freshersworld are documented as disabled for anti-bot, legal, or registration reasons. The pipeline is sensibly staged as scrape, clean, extract skills, fingerprint, store, and separate embedding. The principal correctness issue is stale-listing detection: closure checks are conservative and bounded, so many expired listings remain active when source pages do not expose explicit markers or requests are blocked.

## Pipeline architecture

`ScraperOrchestrator.scrape_all()` runs source fetches in parallel with `MAX_WORKERS=3`, cleans results outside the database session, loads existing hashes once, and serializes database writes. Each source failure is isolated. Per-listing exceptions trigger rollback before processing the next listing, avoiding a poisoned SQLAlchemy session.

Embedding is deliberately excluded from ingestion and delegated to a separate pipeline. Recommendation refresh is also excluded from scraping and triggered by API workflows. These separations reduce scraper latency and avoid mixing network, ML, and recommendation workloads.

## Active sources

Internshala uses Playwright and category URLs, Unstop uses a public JSON endpoint with multiple domains/pages, and Shine uses BeautifulSoup with selector fallbacks. Coverage is therefore dependent on source HTML/API stability and the configured search categories. Disabled platforms are honestly documented rather than represented as active coverage.

## Deduplication and freshness

Listings are fingerprinted using title, company, and location. Existing listings are updated with mutable data and reactivated on successful re-scrape. This makes a successful source observation strong positive freshness evidence.

The freshness service checks only listings at least two days old, limits each run to 50 checks, and waits 24 hours before rechecking a listing. It retires only for HTTP 404/410 or explicit closed-language markers. It intentionally does not retire for 403, 429, 5xx, generic redirects, or request failures.

## Root cause analysis: expired/stale internships

The stale behavior is not caused by one missing boolean; it follows from the interaction of several design choices. First, the scraper only updates listings it sees again and does not infer closure from absence in a later scrape. Second, the checker requires strong proof and treats blocked or generic responses as inconclusive. Third, only 50 candidates are checked per run and each candidate is rechecked no more than once per 24 hours. Fourth, many job boards expose closure state through JavaScript, login walls, redirects, or generic opportunity pages that do not contain the configured markers. Finally, a source can stop returning a listing without the system interpreting that absence as closure.

Therefore an expired internship can remain active when its source silently removes it, the checker receives a 403/429/5xx, the page lacks one of the exact markers, or it is waiting in the bounded recheck queue. This is a conservative false-negative freshness policy: it avoids incorrectly hiding real opportunities at the cost of stale active records.

## Skill extraction

The orchestrator uses `app.scraper.utils.extractor.SkillExtractor`, while offline evaluation uses `LLMSkillExtractor`. This means evaluation does not measure the production ingestion path. The scraper extractor's documentation says the LLM is used when fewer than three skills are found, while code returns early at two or more skills. Its LLM output is lowercased but not visibly normalized through the canonical taxonomy before persistence. This can create stored skill strings that the recommendation engine cannot consistently ground.

The orchestrator also does not set the `skills_extracted` flag to true after successful extraction, so that lifecycle indicator cannot be trusted.

## Scheduler and operational behavior

The scheduler is process-local and uses a threading lock. It is not a distributed job coordinator. Multiple API workers may each start a scheduler unless deployment topology prevents it. The scheduler also performs refresh behavior inline after scraping according to the static inspection summary, increasing the risk that a long run occupies the scheduler thread.

## Findings

| ID | Severity | Finding |
|---|---|---|
| SCR-01 | P1 | Expired jobs are not retired based on source absence; stale listings can remain active indefinitely. |
| SCR-02 | P1 | Conservative checker treats blocked/generic responses as inconclusive, with no secondary source-state strategy. |
| SCR-03 | P1 | Production ingestion extractor differs from offline evaluation extractor. |
| SCR-04 | P1 | Scraper LLM output is not clearly taxonomy-grounded before storage. |
| SCR-05 | P2 | `skills_extracted` remains false because orchestrator does not set it. |
| SCR-06 | P2 | Bounded 50-item/24-hour checking creates a freshness backlog. |
| SCR-07 | P2 | Process-local scheduler can duplicate work in multi-worker deployment. |
| SCR-08 | P3 | Exact closed markers are brittle against source wording and client-rendered pages. |
| SCR-09 | P3 | Fingerprinting on title/company/location can merge distinct reposts or split changed listings. |

## Phase 1 direction

Instrument per-source scrape omission rates, record checker response classes, ground all extracted skills, align evaluation with production, and define an explicit policy for repeated absence. Do not immediately retire on one missed scrape; use a source-specific consecutive-miss threshold and preserve audit metadata.
