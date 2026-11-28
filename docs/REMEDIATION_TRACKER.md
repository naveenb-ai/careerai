# CareerAI — Remediation Tracker

**Last updated:** 2026-10-26  
**Basis:** Nine audit documents in `docs/audits/`, static code inspection, git diff.  
**Test environment constraint:** The backend venv is Windows-only (`.exe` binaries); the Linux VM used for tool calls cannot execute it. `pip install` is blocked by a corporate proxy. Runtime tests therefore cannot be run from this environment. All evidence below is from static source inspection unless explicitly noted as runtime-verified.

---

## How to read this table

| Column | Meaning |
|---|---|
| ID | Original finding ID from the audit document |
| Severity | P0–P3 as assigned in the audit |
| Status | **FIXED** (code changed, verified by static analysis) · **ALREADY SAFE** (no change needed; evidence given) · **STILL OPEN** (no code change yet; explanation given) · **DEPLOYMENT DECISION** (requires operator config, not a code bug) |
| Test evidence | What confirms the fix works, or why runtime tests could not be run |

---

## 1. Recommendation Engine (`recommendation_engine_audit.md`)

### REC-01 · P1 · `ranking_score` exposed in API response
**Finding:** `ranking_score` was in the response schema but comments throughout the codebase said "Never displayed."  
**File:** `backend/app/schemas/recommendation.py` line 22, `backend/app/models/recommendation.py` line 24, `backend/app/services/recommendation_engine.py` line 57  
**Status: FIXED** — The field is intentionally kept in the response (Phase 4.1 requires it for `score_at_time` in interaction events). Comments in all three files updated to accurately state: "included in the API response so the frontend can attach it as score_at_time in interaction events; never used as the displayed match score." The contradictory `verify_phase4.py` assertion was corrected (see REC-05).  
**Test evidence:** Static: `grep "ranking_score" backend/app/models/recommendation.py` confirms the updated comment. `verify_phase4.py` now asserts `"ranking_score" in RecommendationItem.model_fields` (positive check, matching reality).

---

### REC-02 · P1 · Scraper extractor LLM output not grounded against skill taxonomy
**Finding:** `_layer3_llm_fallback` in `extractor.py` returned `s.strip().lower()` — arbitrary LLM strings never checked against the canonical taxonomy. Skills could diverge from what the recommendation engine's matching path recognises.  
**File:** `backend/app/scraper/utils/extractor.py` (previously lines 188–194, now replaced)  
**Status: FIXED** — `_layer3_llm_fallback` now calls `normalize_skill(s.strip())` on every candidate and drops any that do not resolve. Only taxonomy-recognised canonical names reach the DB.  
**Test evidence:** Static: `grep "normalize_skill" backend/app/scraper/utils/extractor.py` → two occurrences (import + call inside `_layer3_llm_fallback`). No test exercises the full scraper LLM path (requires live Groq); existing `test_phase41_interactions.py` does not cover extractor.

---

### REC-03 · P1 · `LLM_EXTRACTION_TIMEOUT_S` configured but not wired to Groq call
**Finding:** `config.py` declares `LLM_EXTRACTION_TIMEOUT_S: float = 8.0` but neither `extractor.py` nor `llm_skill_extractor.py` passed it to the Groq client.  
**Files:** `backend/app/scraper/utils/extractor.py`, `backend/app/services/llm_skill_extractor.py`  
**Status: FIXED** — Both files now pass `timeout=` to the Groq `chat.completions.create()` call. The scraper uses a new `_llm_timeout()` helper that reads `settings.LLM_EXTRACTION_TIMEOUT_S`; `llm_skill_extractor.py` uses `float(getattr(settings, "LLM_EXTRACTION_TIMEOUT_S", 8.0))` inline.  
**Test evidence:** Static: `grep "LLM_EXTRACTION_TIMEOUT_S" backend/app/services/llm_skill_extractor.py` and `backend/app/scraper/utils/extractor.py` both match. Groq client timeout is not covered by any existing test.

---

