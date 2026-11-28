"""
Evaluate CareerAI ranking against independent baselines.

Baselines:
1. CareerAI original ranking
2. Skill-overlap
3. Embedding-only
4. TF-IDF
5. Match-percentage

Uses only users with complete labels for all 10 candidates:
2, 4, 5, 9
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from collections import defaultdict

import numpy as np
from sqlalchemy import select

from app.database import SessionLocal
from app.models.internship import Internship
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"

CANDIDATES = DATA / "recommendation_evaluation_candidates.json"
GROUND_TRUTH = DATA / "recommendation_ground_truth.json"
REPORT_DIR = DATA / "eval_reports"

USERS = [2, 4, 5, 9]
TOP_KS = [1, 5, 10]


def load_json(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def normalize_skill(s):
    return " ".join(str(s).lower().strip().split())


def resume_text(analysis_json):
    if not analysis_json:
        return ""

    parts = []

    for key in [
        "skills",
        "education",
        "experience",
        "projects",
        "certifications",
    ]:
        value = analysis_json.get(key)

        if isinstance(value, list):
            parts.extend(str(x) for x in value if x)

        elif isinstance(value, str):
            parts.append(value)

    return " ".join(parts)


def internship_text(i):
    return " ".join(
        str(x or "")
        for x in [
            i.title,
            i.company,
            i.location,
            i.description,
        ]
    )


def precision(labels, k):
    return sum(labels[:k]) / k


def average_precision(labels, k):
    hits = 0
    total = 0.0

    relevant_total = sum(labels[:k])

    if relevant_total == 0:
        return 0.0

    for rank, rel in enumerate(labels[:k], 1):
        if rel:
            hits += 1
            total += hits / rank

    return total / min(relevant_total, k)


def ndcg(labels, k):
    actual = 0.0

    for rank, rel in enumerate(labels[:k], 1):
        actual += rel / math.log2(rank + 1)

    relevant = sum(labels[:k])

    ideal = 0.0
    for rank in range(1, min(relevant, k) + 1):
        ideal += 1 / math.log2(rank + 1)

    return actual / ideal if ideal else 0.0


def reciprocal_rank(labels):
    for rank, rel in enumerate(labels, 1):
        if rel:
            return 1 / rank
    return 0.0


def metrics(labels):
    return {
        "P@1": precision(labels, 1),
        "P@5": precision(labels, 5),
        "P@10": precision(labels, 10),
        "AP@5": average_precision(labels, 5),
        "AP@10": average_precision(labels, 10),
        "nDCG@5": ndcg(labels, 5),
        "nDCG@10": ndcg(labels, 10),
        "MRR": reciprocal_rank(labels),
    }


def main():

    candidates = load_json(CANDIDATES)
    ground_truth = load_json(GROUND_TRUTH)

    candidate_map = {
        int(u["user_id"]): u
        for u in candidates
        if int(u["user_id"]) in USERS
    }

    labels = defaultdict(dict)

    for user in ground_truth["users"]:
        uid = int(user["user_id"])

        if uid not in USERS:
            continue

        for item in user["labeled_recommendations"]:
            labels[uid][int(item["internship_id"])] = int(
                item["human_relevance"]
            )

    # ---------------------------------------------------------
    # Load database data
    # ---------------------------------------------------------

    db = SessionLocal()

    try:
        internship_ids = {
            int(r["internship_id"])
            for u in candidate_map.values()
            for r in u["recommendations"]
        }

        internships = {
            int(i.id): i
            for i in db.execute(
                select(Internship).where(Internship.id.in_(internship_ids))
            ).scalars()
        }

        resume_data = {}

        for uid in USERS:
            resume = db.execute(
                select(Resume)
                .where(Resume.user_id == uid)
            ).scalars().first()

            analysis = None

            if resume:
                analysis = db.execute(
                    select(ResumeAnalysis)
                    .where(ResumeAnalysis.user_id == uid)
                    .order_by(ResumeAnalysis.created_at.desc())
                ).scalars().first()

            resume_data[uid] = {
                "resume": resume,
                "analysis": analysis,
            }

    finally:
        db.close()

    # ---------------------------------------------------------
    # TF-IDF
    # ---------------------------------------------------------

    tfidf_vectorizer = TfidfVectorizer(
        lowercase=True,
        ngram_range=(1, 2),
        sublinear_tf=True,
    )

    results = {}

    baseline_names = [
        "CareerAI",
        "Skill-overlap",
        "Embedding-only",
        "TF-IDF",
        "Match-percentage",
    ]

    for name in baseline_names:
        results[name] = []

    for uid in USERS:

        user = candidate_map[uid]
        recs = user["recommendations"]

        # Ensure every candidate has a human label.
        if any(
            int(r["internship_id"]) not in labels[uid]
            for r in recs
        ):
            continue

        # -----------------------------------------------------
        # CareerAI original ranking
        # -----------------------------------------------------

        careerai = sorted(
            recs,
            key=lambda r: int(r["rank"])
        )

        # -----------------------------------------------------
        # User skills
        # -----------------------------------------------------

        user_skills = {
            normalize_skill(s)
            for s in (user.get("user_skills") or [])
        }

        # -----------------------------------------------------
        # Skill-overlap
        # -----------------------------------------------------

        def skill_score(r):
            required = {
                normalize_skill(s)
                for s in (r.get("required_skills") or [])
            }

            if not required:
                return 0.0

            return len(user_skills & required) / len(required)

        skill_ranked = sorted(
            recs,
            key=lambda r: (
                -skill_score(r),
                int(r["internship_id"]),
            ),
        )

        # -----------------------------------------------------
        # Match percentage
        # -----------------------------------------------------

        match_ranked = sorted(
            recs,
            key=lambda r: (
                -float(r.get("match_percentage", 0)),
                int(r["internship_id"]),
            ),
        )

        # -----------------------------------------------------
        # Embedding-only + TF-IDF
        # -----------------------------------------------------

        db_user = resume_data[uid]
        resume = db_user["resume"]
        analysis = db_user["analysis"]

        if not resume:
            raise RuntimeError(f"No resume found for user {uid}")

        if not analysis:
            print(f"WARNING: No ResumeAnalysis for user {uid}; TF-IDF baseline unavailable.")

        # Conditional TF-IDF ranking
        if analysis:
            user_doc = resume_text(analysis.analysis_json)

            internship_objects = [
                internships[int(r["internship_id"])]
                for r in recs
            ]

            job_docs = [
                internship_text(i)
                for i in internship_objects
            ]

            tfidf_matrix = tfidf_vectorizer.fit_transform(
                [user_doc] + job_docs
            )

            tfidf_scores = cosine_similarity(
                tfidf_matrix[0:1],
                tfidf_matrix[1:]
            )[0]

            tfidf_by_id = {
                int(r["internship_id"]): float(score)
                for r, score in zip(recs, tfidf_scores)
            }

            tfidf_ranked = sorted(
                recs,
                key=lambda r: (
                    -tfidf_by_id[int(r["internship_id"])],
                    int(r["internship_id"]),
                ),
            )
        else:
            tfidf_ranked = None

        # Stored production resume embedding
        if resume.embedding is None:
            raise RuntimeError(
                f"No stored resume embedding for user {uid}"
            )

        resume_vector = np.asarray(
            resume.embedding,
            dtype=np.float32
        )

        job_vectors = np.asarray(
            [
                internships[int(r["internship_id"])].embedding
                for r in recs
            ],
            dtype=np.float32,
        )

        embedding_scores = job_vectors @ resume_vector

        embedding_by_id = {
            int(r["internship_id"]): float(score)
            for r, score in zip(recs, embedding_scores)
        }

        embedding_ranked = sorted(
            recs,
            key=lambda r: (
                -embedding_by_id[int(r["internship_id"])],
                int(r["internship_id"]),
            ),
        )

        rankings = {
            "CareerAI": careerai,
            "Skill-overlap": skill_ranked,
            "Embedding-only": embedding_ranked,
            "TF-IDF": tfidf_ranked,
            "Match-percentage": match_ranked,
        }

        for baseline, ranked in rankings.items():
            if ranked is None:
                continue

            relevance = [
                labels[uid][int(r["internship_id"])]
                for r in ranked
            ]

            results[baseline].append({
                "user_id": uid,
                "metrics": metrics(relevance),
                "ranking": [
                    {
                        "rank": rank,
                        "internship_id": int(r["internship_id"]),
                        "relevance": labels[uid][
                            int(r["internship_id"])
                        ],
                    }
                    for rank, r in enumerate(ranked, 1)
                ],
            })

    # ---------------------------------------------------------
    # Aggregate
    # ---------------------------------------------------------

    report = {
        "dataset": {
            "users": USERS,
            "n_users": len(USERS),
            "candidates_per_user": 10,
            "labels": 40,
        },
        "baselines": {},
    }

    for baseline, user_results in results.items():

        aggregate = {}

        for metric in [
            "P@1",
            "P@5",
            "P@10",
            "AP@5",
            "AP@10",
            "nDCG@5",
            "nDCG@10",
            "MRR",
        ]:
            values = [
                x["metrics"][metric]
                for x in user_results
            ]

            aggregate[metric] = {
                "mean": float(np.mean(values)) if values else 0.0,
                "std": float(np.std(values)) if values else 0.0,
            }

        report["baselines"][baseline] = {
            "aggregate": aggregate,
            "per_user": user_results,
        }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = REPORT_DIR / "recommendation_baseline_comparison.json"
    md_path = REPORT_DIR / "recommendation_baseline_comparison.md"

    json_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# CareerAI Recommendation Baseline Comparison",
        "",
        "Evaluation population: users 2, 4, 5, and 9.",
        "All 10 candidates per user have human labels.",
        "",
        "| Baseline | P@1 | P@5 | P@10 | AP@5 | AP@10 | nDCG@5 | nDCG@10 | MRR |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for baseline, data in report["baselines"].items():

        a = data["aggregate"]

        lines.append(
            f"| {baseline} | "
            f"{a['P@1']['mean']:.4f} | "
            f"{a['P@5']['mean']:.4f} | "
            f"{a['P@10']['mean']:.4f} | "
            f"{a['AP@5']['mean']:.4f} | "
            f"{a['AP@10']['mean']:.4f} | "
            f"{a['nDCG@5']['mean']:.4f} | "
            f"{a['nDCG@10']['mean']:.4f} | "
            f"{a['MRR']['mean']:.4f} |"
        )

    md_path.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

    print()
    print("=" * 80)
    print("CAREERAI RECOMMENDATION BASELINE COMPARISON")
    print("=" * 80)
    print(f"Users evaluated : {len(USERS)}")
    print("Candidates/user : 10")
    print("Labels          : 40")
    print()

    print(
        f"{'Baseline':<20}"
        f"{'P@1':>8}"
        f"{'P@5':>8}"
        f"{'P@10':>8}"
        f"{'AP@5':>8}"
        f"{'AP@10':>8}"
        f"{'nDCG@5':>9}"
        f"{'nDCG@10':>10}"
        f"{'MRR':>8}"
    )

    print("-" * 90)

    for baseline, data in report["baselines"].items():

        a = data["aggregate"]

        print(
            f"{baseline:<20}"
            f"{a['P@1']['mean']:>8.4f}"
            f"{a['P@5']['mean']:>8.4f}"
            f"{a['P@10']['mean']:>8.4f}"
            f"{a['AP@5']['mean']:>8.4f}"
            f"{a['AP@10']['mean']:>8.4f}"
            f"{a['nDCG@5']['mean']:>9.4f}"
            f"{a['nDCG@10']['mean']:>10.4f}"
            f"{a['MRR']['mean']:>8.4f}"
        )

    print()
    print(f"JSON report: {json_path}")
    print(f"MD report  : {md_path}")


if __name__ == "__main__":
    main()