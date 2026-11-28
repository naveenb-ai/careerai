# Recommendation Engine Audit

**Project:** CareerAI (ai-internship-system)
**Scope:** Phase Zero read-only audit of the recommendation engine, ranking logic, behavior personalization, and verification scripts.
**Status:** Static inspection complete, no code changes, no tests executed.

---

## 1. Executive Summary

The recommendation engine implements a deliberate architectural separation between ranking and display score. `match_percentage` represents weighted skill coverage (user-visible), while `ranking_score` is a composite ordering-only score that includes behavior boost. Several findings of moderate severity relate to schema/API contract drift, stale verification scripts, and inconsistencies between documentation and implementation.

---

## 2. Core Scoring Architecture

### 2.1 MatchScoringAgent and Weight Definitions

**File:** `backend/app/services/recommendation_engine.py`

The scoring architecture uses a weighted composite score with the following default weights (`MatchScoringAgent.DEFAULT_WEIGHTS`):

| Component               | Weight |
|------------------------|--------|
| semantic_similarity    | 0.30   |
| skill_coverage         | 0.25   |
| skill_depth            | 0.20   |
| domain_alignment       | 0.15   |
| seniority_alignment    | 0.10   |

**Observation:** The weight distribution is internally consistent. Semantic similarity dominates (30%), followed by skill coverage (25%). Domain and seniority signals provide fine-grained adjustment (15% and 10% respectively). This is a reasonable balance favoring semantic matching while still rewarding explicit skill overlap.

### 2.2 Display vs. Ranking Score Separation

The engine separates display score from ranking score as follows:

```python
display_pct = round(
    self.scoring_agent._clamp(scored["skill_coverage"]) * 100, 1
)

final_score = self.scoring_agent._clamp(
    scored["composite_score"] + boost
)
```

**Finding (P2 — Contract Violation):** The `InternshipRecommendation` dataclass and persisted `Recommendation` table both store `ranking_score`. Despite comments stating the rank key should be "Never displayed," `ranking_score` is explicitly included in the `RecommendationItem` Pydantic schema and populated in the API response.

**Code Evidence:**
- `backend/app/models/recommendation.py` — `ranking_score: Mapped[Optional[float]] = mapped_column(nullable=True)`
- `backend/app/schemas/recommendation.py` — `ranking_score: Optional[float] = None` in `RecommendationItem`
- `backend/app/routes/recommendations.py` — `_build_recommendation_item` sets `ranking_score=rec.ranking_score`

This directly conflicts with:
- The recommendation engine comments stating the rank key is "Never displayed"
- `scripts/verify_phase4.py` assertion: `"ranking_score" not in RecommendationItem.model_fields`

**Recommendation:** Either remove `ranking_score` from the response schema, or update all documentation/comments/asserts to reflect that it is intentionally exposed.

### 2.3 Skill Coverage Calculation

`match_percentage` derives from weighted skill coverage. The `SkillClassifier` applies skill importance weights:

```python
SKILL_WEIGHTS = {
    "core": 5,
    "important": 3,
    "optional": 1,
}
```

**Observation:** This tiered weighting is reasonable — core skills contribute more to the match score. The classification of a skill as core/important/optional is driven by the `SkillClassifier`, which uses domain mapping and title keywords to determine weights.

### 2.4 Internship Retrieval and Dismissal Suppression

**File:** `backend/app/services/recommendation_engine.py`

The engine fetches active internships excluding dismissed ones via:

```python
_DISMISSED_EXCLUSION = """
    AND i.id NOT IN (
        SELECT internship_id FROM interaction_events
        WHERE user_id = :dismiss_uid
          AND event_type = 'job_dismissed'
          AND internship_id IS NOT NULL
    )
"""
```

**Finding (P3 — Minor Risk):** The SQL `NOT IN` correctly handles the `NULL` case by adding `AND internship_id IS NOT NULL` to the subquery, which is the standard safe pattern. However, the code also contains a raw-SQL interpolation path for ID lists (see Section 2.7).

### 2.5 Refresh Path and Delete-Before-Rewrite

The engine refresh path deletes all persisted recommendations for a user before recreating them:

```python
self.db.query(Recommendation).filter(
    Recommendation.user_id == user_id
).delete()
```

**Finding (P2 — Availability Risk):** If the refresh process fails midway (after the delete but before all recommendations are re-inserted), the user has zero recommendations until the next successful refresh. The code states it is protected by a per-user advisory transaction lock, but failure handling and recommendation availability during exceptions need runtime verification. The route-level code (`POST /api/recommendations/refresh`) does read back from the DB after refresh, so a partial failure would return fewer results than expected, but not an error.