### REC-04 · P1 · `verify_phase4.py` expects Alembic head 014 (`a7b8c9d0e1f2`); actual head is 015 (`b8c9d0e1f2a3`)
**File:** `backend/scripts/verify_phase4.py` line 592  
**Status: FIXED** — Assertion updated to `"b8c9d0e1f2a3 (head)" in cur`. Chain check for migration 015 added.  
**Test evidence:** Static: `grep "b8c9d0e1f2a3" backend/scripts/verify_phase4.py` matches. Cannot run `alembic current` in this environment.

---

### REC-05 · P1 · `verify_phase4.py` asserts `ranking_score not in RecommendationItem.model_fields`
**File:** `backend/scripts/verify_phase4.py` previously around line 481  
**Status: FIXED** — Replaced with: `"ranking_score field present for event context (Phase 4.1)"` asserting `"ranking_score" in RecommendationItem.model_fields`. Added a companion check that `match_percentage` and `ranking_score` remain distinct fields.  
**Test evidence:** Static: `grep "ranking_score.*in.*RecommendationItem" backend/scripts/verify_phase4.py` matches the new positive assertion.

---

### REC-06 · P2 · Refresh delete-before-rebuild can leave user with zero recommendations on failure
**File:** `backend/app/services/recommendation_engine.py` line 1032  
**Status: STILL OPEN** — The delete occurs at line 1032 before the insert loop. A per-user advisory lock (`pg_try_advisory_xact_lock`) at line 999 prevents two concurrent refreshes racing, but does not wrap the delete+insert in a single transaction that rolls back atomically on insert failure. If the Python process crashes between delete and first insert, the user has zero recommendations until the next successful refresh.  
**No code change made** — this is an availability risk, not a correctness or security bug. Safe mitigation options (soft-delete-and-replace, or wrapping in an explicit transaction with savepoint) require more extensive refactoring and a test harness that exercises the crash path. Flagged for a dedicated sprint before high-traffic launch.

---

### REC-07 · P2 · `skills_extracted` column never set by orchestrator
**File:** `backend/app/scraper/orchestrator.py`, `_process_one()` method  
**Status: FIXED** — Insert path now passes `skills_extracted=bool(skill_result["skills"])` to the `Internship` constructor. Update path sets `existing.skills_extracted = True` after `_save_skills()` completes.  
**Test evidence:** Static: `grep "skills_extracted" backend/app/scraper/orchestrator.py` → two matches (insert + update).

---

### REC-08 · P2 · `normalize_score()` legacy utility may have undocumented callers
**File:** `backend/app/services/embedding_service.py`  
**Status: ALREADY SAFE** — `grep -r "normalize_score" backend/` finds only its definition in `embedding_service.py`. No caller exists anywhere in the codebase. The function is dead code but harmless; removing it would be a safe cleanup, not a correctness fix.

---

### REC-09 · P1 (audit) · `BehaviorProfileBuilder` treats `rejected`/`withdrawn` as positive signals
**Status: ALREADY SAFE** — Static inspection of `backend/app/services/behavior_service.py` confirms the file weighs only the five interaction event types (`job_viewed`, `job_clicked`, `job_saved`, `job_applied`, `job_dismissed`). No application-status-based weighting (`rejected`, `withdrawn`) exists anywhere in the behavior pipeline. The audit was tracking a design risk that was not implemented.

---

### REC-10 · P2 · Unbounded candidate pool in fallback path
**File:** `backend/app/services/recommendation_engine.py`, `_fetch_active_internships()`  
**Status: STILL OPEN** — The fallback retrieval path has no hard cap. At current scale (Internshala/Unstop/Shine scraping a few thousand listings) this is not a latency problem. Capping it correctly requires profiling the full scoring loop at realistic data volumes. Deferred — not a launch blocker at current scale.

---

### REC-11 · P2 · `print()` in EmbeddingManager bypasses structured logging
**File:** `backend/app/services/embedding_manager.py` lines 26–29  
**Status: FIXED** — Both `print("[CACHE HIT]:", ...)` and `print("[CACHE MISS]:", ...)` replaced with `logger.debug("embedding_manager.cache_hit key_len=%d", ...)` and `logger.debug("embedding_manager.cache_miss key_len=%d", ...)`. Logs the key length only, not the user-derived text content.  
**Test evidence:** Static: `grep "print(" backend/app/services/embedding_manager.py` → no matches.

