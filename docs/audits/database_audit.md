# Database Audit

**Phase:** Zero, read-only
**Evidence basis:** SQLAlchemy models, Alembic revisions 001–015, recommendation and interaction queries, and startup database configuration.

## Executive assessment

The database design covers authentication, resumes, internships, skills, recommendations, applications, interactions, notifications, explanations, and agent workflows. PostgreSQL plus pgvector is appropriate for semantic recommendation queries. The primary database risks are schema/runtime drift, weak constraints on legacy tables, missing indexes for high-frequency behavior queries, and startup `create_all()` competing with Alembic as schema authority.

## Schema and migration state

Alembic revisions are present through `015_internship_freshness_lifecycle.py`, with revision 015 dependent on 014. The static verification script still expects revision 014 as head, so the verification harness is stale. Runtime database revision was not queried during this read-only audit; deployment must confirm `alembic current` independently against the intended environment.

`Base.metadata.create_all(bind=engine)` runs during application import. It creates missing tables but does not apply column changes, indexes, constraints, or data migrations. This can make a partially migrated database appear healthy while leaving it structurally behind the codebase.

## Core entities

Users have email, name, and bcrypt password hashes. Resume records use UUID primary keys, a unique user relationship, and a 384-dimensional vector consistent with all-MiniLM-L6-v2. Internship records include source, duplicate hash, active state, timestamps, closure metadata, descriptions, URLs, and extracted skills. Recommendations persist similarity, display match percentage, ranking score, matched skills, and missing skills.

Applications use a legacy `Column` declaration style and a free-form status string with default `saved`; no database enum or check constraint was identified. This permits invalid states unless application validation is perfect.

User skills are free-text and can have nullable name/category fields. Project technologies are stored as a comma-separated string, which complicates querying, normalization, and referential integrity.

## Recommendation and interaction query support

Dismissal suppression queries `interaction_events` by `(user_id, event_type, internship_id)`. The interaction model has a primary key and nullable internship foreign key with `ON DELETE SET NULL`, but no composite index specifically supporting this lookup was identified. As event volume grows, this can turn a frequent recommendation query into a larger scan.

Notification de-duplication uses a string type such as `job_alert:{internship_id}` in application code, but no database uniqueness constraint was identified. Concurrent workers can therefore create duplicate notifications.

## Freshness lifecycle

Migration 015 adds lifecycle fields supporting conservative retirement: `is_active`, `last_seen_at`, `last_checked_at`, `closed_at`, and `inactive_reason`. The freshness service only retires jobs on HTTP 404/410 or explicit closed-page markers and checks at most 50 old listings per run. This avoids false retirement on 403/429/5xx responses, but it also means stale listings can remain active when a source serves a generic page, blocks the checker, or hides closure state behind JavaScript.

The orchestrator reactivates a listing whenever it is successfully scraped again, clearing closure metadata. This is sensible for positive freshness evidence, but it means source identity and duplicate fingerprint correctness are important.

## Constraints and integrity risks

The internship duplicate hash is used for deduplication in application code. The audit should confirm a database uniqueness constraint exists; if absent, concurrent scraper runs can insert duplicates. Skills are saved by deleting existing rows and inserting replacements, so a failure between those operations can leave incomplete skill data unless the transaction is rolled back.

The application status field is unconstrained. Project technology strings and free-text skills allow taxonomy drift. The recommendation engine attempts normalization and semantic matching, but storage does not enforce the canonical vocabulary.

## Findings

| ID | Severity | Finding |
|---|---|---|
| DB-01 | P1 | Startup `create_all()` is not a substitute for Alembic and can hide migration drift. |
| DB-02 | P1 | Verification script expects Alembic 014 while migration 015 exists. |
| DB-03 | P1 | Missing confirmed composite index for dismissal suppression query. |
| DB-04 | P1 | Application status is a free-form string without a database constraint. |
| DB-05 | P2 | Notification uniqueness is enforced in application convention, not database constraint. |
| DB-06 | P2 | Skill writes use delete-and-reinsert semantics and need transaction/failure verification. |
| DB-07 | P2 | Free-text skills and comma-separated project technologies permit normalization drift. |
| DB-08 | P3 | Legacy and modern SQLAlchemy model declaration styles are mixed, increasing maintenance cost. |

## Read-only validation required in Phase 0 closeout

Confirm the live Alembic revision, inspect actual indexes and constraints in PostgreSQL, compare the live schema to migration 015, and verify pgvector availability. These checks must be run against a safe read-only or isolated environment and must not use the mutating verification script against production data.