**Recommendation:** Consider a soft-delete-and-replace pattern, or at minimum ensure the advisory lock is robustly acquired before the delete.

### 2.6 Candidate Pool Size

**Finding (P2 — Performance Risk):** `_fetch_top_internships_for_refresh()` is documented as ordering a "top-50 candidate pool," but the fallback path `_fetch_active_intersections(user_id)` potentially scores every active listing if embeddings or resume matches are unavailable. In a large-scale deployment, this could cause unbounded computation.

**Recommendation:** Enforce a hard cap on the candidate pool size regardless of the fallback path.

### 2.7 Raw SQL with Interpolated ID Lists

The codebase contains both raw SQL with interpolated ID lists and ORM queries.

**Finding (P3 — Maintainability):** The code states IDs come from the database, so this is not an immediate user-controlled injection finding. However, it reduces maintainability and parameterization consistency. Any future change that introduces user input into these queries would create a direct injection vector.

**Recommendation:** Refactor raw SQL ID interpolations to use parameterized queries consistently.

---

## 3. Behavior Vector Personalization

**File:** `backend/app/services/behavior_service.py`

### 3.1 Hybrid User Vector Blend

The behavior vector is blended with the resume embedding:

```
final_user_vector = normalize(0.7 * resume + 0.3 * behavior)
```

**Weights Applied:**
| Event Type    | Weight |
|---------------|--------|
| job_viewed    | 0.2    |
| job_clicked   | 0.5    |
| job_saved     | 1.0    |
| job_applied   | 1.5    |
| job_dismissed | -1.0   |

**Observation:** The weight progression is logical (view < click < save < apply), and dismissals pull the vector away from similar jobs. The 70/30 split between resume and behavior is a reasonable default that prioritizes profile content while still personalizing by interaction history.

### 3.2 Dismissal-Only History Behavior

The function explicitly returns `None` (no behavior vector) when there is no positive signal — i.e., a user who has only ever dismissed jobs.

**Observation:** Hard suppression (the `NOT IN` filter) handles the aversion. The behavior vector returns `None` so calls fall back to resume-only matching. This is a clean separation of hard vs. soft dismissal suppression.

### 3.3 BehaviorProfileBuilder — Potential Signal Misattribution

**Finding (P1 — Semantic Issue):** The `BehaviorProfileBuilder` treats `rejected` and `withdrawn` application statuses as positive preference signals at weight 1.0. This conflates historical outcomes or withdrawals with active interest. A user who applied and was rejected (or voluntarily withdrew) should not be used as a positive signal for recommending similar roles.

**Recommendation:** Remove `rejected` and `withdrawn` from the positive behavior boost, or assign them neutral/negative weights depending on whether the user's withdrawal was due to fit or circumstance.

---

## 4. Frontend-to-Backend Recommendation Contract

**File:** `backend/app/routes/recommendations.py`, `frontend/src/app/pages/Internships.tsx`

### 4.1 Session ID Exposure for Events

**Finding (P3 — Design Note):** The GET `/api/recommendations` and POST `/refresh` endpoints generate per-response `session_id` values (`uuid4().hex[:16]`) used to correlate exposure events. However, the POST `/refresh` endpoint does not log a `recommendations_served` event, unlike GET. This creates an asymmetry in analytics coverage.

**Recommendation:** Log `EVENT_RECOMMENDATIONS_SERVED` in the refresh endpoint as well, to ensure behavior analytics capture post-refresh recommendation views.

### 4.2 Ordering Semantics

The API orders recommendations by:

```python
func.coalesce(
    Recommendation.ranking_score,
    Recommendation.match_percentage / 100.0,
).desc()
```

**Observation:** This fallback handles legacy rows that predate `ranking_score` (nullable columns). The ordering uses the composite ranking score for modern rows, falling back to match_percentage for legacy rows. This is a reasonable migration strategy.

### 4.3 Filter Implementation

Recommendations support filtering by location, role, and stipend. The stipend parsing function (`_parse_stipend`) handles monthly values and LPA/lakh conversion.

**Observation:** A critical design detail: "Without filters keep the SQL LIMIT exactly as before; with filters we need the full set so filtering happens BEFORE the limit." This correctly avoids the edge case where a filtered-out row would consume a slot a matching row would otherwise fill.

---

## 5. Skill Matching Semantics

**File:** `backend/app/services/recommendation_engine.py`

### 5.1 Semantic Skill Matching Threshold