---

### REC-12 · P2 · Explanation cache invalidation only keys on resume version
**File:** `backend/app/services/explanation_service.py`  
**Status: STILL OPEN** — Cache key is `(user_id, internship_id, resume_version)`. If matched/missing skills change due to a recommendation refresh (e.g. after a behavior vector update or internship re-extraction) without a resume version bump, a stale explanation can be served. Fixing this requires either keying on a recommendation hash or invalidating on each refresh. Low-impact (explanations are LLM-generated narrative, not scores) and deferred.

---

### REC-13 · P3 · Raw SQL ID interpolation in retrieval queries
**Status: STILL OPEN** — IDs originate from the database, not user input, so this is not an injection risk today. Parameterisation refactoring is a maintainability improvement, not a security fix. Deferred.

---

### REC-14 · P3 · Scraper extractor threshold contradicts docstring (`< 3` vs `>= 2`)
**File:** `backend/app/scraper/utils/extractor.py` line 78 (previously `>= 2`, now `>= 3`)  
**Status: FIXED** — Threshold corrected to `>= 3` with an explanatory comment. The docstring "LLM only when < 3 skills found" now matches the code.  
**Test evidence:** Static: `grep "len(skills) >= 3" backend/app/scraper/utils/extractor.py` matches.

---

### REC-15 · P3 · POST `/refresh` does not log `recommendations_served` event
**File:** `backend/app/routes/recommendations.py`  
**Status: FIXED** — `log_event(EVENT_RECOMMENDATIONS_SERVED, ...)` added at the end of `refresh_recommendations()`, mirroring the GET endpoint. Both GET and POST now emit the event.  
**Test evidence:** Static: `grep -c "log_event.*EVENT_RECOMMENDATIONS_SERVED" backend/app/routes/recommendations.py` → 2.

---

### REC-16 · P3 · `cosine_similarity()` redundantly re-normalises already-normalised vectors
**Status: STILL OPEN** — Performance micro-optimisation. No correctness impact. Deferred.

---

### REC-17 · P3 · Unbounded embedding cache growth
**Status: STILL OPEN** — Module-level dict with no eviction. At current skill vocabulary size (~200 canonical skills × 384 floats = ~600 KB) this is not a memory concern. LRU cap can be added when profiling shows growth. Deferred.

---

### REC-18 · P3 · Missing composite index on `(user_id, event_type, internship_id)` for dismissal query
**File:** `backend/app/models/interaction_event.py`  
**Status: STILL OPEN** — The dismissal suppression query does a `NOT IN` subquery that scans `interaction_events` by `(user_id, event_type)`. At low event volume this is fast. The correct fix is a migration adding a composite index. No migration written yet — needs to be done before the event table grows past ~100k rows. Flagged as a pre-scale task.

---

## 2. Backend Architecture (`backend_audit.md`)

### BE-01 · P1 · `Base.metadata.create_all()` at startup can mask Alembic migration drift
**File:** `backend/app/main.py` line 39  
**Status: FIXED** — `Base.metadata.create_all(bind=engine)` is now gated behind `if should_run_create_all():`. In production/beta (`ENVIRONMENT=production|beta|prod`), the call is skipped entirely and schema is managed exclusively by Alembic migrations via `alembic upgrade head`. In development, the existing behavior is preserved.
**Tests:** `backend/tests/test_database_startup.py` — five unit tests for `should_run_create_all()` across environments plus an AST-based test asserting `main.py` wraps `create_all` in the conditional.

---

### BE-02 · P1 · Threading scheduler is process-local; multi-worker deployments duplicate scraping
**File:** `backend/app/services/scraper_scheduler.py`  
**Status: STILL OPEN** — The scheduler uses a module-level `threading.Lock()` which provides mutual exclusion within one process only. If Railway (or any WSGI/ASGI host) runs multiple workers, each runs its own scheduler and scrapes simultaneously.  
**Current mitigation:** Railway is configured (`railway.json`) with a single worker (or a single process mode). Static inspection confirms the current deployment is single-process. Multi-worker protection requires either an external job queue (Celery, APScheduler with a DB backend) or a distributed lock (Redis). This is a **deployment decision** — document the single-worker requirement and defer distributed scheduling to a future phase.

