# CareerAI Recommendation System Performance Report

Generated: 2026-09-21T07:37:42Z

---

## Dataset

| Metric | Value |
|--------|-------|
| Total users | 7 |
| Users with resumes | 6 |
| Users with resume embeddings | 6 |
| Users eligible for recommendations | 6 |
| Total internships | 655 |
| Active internships | 655 |
| Internships with embeddings | 655 |
| Active internships with embeddings | 655 |
| Total interaction events | 209 |
| Total applications | 13 |

---

## Recommendation Execution

| Metric | Value |
|--------|-------|
| Users evaluated | 6 |
| Successful runs | 6 |
| Failed runs | 0 |
| Average recommendations returned | 20 |

---

## Latency

**Measurement scope:** `RecommendationEngine.get_recommendations()` ?
includes DB retrieval, pgvector similarity query, skill scoring, behavior
profile, and ranking. **Excludes** Groq LLM explanation calls (those fire
only on `/explain`, not on list retrieval).

| Stat | Value (seconds) |
|------|----------------|
| N (total timed runs) | 18 |
| Mean | 2.1829 |
| Median | 1.7838 |
| P95 | 9.0109 |
| Min | 0.5458 |
| Max | 9.5715 |

---

## Recommendation Quality

**Status: COMPUTED-IMPLICIT**

| Metric | Value | Status |
|--------|-------|--------|
| Precision@5 | 0.2000 | COMPUTED-IMPLICIT |
| Recall@5 | 0.2000 | COMPUTED-IMPLICIT |
| MAP@5 | 0.0500 | COMPUTED-IMPLICIT |

Calculated from implicit relevance labels. Must be disclosed in paper.

---

## Existing Skill Extraction (Phase 0)

**Status: VERIFIED**

Source file: `eval_llm_v5_20260722T154248Z.json`

| Metric | Value |
|--------|-------|
| Precision (macro) | 0.9680 |
| Recall (macro) | 0.9010 |
| F1 (macro) | 0.9300 |
| Labeled cases | 24 |
| Thin/garbage cases | 2 |
| Thin clean rate | 1.0000 |

---

## Relevance Signal Summary

| Signal | Records | Users | Usable for P@5? | Confidence |
|--------|---------|-------|-----------------|------------|
| applications (status=applied/interview/offer) | 5 | 1 | True | MEDIUM |
| saved internships (status=saved) | 4 | 3 | False | LOW-MEDIUM |
| interaction_event: job_viewed | 11 | 3 | False | VERY LOW |
| interaction_event: job_clicked | 9 | 3 | False | LOW |
| interaction_event: job_saved | 6 | 3 | False | LOW-MEDIUM |
| interaction_event: job_applied | 10 | 3 | False | MEDIUM |
| interaction_event: job_dismissed | 7 | 3 | False | NEGATIVE |
| existing recommendation rows (match_percentage) | 349 | None | False | NOT APPLICABLE |

---

## Human-Labeling Candidate File

A machine-generated candidate file for human labeling has been written to:

```
D:\PROJECTS\ai-internship-system\backend\data\recommendation_evaluation_candidates.json
```

This file lists top-10 recommendations for 6 user(s) alongside
their skill profiles. A human reviewer should fill in `human_relevance` for
each user to create a legitimate controlled ground truth.

---

## Reproducibility

```bash
cd backend
python -m scripts.evaluate_recommendation_system --latency-runs 3 --max-users 6
```

---

## Scientific Validity

1. **P@5** ? 0.2000 (COMPUTED-IMPLICIT)
2. **R@5** ? 0.2000 (COMPUTED-IMPLICIT)
3. **MAP@5** ? 0.0500 (COMPUTED-IMPLICIT)
4. **Response time** ? 2.1829s mean (18 timed runs) ? COMPUTED
5. **Comparison with Geethanjali et al. [1]:** This is a **cross-paper
   contextual comparison**, not a controlled experiment. Datasets, relevance
   definitions, and evaluation protocols differ across papers.