The default skill-match threshold is:

```python
DEFAULT_SKILL_MATCH_THRESHOLD = 0.70
```

Skills are compared via cosine similarity between user skill embeddings and required internship skill embeddings. Threshold 0.70 is a standard moderate-to-high bar for semantic similarity.

### 5.2 Stored vs. Computed Skills

Matched and missing skills are computed once at refresh time and persisted to the `Recommendation` table. Read paths (skill-gap, explain, match-insights) all read from stored values rather than recomputing embeddings.

**Observation:** This is a good design choice for consistency — "the chips stay consistent with the score and reads stay fast." However, it means stale recommendations don't reflect updated user skills until the next refresh.

### 5.3 Skills Extracted Flag

The `Internship` model has a `skills_extracted` boolean column, documented as being "Set True by orchestrator after skill extraction completes."

**Finding (P2 — Pipeline Tracking Broken):** Inspection of the orchestrator (`backend/app/scraper/orchestrator.py`) shows that the `_process_one` method does not set `skills_extracted = True` on either the insert or update path. This means the flag remains False (its default) for all listings, rendering the pipeline-tracking feature non-functional.

**Recommendation:** Set `internship.skills_extracted = True` after successful skill extraction and commit, in both insert and update paths.

---

## 6. Verification Script Drift

**File:** `backend/scripts/verify_phase4.py`

### 6.1 Alembic Head Mismatch

The verification script contains:

```python
check(
    "alembic current == head",
    "a7b8c9d0e1f2 (head)" in cur,
    ...
)
```

This expects migration 014 (`a7b8c9d0e1f2`) to be head. However, migration 015 (`b8c9d0e1f2a3`) exists with `down_revision = "a7b8c9d0e1f2"`, making 015 the actual head. The verification script is stale.

**Severity:** P1 — The script will report false failures for the migration-check assertion, undermining trust in the verification harness.

### 6.2 Ranking Score Schema Mismatch

The script asserts:

```python
check(
    "ranking_score not exposed in response schema",
    "ranking_score" not in RecommendationItem.model_fields,
    ...
)
```

But `RecommendationItem` includes `ranking_score`.

**Severity:** P1 — This is a concrete integration/verification defect. The route explicitly supplies `ranking_score=rec.ranking_score`, so it is currently exposed to clients despite the intended invariant.

### 6.3 Mutation During Verification

**Finding (P3 — Operational Constraint):** `verify_phase4.py` modifies live database state temporarily and attempts cleanup through snapshots and `max_id` cleanup. Because Phase Zero prohibits data modification, this script should not be run against user data unless isolated database/snapshot conditions are agreed.

---

## 7. Embedding and Cache Architecture

**File:** `backend/app/services/embedding_service.py`, `backend/app/services/embedding_manager.py`

### 7.1 Module-Level Singleton

A single `_embedding_manager = EmbeddingManager()` singleton is created at module load time. This persists across request-scoped `RecommendationEngine` instances within the same process.

**Observation:** This is correctly designed — FastAPI creates new `RecommendationEngine(db)` per request, so the module-level singleton is necessary for the cache to be effective.

### 7.2 Debug Print Statements in Production Code

**Finding (P2 — Observability Issue):** The `EmbeddingManager.get_embedding` method contains:

```python
print("[CACHE HIT]:", normalized_text)
print("[CACHE MISS]:", normalized_text)
```

**Problems:**
1. `print()` statements bypass the logging framework, appearing in stdout without log levels, timestamps, or structured formatting.
2. Cached text may include user-provided skills or terms, creating noise in non-structured logs and potential privacy concerns.
3. Unbounded cache growth with no eviction policy — the cache persists for the entire process lifetime with no size limit.

**Recommendation:** Replace `print()` with `logger.debug()`, consider adding an LRU eviction policy or max-size limit, and redact logged text if it may contain user-provided content.

### 7.3 Legacy normalize_score Utility

**Finding (Informational):** `embedding_service.py` contains `normalize_score()` which maps raw cosine similarity to a 50–100 display range. The current recommendation engine does not use it for displayed recommendations — it is a legacy utility. No other callers were identified in the static inspection, but this should be confirmed.

### 7.4 Redundant L2 Normalization in cosine_similarity()

**Finding (P3 — Performance):** The `cosine_similarity()` function converts vectors to NumPy arrays on every invocation and re-normalizes. Since embeddings are already L2-normalized (as stated in `embed_text`), cosine similarity equals dot product. The redundant normalization is computationally wasteful in nested match loops.

---

## 8. Explanation Layer Integration