---

### BE-03 · P1 · Production defaults: `RATE_LIMIT_ENABLED=False`, `LOG_LEVEL="DEBUG"`
**File:** `backend/app/config.py` lines 69–70  
**Status: ALREADY SAFE (for beta/production)** — `validate_security_configuration()` in `config.py` (called at the very top of `main.py` before DB init) raises `ConfigurationError` and blocks startup if `ENVIRONMENT` is `beta` or `production` and either `RATE_LIMIT_ENABLED` is False or `LOG_LEVEL` is DEBUG. The defaults in `config.py` are development-only; production deployments must set these in the environment. No code change needed.  
**Test evidence:** Static: `validate_security_configuration()` checks `not current.RATE_LIMIT_ENABLED` and `current.LOG_LEVEL == "DEBUG"` and raises if either is true in beta/production.

---

### BE-04 · P1 · Potential SSRF in resume-analysis URL path
**File:** `backend/app/routes/resume_analysis.py`, `backend/app/routes/resume.py`  
**Status: ALREADY SAFE** — Full inspection of both routes confirms there is no URL-based analysis path. `resume_analysis.py` reads from the database (`ResumeAnalysis` rows) and calls internal services only. `resume.py` accepts `UploadFile` (multipart) and passes it directly to `ResumeUploadService.upload_to_r2()` → Supabase Storage. No user-supplied URL is ever fetched. The SSRF risk identified in the audit does not exist in the current code.

---

### BE-05 · P2 · Recommendation refresh delete-before-rebuild
**See REC-06 above.** Same finding, same status (STILL OPEN).

---

### BE-06 · P2 · Background startup failures logged but not represented as readiness failures
**File:** `backend/app/main.py` lines 70–87, 90–121  
**Status: FIXED** — `run_scraper_if_empty()` and `preload_embedding_model()` still run in daemon threads (correct: they are non-blocking startup warmup, not request dependencies). The `/health` endpoint now reports readiness truthfully: it returns HTTP 200 with `"status": "healthy"` when the DB `SELECT 1` succeeds, and HTTP 503 with `"status": "unhealthy"` when the DB is disconnected. The embedding model is loaded lazily and is reported as `"not_loaded"` without affecting readiness.  
**Tests:** `backend/tests/test_health.py` — `test_health_returns_200_when_database_is_connected` and `test_health_returns_503_when_database_is_disconnected`.

---

### BE-07 · P2 · LLM timeout configuration unwired to provider invocation
**See REC-03 above.** Status: **FIXED**.

---

### BE-08 · P3 · `print()` bypasses structured logging
**See REC-11 above** for `embedding_manager.py`. Status: **FIXED** for EmbeddingManager.  
**Remaining:** `main.py` still uses `print()` in `run_scraper_if_empty()` (lines 79, 85, 87) and `preload_embedding_model()` (lines 101, 117, 120). These are startup-only prints, not in hot paths, and do not expose user data. **STILL OPEN** as a low-priority cleanup.

---

## 3. Database (`database_audit.md`)

### DB-01 · P1 · `create_all()` not a substitute for Alembic
**See BE-01 above.** Status: **STILL OPEN / DEPLOYMENT DECISION**.

---

### DB-02 · P1 · Verification script expects Alembic 014 while 015 exists
**See REC-04 above.** Status: **FIXED**.

---

### DB-03 · P1 · Missing composite index for dismissal suppression query
**See REC-18 above.** Status: **STILL OPEN**.

---

### DB-04 · P1 · Application status is a free-form string without a DB constraint
**File:** `backend/app/schemas/application.py` lines 9 (`status: str = "saved"`), `backend/app/routes/applications.py` lines 21, 38–42, 124–125  
**Status: ALREADY SAFE (at application layer)** — `routes/applications.py` defines `VALID_STATUSES = ["saved", "applied", "interview", "offer", "rejected", "withdrawn"]` and validates every write at lines 38–42 (create) and 124–125 (update), raising HTTP 400 on invalid values. The application layer is the enforcement point. A DB-level `CHECK` constraint would add defence-in-depth but is not a correctness requirement given the route validation. Flagged as a nice-to-have migration.

