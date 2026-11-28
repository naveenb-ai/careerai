# Hardcoded Behavior and Placeholder Inventory

**Phase:** Zero, read-only
**Purpose:** Inventory of behavior embedded in code rather than data/configuration, plus incomplete or placeholder user-facing paths.

## Backend hardcoded behavior

The recommendation engine hardcodes composite weights: semantic similarity 0.30, skill coverage 0.25, skill depth 0.20, domain alignment 0.15, and seniority alignment 0.10. It hardcodes a 0.70 skill-match threshold and skill-tier weights of core 5, important 3, optional 1. These are defensible defaults but require versioning if scores are compared across time.

Behavior personalization hardcodes event weights of view 0.2, click 0.5, save 1.0, apply 1.5, and dismiss -1.0, plus a 0.7 resume / 0.3 behavior blend. Changes alter ranking behavior and should be tracked as scoring versions.

The scraper hardcodes three active sources, five disabled source statuses, three worker threads, category URLs, page counts, card limits, and exact closed-page marker strings. The freshness service hardcodes a two-day minimum age, 24-hour recheck interval, and 50-listing check cap.

The backend hardcodes model defaults, including all-MiniLM-L6-v2 embedding assumptions and Groq model names, though several are exposed through settings. `main.py` hardcodes a common-skills preload list and localhost CORS origins.

## Frontend hardcoded behavior

`Internships.tsx` contains category labels and keyword lists, role-detection keywords, source-to-logo mappings, default display values, score buckets (high >=75, medium >=50), and date-filter windows (1, 7, and 30 days). These can diverge from backend taxonomy and role classification.

The frontend uses hardcoded user-facing copy for refresh messages, closure confirmation, fallback labels, and error alerts. These are not defects by themselves but should be centralized for localization and product iteration.

## Placeholders and incomplete paths

The learning-resource action displays `Learning resources coming soon!`, indicating that the button is not connected to a real learning-resource workflow. Search and stats catch blocks silently retain prior/empty state without diagnostics. The external apply flow cannot verify application success because the external site owns the application; it relies on user confirmation to report closure.

The backend health endpoint always returns a top-level `status` of `healthy` even when database status is `disconnected` or model status is not loaded. This is a misleading readiness signal and should be classified as a placeholder/contract issue.

The verification script is stale relative to migration 015 and current ranking-score schema. This is not UI placeholder behavior, but it is an incomplete maintenance contract.

## Inventory table

| Area | Evidence | Type | Severity |
|---|---|---|---|
| Recommendation scoring | Fixed weights and threshold in recommendation engine | Hardcoded policy | P2 |
| Behavior scoring | Fixed event weights and resume/behavior blend | Hardcoded policy | P2 |
| Freshness | Exact markers, 50 checks, 24-hour interval | Hardcoded policy | P1/P2 |
| Scraper coverage | Three active adapters and disabled platform list | Hardcoded integration | P1 |
| Frontend taxonomy | Role/category keyword arrays duplicated from backend concepts | Hardcoded policy | P1 |
| Source logos | Static sourceLogoMap | Hardcoded presentation | P3 |
| Defaults | Company, Position, Remote, Competitive, Recently | Placeholder fallback | P3 |
| Learning action | Alert: “Learning resources coming soon!” | Incomplete feature | P3 |
| External apply | Confirm-based closure reporting | Product limitation | P2 |
| Health endpoint | Always returns top-level healthy | Misleading placeholder contract | P1 |
| Verification script | Expects migration 014 and ranking score absent | Stale maintenance code | P1 |
| Logging | print() in startup/cache | Diagnostic shortcut | P2 |

## Phase 1 recommendation

Move policy values into versioned configuration where appropriate, expose scoring and freshness versions in diagnostics, establish a shared taxonomy contract, replace silent placeholders with explicit states, and make health/readiness semantics truthful.