**File:** `backend/app/services/explanation_service.py`

The explanation layer uses a cache → LLM → validation → cache write pipeline, with a deterministic fallback.

**Observation:** `validate_explanation()` checks that output skills occur in original matched/missing sets, preventing hallucinated skills. The validation does not require an explanation for every input skill, which may be intentional due to prompt caps but should have its API semantics documented.

**Finding (P2 — Staleness):** Cache invalidation relies only on resume-version number. Recommendation refreshes caused by updated jobs, adjusted matching logic, behavior changes, or updated user skills outside resume version can leave stale explanation content.

---

## 9. Skill Extraction Path Integrity

**Two separate extraction paths exist:**

1. **`backend/app/services/llm_skill_extractor.py`** — LLM-first, validate-and-ground, fallback architecture
2. **`backend/app/scraper/utils/extractor.py`** — keyword and alias extraction first, then Groq fallback only for sparse matches

**Finding (P1 — Integrity Issue):** The scraper extractor (`extractor.py`) applies a threshold that contradicts its docstring:

- **Docstring says:** "Layer 3: LLM via Groq ONLY when < 3 skills found"
- **Code does:** `if len(skills) >= 2: return ...` — returns after finding exactly 2 skills, never invoking the LLM

Furthermore, LLM output in this scraper path is lowercased but not grounded against `normalize_skill()` before storage:

```python
return [
    s.strip().lower()
    for s in skills
    if isinstance(s, str) and s.strip()
][:10]
```

This means the scraper path can store arbitrary LLM-produced skill strings that are not part of the canonical taxonomy, creating potential drift between stored skills and scored skills (which use the taxonomy-grounded path).

**Recommendation:** Apply `normalize_skill()` grounding to LLM output in the scraper extractor, and align the threshold with the documented behavior.

**Finding (P1 — Configuration Wiring):** `LLM_EXTRACTION_TIMEOUT_S` exists in `config.py` (default 8.0s) but is not passed to the Groq client call in `_call_llm`. The timeout setting is configured but unused.

---

## 10. Findings Summary

| ID | Severity | Description |
|----|----------|-------------|
| REC-01 | P1 | `ranking_score` exposed in API response despite intended non-display contract |
| REC-02 | P1 | Scraper extractor LLM output not grounded against skill taxonomy |
| REC-03 | P1 | `LLM_EXTRACTION_TIMEOUT_S` configured but not passed to Groq client |
| REC-04 | P1 | `verify_phase4.py` checks stale Alembic head (014 vs 015) |
| REC-05 | P1 | `verify_phase4.py` asserts ranking_score not in schema, but it is |
| REC-06 | P2 | Refresh deletes all recommendations before re-inserting; failure leaves user with zero |
| REC-07 | P2 | `skills_extracted` column declared but never set by orchestrator |
| REC-08 | P2 | `normalize_score()` legacy utility may have undocumented callers |
| REC-09 | P2 | `BehaviorProfileBuilder` treats `rejected`/`withdrawn` as positive signal |
| REC-10 | P2 | Unbounded candidate pool in fallback path of `_fetch_top_internships_for_refresh` |
| REC-11 | P2 | Debug `print()` statements in EmbeddingManager (production observability issue) |
| REC-12 | P2 | Cache invalidation for explanations only keys on resume version |
| REC-13 | P3 | Raw SQL ID interpolation reduces parameterization consistency |
| REC-14 | P3 | Scraper extractor threshold contradicts docstring (< 3 vs >= 2) |
| REC-15 | P3 | POST /refresh does not log recommendations_served event (asymmetry with GET) |
| REC-16 | P3 | `cosine_similarity()` redundantly re-normalizes already-normalized vectors |
| REC-17 | P3 | Unbounded embedding cache growth with no eviction policy |
| REC-18 | P3 | Missing composite index on (user_id, event_type, internship_id) for dismissal query |

---

## 11. Architectural Strengths

The recommendation engine demonstrates several well-designed patterns:

1. **Clean separation of display vs. ranking score** — the architecture correctly distinguishes what users see (weighted skill coverage) from what the engine uses for ordering (composite + behavior)
2. **Persisted computation** — matched/missing skills and scores are computed once at refresh and stored, avoiding recomputation on every read
3. **Conservative freshness** — the dismissal suppression correctly uses `NOT IN` with NULL protection
4. **Fallback patterns** — both skill extraction and explanations fall back to deterministic behavior when LLM/API failures occur
5. **Grounded explanations** — the validation gate ensures LLM explanations can only reference skills in the persisted matched/missing sets