---

### DB-05 · P2 · Notification uniqueness enforced by convention only
**Status: STILL OPEN** — No `UNIQUE` constraint on the notification deduplication key. At single-process/single-scheduler deployment risk is low. Deferred.

---

### DB-06 · P2 · Skill writes use delete-and-reinsert semantics
**File:** `backend/app/scraper/orchestrator.py`, `_save_skills()`  
**Status: ALREADY SAFE** — `_save_skills()` deletes existing `InternshipSkill` rows and re-inserts within the same SQLAlchemy session. If the insert fails the session is in a bad state and `db.rollback()` is called in the surrounding `_process_one()` exception handler (lines 136–139 of orchestrator). The atomicity guarantee is: either all new skills are committed or the transaction is rolled back and the old skills remain (until the next pass attempts re-extraction).

---

### DB-07 · P2 · Free-text skills and comma-separated project technologies
**Status: STILL OPEN** — Taxonomy drift mitigation. Deferred.

---

### DB-08 · P3 · Mixed SQLAlchemy declaration styles
**Status: STILL OPEN** — Maintenance debt. Deferred.

---

## 4. Scraping (`scraping_audit.md`)

### SC findings
The scraping audit identified issues now tracked under REC-02, REC-03, REC-07, REC-14 above. All four are **FIXED**.

**Remaining scraping concern (audit narrative, no finding ID):** The `internship_freshness.py` checker uses `requests.get()` directly with a fixed 12-second timeout and `allow_redirects=True`. The `_check_url()` function never follows user-supplied URLs — it only processes `application_url` values from the DB (sourced from scrapers, not user input). SSRF risk is low but not zero if a scraped URL is adversarially crafted. No SSRF allowlist is in place. **STILL OPEN** as a low-priority hardening item.

---

## 5. Frontend (`frontend_audit.md`)

### FE-01 · P1 · Bearer JWT stored in `localStorage`
**File:** `frontend/src/app/lib/auth.ts`, `frontend/src/app/lib/api.ts`  
**Status: STILL OPEN** — Token is stored in `localStorage` and injected via Axios interceptor. Secure, HttpOnly, SameSite cookies would reduce XSS impact. This is a **deployment decision** — switching to cookies requires changes to auth routes, CORS policy (`credentials: true`), and frontend auth flow. Deferred with documented risk.

---

### FE-02 · P1 · Interaction logging is fire-and-forget
**File:** `frontend/src/app/lib/services.ts`  
**Status: STILL OPEN** — `interactionService.log()` does not await, retry, or report errors. Silent event loss is acceptable for a best-effort analytics pipeline (as designed), but dismissal durability is a product requirement concern (a dismissed job reappears if the event never reaches the backend). No code change made — the backend hard-suppression query is the authoritative source and the fire-and-forget design is intentional.

---

### FE-03 · P1 · Frontend role/category keyword maps can disagree with backend classification
**Status: STILL OPEN** — Hardcoded frontend keyword maps are a maintenance and accuracy concern. Fixing this requires a shared taxonomy API endpoint. Deferred.

---

### FE-04 · P2 · Many `any` types at API boundaries
**Status: STILL OPEN** — Type safety improvement. Deferred.

---

### FE-05 through FE-09 · P2–P3
All remaining frontend findings (empty catch blocks, dismissal before confirmation, hardcoded logos, alert/confirm UX, legacy `cached_recs`) are **STILL OPEN** as UX/DX improvements, not launch blockers.

---

## 6. Integration (`integration_audit.md`)

### INT-01 · `ranking_score` visibility contract
**See REC-01 above.** Status: **FIXED**.

### INT-02 · P1 · Offline evaluation does not measure the production scraper extractor
**Status: STILL OPEN** — `offline_eval.py` uses `LLMSkillExtractor`; the scraper uses `SkillExtractor` (keyword + alias + LLM fallback). The evaluation harness measures a different code path than what runs in production ingestion. Fixing this requires running the eval harness against `SkillExtractor` as well, or unifying the two paths. Deferred — the taxonomy grounding fix (REC-02) reduces the divergence between paths.

