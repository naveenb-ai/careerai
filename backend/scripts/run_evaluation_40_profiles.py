#!/usr/bin/env python3
"""Evaluate CareerAI on the 40 synthetic profiles without creating database users.

The production RecommendationEngine expects a persisted user, resume, and skills.
For a controlled benchmark we reuse its JobAnalysisAgent and MatchScoringAgent
against a synthetic in-memory user profile, while obtaining the same pgvector
resume-to-job similarities from the database. No production rows are modified.

Run from backend/:
    python scripts/run_evaluation_40_profiles.py
"""

import json
import math
import os
import sys
import time
from collections import defaultdict
from typing import Any, Dict, List

# Make `app` importable when the script is run from backend/.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import text

from app.database import SessionLocal
from app.models.internship import Internship
from app.services.embedding_service import embed_resume
from app.services.recommendation_engine import (
    EmbeddingCache,
    JobAnalysisAgent,
    MatchScoringAgent,
    RecommendationEngine,
    _embedding_manager,
    _normalize,
)

K = 5
CANDIDATE_POOL_SIZE = 50


def load_profiles() -> List[Dict[str, Any]]:
    path = os.path.join(os.path.dirname(__file__), "..", "data", "synthetic_profiles_40.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["profiles"]


def relevance_label(matched_skills: List[str], match_percentage: float) -> int:
    """Loose relevance label based on CareerAI's semantic match output.

    CareerAI has already matched profile and job skills using embedding
    similarity (cosine threshold 0.70). This avoids penalizing valid aliases
    such as ``Node.js`` versus ``nodejs`` in an exact-string labeler.
    """
    return int(len(matched_skills) >= 3 or match_percentage >= 50.0)


def strict_relevance_label(match_percentage: float) -> int:
    """Strict sensitivity label for the >=60% displayed-coverage threshold."""
    return int(match_percentage >= 60.0)


def precision_at_k(labels: List[int], k: int = K) -> float:
    return sum(labels[:k]) / k if labels else 0.0


def dcg(labels: List[int], k: int = K) -> float:
    return sum(label / math.log2(index + 2) for index, label in enumerate(labels[:k]))


def ndcg_at_k(labels: List[int], k: int = K) -> float:
    if not labels:
        return 0.0
    ideal = sorted(labels, reverse=True)
    ideal_dcg = dcg(ideal, k)
    return dcg(labels, k) / ideal_dcg if ideal_dcg else 0.0


def average_precision_at_k(labels: List[int], k: int = K) -> float:
    labels = labels[:k]
    relevant_total = sum(labels)
    if relevant_total == 0:
        return 0.0
    hits = 0
    total = 0.0
    for index, label in enumerate(labels, start=1):
        if label:
            hits += 1
            total += hits / index
    return total / relevant_total


def required_skills(engine: RecommendationEngine, internship: Internship) -> List[str]:
    return engine._get_required_skills(internship)


def similarity_map(db, profile: Dict[str, Any], internships: List[Internship]) -> Dict[int, float]:
    """Compute the same MiniLM resume-query similarity used by CareerAI."""
    query_vector = embed_resume(profile["skills"], summary=profile.get("description", ""))
    ids = [int(item.id) for item in internships]
    if not ids:
        return {}
    ids_sql = ",".join(str(item) for item in ids)
    rows = db.execute(
        text(f"""
            SELECT id, 1 - (embedding <=> CAST(:vector AS vector)) AS similarity
            FROM internships
            WHERE id IN ({ids_sql}) AND embedding IS NOT NULL
        """),
        {"vector": "[" + ",".join(str(float(x)) for x in query_vector) + "]"},
    ).fetchall()
    return {int(row[0]): float(row[1]) for row in rows if row[1] is not None}


def evaluate_profile(db, engine: RecommendationEngine, profile: Dict[str, Any]) -> Dict[str, Any]:
    """Score one profile against the same top-50 candidate pool as refresh."""
    internships = (
        db.query(Internship)
        .filter(Internship.is_active.is_(True), Internship.embedding.isnot(None))
        .all()
    )
    # The production engine first retrieves the top candidates by vector
    # similarity. Reproduce that step deterministically for a synthetic query.
    similarities = similarity_map(db, profile, internships)
    candidate_ids = {
        internship_id
        for internship_id, _ in sorted(
            similarities.items(), key=lambda item: (-item[1], item[0])
        )[:CANDIDATE_POOL_SIZE]
    }
    internships = [item for item in internships if int(item.id) in candidate_ids]
    # Recompute the map only for the retained candidate pool (same values,
    # smaller lookup used below).
    similarities = {item.id: similarities.get(int(item.id), 0.0) for item in internships}
    cache = EmbeddingCache(_embedding_manager)
    user_profile = {
        "skills": [{"name": _normalize(skill), "category": "technical"} for skill in profile["skills"]],
        "experiences": [],
        "projects": [],
        "project_technologies": profile["skills"],
        "experience_years": float(profile.get("experience_years", 0.0)),
    }
    cache.get_many([item["name"] for item in user_profile["skills"]])

    scored = []
    for internship in internships:
        skills = required_skills(engine, internship)
        analysis = engine.job_agent.analyze(internship, skills)
        result = engine.scoring_agent.score_match(
            user_profile=user_profile,
            job_analysis=analysis,
            embedding_similarity=similarities.get(int(internship.id), 0.0),
            cache=cache,
        )
        if result["composite_score"] <= 0:
            continue
        scored.append({
            "internship_id": int(internship.id),
            "title": internship.title or "",
            "company": internship.company or "",
            "required_skills": skills,
            "matched_skills": result["matched_skills"],
            "missing_skills": result["missing_skills"],
            "ranking_score": result["composite_score"],
            "match_percentage": round(result["skill_coverage"] * 100, 1),
        })

    scored.sort(key=lambda row: (-row["ranking_score"], row["internship_id"]))
    top = scored[:10]
    labels = [relevance_label(row["matched_skills"], row["match_percentage"]) for row in top]
    strict_labels = [strict_relevance_label(row["match_percentage"]) for row in top]
    for row, label, strict_label in zip(top, labels, strict_labels):
        row["relevant"] = label
        row["relevant_strict"] = strict_label

    return {
        "profile_id": profile["id"],
        "profile_name": profile["name"],
        "domain": profile["domain"],
        "seniority": profile["seniority"],
        "recommendations": top,
        "labels_at_10": labels,
        "strict_labels_at_10": strict_labels,
        "p5": round(precision_at_k(labels), 4),
        "ndcg5": round(ndcg_at_k(labels), 4),
        "ap5": round(average_precision_at_k(labels), 4),
        "strict_p5": round(precision_at_k(strict_labels), 4),
        "strict_ndcg5": round(ndcg_at_k(strict_labels), 4),
        "strict_ap5": round(average_precision_at_k(strict_labels), 4),
    }


def mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def main() -> None:
    profiles = load_profiles()
    db = SessionLocal()
    started = time.perf_counter()
    try:
        internship_count = db.query(Internship).filter(Internship.is_active.is_(True)).count()
        if internship_count == 0:
            raise RuntimeError("No active internships found. Load the internship dataset first.")
        print(f"Loaded {len(profiles)} profiles and {internship_count} active internships")

        engine = RecommendationEngine(db)
        results = []
        for index, profile in enumerate(profiles, start=1):
            result = evaluate_profile(db, engine, profile)
            results.append(result)
            print(
                f"[{index:02d}/40] {profile['id']} | "
                f"P@5={result['p5']:.3f} nDCG@5={result['ndcg5']:.3f} AP@5={result['ap5']:.3f}"
            )

        overall = {
            "p5": round(mean([item["p5"] for item in results]), 4),
            "ndcg5": round(mean([item["ndcg5"] for item in results]), 4),
            "map5": round(mean([item["ap5"] for item in results]), 4),
        }
        strict_overall = {
            "p5": round(mean([item["strict_p5"] for item in results]), 4),
            "ndcg5": round(mean([item["strict_ndcg5"] for item in results]), 4),
            "map5": round(mean([item["strict_ap5"] for item in results]), 4),
        }
        by_domain = {}
        grouped = defaultdict(list)
        for item in results:
            grouped[item["domain"]].append(item)
        for domain, items in grouped.items():
            by_domain[domain] = {
                "count": len(items),
                "p5": round(mean([x["p5"] for x in items]), 4),
                "ndcg5": round(mean([x["ndcg5"] for x in items]), 4),
                "map5": round(mean([x["ap5"] for x in items]), 4),
                "strict_p5": round(mean([x["strict_p5"] for x in items]), 4),
                "strict_ndcg5": round(mean([x["strict_ndcg5"] for x in items]), 4),
                "strict_map5": round(mean([x["strict_ap5"] for x in items]), 4),
            }

        payload = {
            "metadata": {
                "total_profiles": len(results),
                "candidate_pool_size": CANDIDATE_POOL_SIZE,
                "k": K,
                "label_rule": "loose: semantic matched_skills >= 3 OR displayed match_percentage >= 50%",
                "strict_label_rule": "strict: displayed match_percentage >= 60%",
                "label_source": "CareerAI semantic skill matcher (cosine similarity threshold 0.70)",
                "runtime_seconds": round(time.perf_counter() - started, 3),
            },
            "overall": overall,
            "strict_overall": strict_overall,
            "per_domain": by_domain,
            "individual_results": results,
        }
        output = os.path.join(os.path.dirname(__file__), "..", "data", "evaluation_40_profiles_results.json")
        with open(output, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        print("\nOverall (loose):", overall)
        print("Overall (strict):", strict_overall)
        print("Saved:", os.path.abspath(output))
    finally:
        db.close()


if __name__ == "__main__":
    main()
