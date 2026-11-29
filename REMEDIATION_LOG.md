# Remediation Log

## Context
This project went through a structured audit (see AUDIT.md) followed by a prioritized remediation plan. Each step below was implemented and reviewed for correctness before moving to the next. Do not skip ahead or batch future steps — verify each one individually with real evidence (diffs, test output, before/after data) before marking it done.

## Step 1: Quorum-based internship closure [DONE]
- Problem: any single user could deactivate any internship listing with no checks.
- Fix: added InternshipClosureReport model, REPORT_CLOSURE_QUORUM config (default 3), migration 016.
- Verified: 3 passing tests (single report doesn't close, 3 distinct reports close, duplicate report is no-op).
- Known follow-up: frontend Internships.tsx still expects old response shape (status: "closed"); needs updating when frontend work begins, to key off `quorum_met` instead.

## Step 2: Resume analysis observability [DONE]
- Added structured logger.info("resume_analysis.quality_log", ...) in ResumeAnalyzer.process_resume.
- Logs: extracted_text_length, sections_detected, skill_count_extracted, experience_rows_created/with_dates, project_rows_created/with_technologies, embedding_input_source, processing_duration_ms, exception.
- No new DB table, no behavior change — pure logging.
- Confirmed via logs that before Step 3, experience_rows_with_dates and project_rows_with_technologies were always 0, and embedding_input_source was always "skills_only".

## Step 3: Experience/Project data enrichment [DONE, pending broader resume testing]
- Problem: upload path never populated Experience.start_date/end_date or Project.technologies, zeroing ranking depth signals for all uploaded (non-builder) resumes.
- Fix: added _parse_experience_dates (dateutil-based, regex-matched ranges, returns None on failure rather than guessing) and _extract_project_technologies (uses SkillExtractor against canonical skill_taxonomy) in resume_analyzer.py. Both wired directly into _persist via explicit field assignment.
- Verified: unit tests pass (4/4). Verified parsing logic against all 6 fixture resumes in test_resumes/ directly (not via full HTTP pipeline, since local env couldn't run the server) — 5/6 resumes now get real dates, 6/6 get real technologies, versus 0/6 before.
- OPEN: not yet tested against non-fixture, real-world-sourced resumes (different layouts, non-US formats, scanned PDFs). This must happen before Step 3 is considered fully verified at a population level, not just on curated test fixtures.
- OPEN: not yet tested through the full HTTP upload -> background task -> DB persistence pipeline end-to-end; only the parsing functions themselves were verified directly.

## Steps 4-7: claimed complete by a prior batch run, NOT YET INDIVIDUALLY VERIFIED
These were reported as done in a single batch without diffs or test evidence and must each be reviewed the same way Steps 1-3 were — one at a time, with diffs, test output, and before/after evidence — before being trusted:
- Step 4: PDF/DOCX extraction hardening (pdfplumber word reconstruction + normalization) — HIGH RISK, rewrites core extraction algorithm, needs careful review.
- Step 5: Skill taxonomy expansion (replaced 35-word dict with skill_taxonomy.py canonical dict + aliases) — NOTE: this affects scoring; check whether existing cached Recommendation rows need recomputation against the new taxonomy.
- Step 6: (if separately tracked) any other item from the original audit priority list not yet covered.
- Step 7: UI fake-completion fix (polling instead of fixed 3s timeout) — need to confirm backend actually exposes a status endpoint to poll against; frontend-only "polling" against nothing is not a real fix.

## Ground rules for continuing
- One step at a time. No batching.
- Every claimed fix needs: a diff, test output (real, executed, pasted raw), and where applicable a before/after comparison using real data, not synthetic examples alone.
- Flag any change that affects data already in the database (e.g. skill taxonomy change affecting cached recommendations) rather than assuming new code alone fixes historical data.
- Do not guess or default values when parsing fails — null is always safer than wrong data, consistent with Step 3's approach.

## Post-remediation fix: Alembic migration branch divergence
- Discovered when the running app threw UndefinedColumn errors for processing_failed/failure_detail despite the migration file existing and being committed.
- Root cause: migrations 015→016 and 017→018 were written by different sessions, both branching off migration 014 independently, creating two divergent heads. Neither 016 nor 018 had ever actually been applied to the real database — only their files existed.
- Fix: manually authored a merge migration (019_merge_heads.py) with down_revision as a tuple of both heads, since `alembic merge`'s auto-generator failed (missing alembic/script.py.mako template).
- Lesson: any session adding a migration must run `alembic heads` first to confirm a single head before setting down_revision. Also: a migration file existing and being tested is not the same as it being applied to the actual running database — always confirm with `alembic current` after adding one.
- Separate, pre-existing, unrelated issue noted but not fixed: `users.id` (integer) being compared against a string JWT subject causes an intermittent `operator does not exist` error in get_current_user — needs investigation later.

## Update: integer/varchar auth bug (previously logged as "pre-existing, unrelated")
- Root cause confirmed: get_current_user in dependencies.py compared User.id (integer) against the JWT "sub" claim (always a string), causing UndefinedFunction errors.
- This was NOT a separate cosmetic bug — it was the actual root cause of the Playwright UI audit's "P0 #1 CORS failure" on /api/applications. The exception escaped before FastAPI's CORS middleware could attach headers, making a 500 look like a CORS block in the browser.
- Fix: cast to int(user_id) before the query, with try/except for malformed tokens falling back to 401 instead of 500.
- Verified live: /api/applications returns 200 with real data and correct CORS headers post-fix.
- Lesson: a browser "CORS error" with no visible network 4xx/5xx is often a masked 500 from an exception thrown before CORS headers attach — check the server's own logs before touching CORS config.