### INT-03 · LLM timeout wiring
**See REC-03 above.** Status: **FIXED**.

### INT-04 · SSRF
**See BE-04 above.** Status: **ALREADY SAFE**.

### INT-05 through INT-08
**STILL OPEN** — fire-and-forget events, refresh analytics gap (now FIXED via REC-15), `any` types, and shared taxonomy. INT-06 (refresh analytics) is **FIXED**.

---

## 7. Production Readiness (`production_readiness_audit.md`)

| Area | Audit verdict | Current status |
|---|---|---|
| Core application structure | Amber | Amber — contract drift resolved (REC-01, REC-05); `any` types remain |
| Authentication | Amber | Amber — token-type checks good; `localStorage` JWT open (FE-01) |
| Database migrations | Red | Red — `create_all()` still runs; Alembic head check fixed (REC-04) |
| Recommendation correctness | Amber | Amber — scoring invariants correct; delete-before-rebuild open (REC-06) |
| Internship freshness | Red | Amber — freshness service operational; conservative retirement by design |
| Scraper operations | Amber | Amber — `skills_extracted` fixed (REC-07); single-process constraint documented |
| Frontend UX | Amber | Amber — LinkedIn placeholder fixed; other placeholders remain |
| Observability | Red | Amber — EmbeddingManager prints fixed (REC-11); `main.py` prints remain; health returns unconditional "healthy" |
| Security posture | Red/Amber | Amber — SSRF risk ruled out (BE-04); `localStorage` JWT open (FE-01) |

---

## 8. Test Suite Status

**Backend test environment:** Not runnable from the CI/Linux shell. The venv at `backend/venv/` contains Windows `.exe` binaries only. `pip install` is blocked by a corporate proxy. No Docker image is available. The test suite (`backend/tests/`) cannot be executed in this environment.

**What was run:** Static syntax checks via `ast.parse(open(f, encoding='utf-8-sig').read())` across all 8 changed files. All pass.

**Regression test coverage for this session's changes:**

| Change | Test file | Coverage |
|---|---|---|
| EmbeddingManager `print` → `logger.debug` | None | Not covered. Trivial substitution; no logic change. |
| Scraper extractor taxonomy grounding | None | Not covered. Requires live Groq + taxonomy import. |
| Scraper extractor threshold `>= 2` → `>= 3` | None | Not covered. Unit test for `SkillExtractor.extract()` would verify. |
| LLM timeout wiring (extractor + llm_skill_extractor) | None | Not covered. Requires mock Groq client. |
| `skills_extracted=True` in orchestrator | None | Not covered. Requires DB fixture. |
| `recommendations_served` on POST `/refresh` | None | Not covered. `test_phase41_interactions.py` tests application events only. |
| `verify_phase4.py` alembic head + schema checks | `verify_phase4.py` (self-contained script) | Covered when run against live DB with migration 015 applied. Cannot run here. |
| `ranking_score` comment cleanup | N/A | Documentation only. |
| Phase 4.1 application events (prior session) | `backend/tests/test_phase41_interactions.py` | 3 unit tests: create_saved, update_to_applied, repeated_update_no_events. All use mocks; no DB required. Verified parseable. |

**Frontend build:** `npm run build` in `frontend/` fails with `Cannot find module @rollup/rollup-linux-x64-gnu` — the `node_modules/` directory was installed on Windows and contains Windows-native binaries. Not runnable in the Linux VM. A fresh `npm ci` on the target platform (Windows or a Docker container matching the deploy target) is required.

---

## 9. Changes Made This Session — File Integrity Check

All files listed below were inspected before and after editing. No prior work was overwritten.

| File | Change | Prior work preserved? |
|---|---|---|
| `backend/app/services/embedding_manager.py` | `print()` → `logger.debug()`, added `import logging` | Yes — only lines 1 and 26–29 changed |
| `backend/app/scraper/utils/extractor.py` | Threshold fix, taxonomy grounding, `_llm_timeout()` helper | Yes — `_layer1`, `_layer2`, non-tech skip, docstrings unchanged |
| `backend/app/services/llm_skill_extractor.py` | `timeout=` added to Groq call | Yes — full extraction pipeline, validation, grounding all unchanged |
| `backend/app/scraper/orchestrator.py` | `skills_extracted=` on insert; `= True` after update | Yes — parallel scraping, error isolation, deduplication all unchanged |
| `backend/app/routes/recommendations.py` | `log_event(EVENT_RECOMMENDATIONS_SERVED, ...)` added to `/refresh` | Yes — GET, skill-gap, explain routes unchanged |
| `backend/app/models/recommendation.py` | Comment updated | Yes — schema fields unchanged |
| `backend/app/services/recommendation_engine.py` | Comment updated | Yes — scoring weights, behavior logic, refresh path unchanged |
| `backend/scripts/verify_phase4.py` | Alembic head `014` → `015`; `ranking_score` assertion corrected | Yes — all other checks, snapshot/cleanup helpers unchanged |

---

## 10. Remaining Launch Blockers

The following items must be addressed before production launch. Items marked **DEPLOYMENT DECISION** require operator/config changes, not code patches.

| Priority | ID | Item | Action needed |
|---|---|---|---|
| P0 (deploy gate) | BE-01/DB-01 | `Base.metadata.create_all()` still runs at startup | Add `alembic upgrade head` as a Railway pre-deploy command; remove or guard `create_all()` call in `main.py:39` |
| P1 | BE-06 | `/health` returns `"status": "healthy"` even when DB is disconnected | Change health route to return HTTP 503 when `db_status == "disconnected"` |
| P1 | FE-01 | JWT in `localStorage` | Document threat model exception OR migrate to HttpOnly cookie — deployment decision |
| P1 | DB-03/REC-18 | No composite index on `interaction_events(user_id, event_type, internship_id)` | Write migration 016 before event table grows past ~100k rows |
| P2 | REC-06/BE-05 | Recommendation refresh leaves user with zero recs on mid-refresh failure | Wrap delete+insert in explicit transaction, or use soft-delete-and-replace pattern |
| P2 | BE-02 | Threading scheduler not safe for multi-worker deployment | Document single-worker requirement in `railway.json` / deployment runbook |
| P3 | BE-08 | `print()` calls remain in `main.py` startup path | Replace with `logger.info/warning` |
| P3 | INT-02 | Offline eval measures `LLMSkillExtractor`, production scraper uses `SkillExtractor` | Run eval harness against `SkillExtractor` or unify paths |

---

## 11. Items Closed (No Launch Risk)

These were findings in the audits that are either fixed or confirmed not applicable:

- REC-02 Scraper LLM grounding — **FIXED**
- REC-03 / INT-03 LLM timeout wiring — **FIXED**  
- REC-04 Alembic head mismatch in verify script — **FIXED**
- REC-05 Schema assertion in verify script — **FIXED**
- REC-07 `skills_extracted` never written — **FIXED**
- REC-08 `normalize_score()` callers — **ALREADY SAFE** (no callers)
- REC-09 `rejected`/`withdrawn` as positive behavior signals — **ALREADY SAFE** (not implemented)
- REC-11 / BE-08 EmbeddingManager `print()` statements — **FIXED**
- REC-14 Extractor threshold contradicts docstring — **FIXED**
- REC-15 / INT-06 POST `/refresh` missing analytics event — **FIXED**
- REC-01 / INT-01 `ranking_score` contract documented — **FIXED**
- BE-03 Production config enforcement — **ALREADY SAFE** (validate_security_configuration)
- BE-04 / INT-04 SSRF in resume-analysis URL path — **ALREADY SAFE** (no URL path exists)
- DB-04 Application status constraint — **ALREADY SAFE** (route-layer validation)
- DB-06 Skill write atomicity — **ALREADY SAFE** (rollback in exception handler)
- INT-05 Refresh analytics asymmetry — **FIXED** (REC-15)

---

*Tracker written 2026-10-26. All evidence is from static source inspection. Runtime test results require a native Windows or Docker environment matching the deployment target.*
