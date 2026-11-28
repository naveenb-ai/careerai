"""
scripts/evaluate_recommendation_system.py

Evaluation harness for the CareerAI recommendation system.

What this script does
?????????????????????
1. Connects to the real PostgreSQL database via the production SessionLocal.
2. Counts dataset inventory (users, resumes, embeddings, internships, events,
   applications, existing recommendations).
3. Identifies every user who is currently capable of receiving recommendations
   (has a resume + resume embedding + at least one active internship exists).
4. Runs the actual RecommendationEngine.get_recommendations() for each
   eligible user ? no reimplementation, no mocking.
5. Measures end-to-end recommendation latency (retrieval + ranking, no Groq)
   with time.perf_counter() across multiple runs.
6. Investigates every available interaction signal in the DB for suitability
   as recommendation relevance evidence.
7. If genuine relevance data exists (applied/saved internships) calculates
   P@5 / R@5 / MAP@5.  If not, reports NOT AVAILABLE clearly.
8. Generates a HUMAN-REVIEWABLE candidate file for offline labeling.
9. Reports the existing Phase 0 skill-extraction results verbatim.
10. Writes JSON + Markdown reports to data/eval_reports/.

Scientific rules
????????????????
- No values are fabricated.
- No relevance labels are invented.
- No ranking weights are changed.
- No production code is modified.
- No test users are created unless the DB has zero real users (noted if so).
- Every metric is labeled VERIFIED / COMPUTED / NOT AVAILABLE.

Usage (from backend/):
    python -m scripts.evaluate_recommendation_system
    python -m scripts.evaluate_recommendation_system --latency-runs 5
    python -m scripts.evaluate_recommendation_system --max-users 10
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

# ?? Path bootstrap ????????????????????????????????????????????????????????????
BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.application import Application
from app.models.interaction_event import InteractionEvent
from app.models.internship import Internship
from app.models.internship_skill import InternshipSkill
from app.models.recommendation import Recommendation
from app.models.resume import Resume
from app.models.skill import Skill
from app.models.user import User
from app.services.recommendation_engine import RecommendationEngine
from app.services.event_logger import (
    EVENT_JOB_VIEWED,
    EVENT_JOB_CLICKED,
    EVENT_JOB_SAVED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_DISMISSED,
)

REPORTS_DIR = BACKEND / "data" / "eval_reports"
CANDIDATES_PATH = BACKEND / "data" / "recommendation_evaluation_candidates.json"

# ?? Metric helpers ????????????????????????????????????????????????????????????

def _norm(x: Any) -> str:
    return str(x).strip()


def p_at_k(recs: list, relevant: set, k: int = 5) -> float:
    top = [_norm(x) for x in recs[:k]]
    return sum(x in relevant for x in top) / k if top else 0.0


def r_at_k(recs: list, relevant: set, k: int = 5) -> float:
    if not relevant:
        return 0.0
    top = [_norm(x) for x in recs[:k]]
    return sum(x in relevant for x in top) / len(relevant)


def ap_at_k(recs: list, relevant: set, k: int = 5) -> float:
    if not relevant:
        return 0.0
    hits, total = 0, 0.0
    seen: set = set()
    for rank, x in enumerate([_norm(r) for r in recs[:k]], 1):
        if x in seen:
            continue
        seen.add(x)
        if x in relevant:
            hits += 1
            total += hits / rank
    return total / min(len(relevant), k)


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    pos = (len(values) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def _lat_stats(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "mean": None, "median": None,
                "p95": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean":   round(statistics.mean(values), 4),
        "median": round(statistics.median(values), 4),
        "p95":    round(percentile(values, 0.95), 4),
        "min":    round(min(values), 4),
        "max":    round(max(values), 4),
    }


# ?? Section printers ?????????????????????????????????????????????????????????

def _banner(title: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)


def _row(label: str, value: Any) -> None:
    print(f"  {label:<40} {value}")


# ???????????????????????????????????????????????????????????????????????????????
# STEP 1 ? Dataset inventory
# ???????????????????????????????????????????????????????????????????????????????

def collect_dataset_inventory(db: Session) -> dict:
    _banner("STEP 1 ? DATASET INVENTORY")

    total_users         = db.query(func.count(User.id)).scalar() or 0
    users_with_resume   = db.query(func.count(func.distinct(Resume.user_id))).scalar() or 0
    users_with_embedding = (
        db.query(func.count(func.distinct(Resume.user_id)))
        .filter(Resume.embedding.isnot(None))
        .scalar() or 0
    )
    users_with_skills   = (
        db.query(func.count(func.distinct(Skill.user_id))).scalar() or 0
    )
    users_with_recs     = (
        db.query(func.count(func.distinct(Recommendation.user_id))).scalar() or 0
    )
    users_with_apps     = (
        db.query(func.count(func.distinct(Application.user_id))).scalar() or 0
    )
    users_with_events   = (
        db.query(func.count(func.distinct(InteractionEvent.user_id)))
        .filter(InteractionEvent.user_id.isnot(None))
        .scalar() or 0
    )

    total_internships        = db.query(func.count(Internship.id)).scalar() or 0
    active_internships       = (
        db.query(func.count(Internship.id)).filter(Internship.is_active == True).scalar() or 0
    )
    internships_with_emb     = (
        db.query(func.count(Internship.id)).filter(Internship.embedding.isnot(None)).scalar() or 0
    )
    active_with_emb          = (
        db.query(func.count(Internship.id))
        .filter(Internship.is_active == True, Internship.embedding.isnot(None))
        .scalar() or 0
    )

    total_interaction_events = db.query(func.count(InteractionEvent.id)).scalar() or 0
    total_applications       = db.query(func.count(Application.id)).scalar() or 0

    inv = {
        "total_users":              total_users,
        "users_with_resume":        users_with_resume,
        "users_with_embedding":     users_with_embedding,
        "users_with_skills":        users_with_skills,
        "users_with_recommendations": users_with_recs,
        "users_with_applications":  users_with_apps,
        "users_with_interaction_events": users_with_events,
        "total_internships":        total_internships,
        "active_internships":       active_internships,
        "internships_with_embeddings": internships_with_emb,
        "active_internships_with_embeddings": active_with_emb,
        "total_interaction_events": total_interaction_events,
        "total_applications":       total_applications,
    }

    _row("Total users",                          total_users)
    _row("Users with resume",                    users_with_resume)
    _row("Users with resume embedding",          users_with_embedding)
    _row("Users with skills profile",            users_with_skills)
    _row("Users with existing recommendations",  users_with_recs)
    _row("Users with applications",              users_with_apps)
    _row("Users with interaction events",        users_with_events)
    _row("Total internships",                    total_internships)
    _row("Active internships",                   active_internships)
    _row("Internships with embeddings",          internships_with_emb)
    _row("Active internships with embeddings",   active_with_emb)
    _row("Total interaction events",             total_interaction_events)
    _row("Total applications",                   total_applications)

    return inv


# ???????????????????????????????????????????????????????????????????????????????
# STEP 2 ? Select eligible users
# ???????????????????????????????????????????????????????????????????????????????

def select_eligible_users(db: Session, max_users: int) -> list[int]:
    _banner("STEP 2 ? ELIGIBLE USERS")

    # A user is eligible if they have a resume with an embedding.
    # The engine also falls back gracefully when no embedding exists, but without
    # an embedding the pgvector similarity query returns nothing and recommendations
    # will be empty ? not useful for a latency benchmark.
    rows = (
        db.query(Resume.user_id)
        .filter(Resume.embedding.isnot(None))
        .limit(max_users)
        .all()
    )
    eligible = [r[0] for r in rows]
    print(f"  Eligible users (resume + embedding): {len(eligible)}")
    if not eligible:
        print("  WARNING: No eligible users found. Latency benchmark will be skipped.")
    return eligible


# ???????????????????????????????????????????????????????????????????????????????
# STEP 3 ? Run recommendation engine + measure latency
# ???????????????????????????????????????????????????????????????????????????????

def run_recommendation_engine(
    db: Session,
    eligible_user_ids: list[int],
    latency_runs: int,
) -> dict:
    _banner("STEP 3 ? RECOMMENDATION ENGINE EXECUTION + LATENCY")

    if not eligible_user_ids:
        print("  Skipped ? no eligible users.")
        return {
            "users_evaluated": 0,
            "successful_runs": 0,
            "failed_runs": 0,
            "per_user": [],
            "latency_all_runs_seconds": [],
            "latency_stats": _lat_stats([]),
        }

    per_user_results = []
    all_latencies: list[float] = []

    for uid in eligible_user_ids:
        user_latencies: list[float] = []
        last_recs = []
        errors = []

        for run_i in range(latency_runs):
            try:
                # Fresh engine per run (matches production per-request lifecycle)
                engine = RecommendationEngine(db)
                t0 = time.perf_counter()
                recs = engine.get_recommendations(uid, limit=20)
                elapsed = time.perf_counter() - t0

                user_latencies.append(elapsed)
                all_latencies.append(elapsed)
                if run_i == 0:
                    last_recs = recs  # capture first-run result for analysis
                print(
                    f"  user={uid} run={run_i+1}/{latency_runs} "
                    f"recs={len(recs)} time={elapsed:.4f}s"
                )
            except Exception as exc:
                errors.append(str(exc))
                print(f"  user={uid} run={run_i+1}/{latency_runs} ERROR: {exc}")

        rec_ids      = [r.internship_id for r in last_recs]
        match_pcts   = [r.match_percentage for r in last_recs]
        ranking_scores = [r.ranking_score for r in last_recs if r.ranking_score is not None]
        sim_scores   = [r.similarity_score for r in last_recs]

        per_user_results.append({
            "user_id":           uid,
            "recommendation_count": len(last_recs),
            "top5_internship_ids": rec_ids[:5],
            "top5_match_percentages": match_pcts[:5],
            "top5_similarity_scores": [round(s, 4) for s in sim_scores[:5]],
            "has_ranking_scores":   len(ranking_scores) > 0,
            "latency_seconds":   _lat_stats(user_latencies),
            "errors":            errors,
        })

    ok_users   = [u for u in per_user_results if not u["errors"] or u["recommendation_count"] > 0]
    fail_users = [u for u in per_user_results if u["errors"] and u["recommendation_count"] == 0]

    agg_stats = _lat_stats(all_latencies)

    print(f"\n  Users evaluated:  {len(eligible_user_ids)}")
    print(f"  Successful runs:  {len(ok_users)}")
    print(f"  Failed runs:      {len(fail_users)}")
    if all_latencies:
        print(f"  Latency (all runs)  mean={agg_stats['mean']:.4f}s  "
              f"median={agg_stats['median']:.4f}s  "
              f"p95={agg_stats['p95']:.4f}s  "
              f"min={agg_stats['min']:.4f}s  "
              f"max={agg_stats['max']:.4f}s  n={agg_stats['n']}")

    return {
        "users_evaluated":    len(eligible_user_ids),
        "successful_runs":    len(ok_users),
        "failed_runs":        len(fail_users),
        "per_user":           per_user_results,
        "latency_all_runs_seconds": all_latencies,
        "latency_stats":      agg_stats,
    }


# ???????????????????????????????????????????????????????????????????????????????
# STEP 4 ? Investigate interaction signals for relevance suitability
# ???????????????????????????????????????????????????????????????????????????????

def investigate_relevance_signals(db: Session) -> dict:
    _banner("STEP 4 ? RELEVANCE SIGNAL INVESTIGATION")

    signals: list[dict] = []

    # ?? Applications ?????????????????????????????????????????????????????????
    total_apps = db.query(func.count(Application.id)).scalar() or 0

    applied_count = (
        db.query(func.count(Application.id))
        .filter(Application.status.in_(["applied", "interview", "offer"]))
        .scalar() or 0
    )
    saved_count = (
        db.query(func.count(Application.id))
        .filter(Application.status == "saved")
        .scalar() or 0
    )
    users_with_applied = (
        db.query(func.count(func.distinct(Application.user_id)))
        .filter(Application.status.in_(["applied", "interview", "offer"]))
        .scalar() or 0
    )
    users_with_saved = (
        db.query(func.count(func.distinct(Application.user_id)))
        .filter(Application.status == "saved")
        .scalar() or 0
    )

    # Count distinct (user, internship) pairs that actually applied
    applied_pairs = (
        db.query(func.count(Application.id))
        .filter(Application.status.in_(["applied", "interview", "offer"]))
        .scalar() or 0
    )

    signals.append({
        "signal":                "applications (status=applied/interview/offer)",
        "total_records":         applied_count,
        "distinct_users":        users_with_applied,
        "can_serve_as_relevance": applied_count >= 5,
        "confidence":            "MEDIUM",
        "limitations": (
            "Application = relevance: a user applies to an internship they matched "
            "with CareerAI, but also to internships found externally. Cannot distinguish "
            "CareerAI-driven applications from external ones without a session link. "
            "Still the strongest available signal: completing an application implies "
            "genuine interest, stronger than a save or a view."
        ),
    })
    signals.append({
        "signal":                "saved internships (status=saved)",
        "total_records":         saved_count,
        "distinct_users":        users_with_saved,
        "can_serve_as_relevance": saved_count >= 5,
        "confidence":            "LOW-MEDIUM",
        "limitations": (
            "Saving an internship expresses interest but does not confirm relevance "
            "or fit. A user may save to compare later, or may save an internship "
            "they later decide is irrelevant. Weaker signal than an application."
        ),
    })

    # ?? Interaction events ????????????????????????????????????????????????????
    for et, confidence, limit_note in [
        (EVENT_JOB_VIEWED,    "VERY LOW",
         "View is an exposure event, not a relevance judgment. "
         "A user may view a recommendation precisely because it looks wrong."),
        (EVENT_JOB_CLICKED,   "LOW",
         "Click-through indicates attention, not suitability. "
         "CTR is a noisy proxy for relevance."),
        (EVENT_JOB_SAVED,     "LOW-MEDIUM",
         "Same as application saved above; captured through interaction events "
         "as well as the applications table."),
        (EVENT_JOB_APPLIED,   "MEDIUM",
         "Same as applied status; logged here when user uses the in-app apply "
         "button. Stronger than save, weaker than confirmed external application."),
        (EVENT_JOB_DISMISSED, "NEGATIVE",
         "Dismissal is a NEGATIVE relevance signal ? the user explicitly "
         "rejected the internship. Useful as a negative example, not a "
         "positive relevance label."),
    ]:
        cnt = (
            db.query(func.count(InteractionEvent.id))
            .filter(InteractionEvent.event_type == et)
            .scalar() or 0
        )
        u_cnt = (
            db.query(func.count(func.distinct(InteractionEvent.user_id)))
            .filter(InteractionEvent.event_type == et,
                    InteractionEvent.user_id.isnot(None))
            .scalar() or 0
        )
        signals.append({
            "signal":                f"interaction_event: {et}",
            "total_records":         cnt,
            "distinct_users":        u_cnt,
            "can_serve_as_relevance": False,  # see limitations
            "confidence":            confidence,
            "limitations":           limit_note,
        })

    # ?? Existing recommendation rows ??????????????????????????????????????????
    total_recs = db.query(func.count(Recommendation.id)).scalar() or 0
    signals.append({
        "signal":                "existing recommendation rows (match_percentage)",
        "total_records":         total_recs,
        "distinct_users":        None,
        "can_serve_as_relevance": False,
        "confidence":            "NOT APPLICABLE",
        "limitations": (
            "Recommendation rows are the OUTPUT of the system being evaluated. "
            "Using them as relevance ground truth would mean evaluating whether "
            "CareerAI recommends what CareerAI recommends ? circular, invalid."
        ),
    })

    print(f"\n  {'Signal':<50} {'Records':>8}  {'Users':>6}  {'Usable?':>8}  Confidence")
    print(f"  {'-'*50} {'-'*8}  {'-'*6}  {'-'*8}  ----------")
    for s in signals:
        u = str(s["distinct_users"]) if s["distinct_users"] is not None else "n/a"
        print(f"  {s['signal']:<50} {str(s['total_records']):>8}  {u:>6}  "
              f"{str(s['can_serve_as_relevance']):>8}  {s['confidence']}")

    print()
    print("  SCIENTIFIC ASSESSMENT:")
    print("  " + "-"*61)
    print("  * view  = NOT a relevance label (exposure, not judgment)")
    print("  * click = NOT a relevance label (attention, not fit)")
    print("  * save  = WEAK signal (intent without commitment)")
    print("  * applied/interview/offer = STRONGEST available signal,")
    print("    but still implicit (not a controlled relevance judgment).")
    print("  * dismissed = NEGATIVE signal (not positive relevance).")
    print("  * recommendation rows = circular -- cannot be used as ground truth.")
    print()
    print("  DECISION:")

    # Decide: can we construct a legitimate evaluation?
    usable_count = applied_count + saved_count
    users_usable = max(users_with_applied, users_with_saved)
    can_evaluate = applied_count >= 1 and users_with_applied >= 1

    if can_evaluate:
        print(f"  Applied/interview/offer records: {applied_count} "
              f"across {users_with_applied} user(s).")
        print("  We can construct a WEAK implicit evaluation using")
        print("  applied/interview/offer as positive relevance labels.")
        print("  This is an IMPLICIT relevance proxy, NOT a controlled")
        print("  human-judged ground truth. Must be labeled as such in paper.")
    else:
        print("  Insufficient applied/interview/offer records for evaluation.")
        print("  P@5 / R@5 / MAP = NOT AVAILABLE from current data.")

    return {
        "signals":            signals,
        "applied_count":      applied_count,
        "saved_count":        saved_count,
        "users_with_applied": users_with_applied,
        "users_with_saved":   users_with_saved,
        "can_evaluate":       can_evaluate,
    }


# ???????????????????????????????????????????????????????????????????????????????
# STEP 5 ? Calculate P@5 / R@5 / MAP (if valid data exists)
# ???????????????????????????????????????????????????????????????????????????????

def calculate_ranking_metrics(
    db: Session,
    signal_info: dict,
    eligible_user_ids: list[int],
) -> dict:
    _banner("STEP 5 ? RANKING METRICS (P@5 / R@5 / MAP@5)")

    UNAVAILABLE = {
        "status":    "NOT AVAILABLE",
        "precision_at_5": None,
        "recall_at_5":    None,
        "map_at_5":       None,
        "cases":          [],
        "reason":         "",
    }

    if not signal_info["can_evaluate"]:
        reason = (
            f"applied_count={signal_info['applied_count']}, "
            f"users_with_applied={signal_info['users_with_applied']}. "
            "No user has applied to any internship through the system, so no "
            "implicit positive relevance labels exist. "
            "P@5 / R@5 / MAP@5 cannot be calculated without fabricating labels."
        )
        print(f"  NOT AVAILABLE ? {reason}")
        UNAVAILABLE["reason"] = reason
        return UNAVAILABLE

    # Build ground truth: for each user with applications,
    # relevant = {internship_id} where status in (applied, interview, offer).
    # We only evaluate users who are ALSO eligible (have embeddings),
    # because without an embedding the engine cannot generate a ranked list.
    rows = (
        db.query(Application.user_id, Application.internship_id)
        .filter(Application.status.in_(["applied", "interview", "offer"]))
        .all()
    )

    # Group by user
    gt: dict[int, set] = {}
    for uid, iid in rows:
        gt.setdefault(uid, set()).add(_norm(iid))

    # Intersect with eligible users (have embeddings ? engine can rank)
    eligible_set = set(eligible_user_ids)
    eval_users = [uid for uid in gt if uid in eligible_set]

    if not eval_users:
        reason = (
            f"Found {len(gt)} user(s) with applied records but none overlap "
            "with eligible users (users who have a resume embedding). "
            "Cannot run the engine for these users. "
            "P@5 / R@5 / MAP@5 = NOT AVAILABLE."
        )
        print(f"  NOT AVAILABLE ? {reason}")
        UNAVAILABLE["reason"] = reason
        return UNAVAILABLE

    print(f"  Evaluation users (applied + embedding): {len(eval_users)}")
    print(f"  Relevance definition: internships with status=applied/interview/offer")
    print(f"  Ground-truth source: applications table (implicit, NOT human-judged)")
    print()

    cases = []
    for uid in eval_users:
        relevant = gt[uid]
        try:
            engine = RecommendationEngine(db)
            recs = engine.get_recommendations(uid, limit=20)
            rec_ids = [_norm(r.internship_id) for r in recs]
        except Exception as exc:
            print(f"  user={uid} ERROR generating recommendations: {exc}")
            cases.append({
                "user_id": uid,
                "status":  "error",
                "error":   str(exc),
            })
            continue

        top5 = rec_ids[:5]
        hits = sum(x in relevant for x in top5)
        p5  = p_at_k(rec_ids, relevant, k=5)
        r5  = r_at_k(rec_ids, relevant, k=5)
        ap5 = ap_at_k(rec_ids, relevant, k=5)

        cases.append({
            "user_id":            uid,
            "status":             "success",
            "relevant_count":     len(relevant),
            "relevant_ids":       sorted(relevant),
            "top5_recommended":   top5,
            "hits_at_5":          hits,
            "precision_at_5":     round(p5, 4),
            "recall_at_5":        round(r5, 4),
            "ap_at_5":            round(ap5, 4),
        })
        print(f"  user={uid}  relevant={len(relevant)}  hits@5={hits}  "
              f"P@5={p5:.4f}  R@5={r5:.4f}  AP@5={ap5:.4f}")

    ok_cases = [c for c in cases if c.get("status") == "success"]

    if not ok_cases:
        reason = "All evaluation users failed to generate recommendations."
        print(f"  NOT AVAILABLE ? {reason}")
        UNAVAILABLE["reason"] = reason
        return UNAVAILABLE

    mean_p  = round(statistics.mean(c["precision_at_5"] for c in ok_cases), 4)
    mean_r  = round(statistics.mean(c["recall_at_5"]    for c in ok_cases), 4)
    mean_ap = round(statistics.mean(c["ap_at_5"]        for c in ok_cases), 4)

    print(f"\n  ?? Aggregate over {len(ok_cases)} user(s) ??")
    print(f"  Mean P@5  = {mean_p:.4f}")
    print(f"  Mean R@5  = {mean_r:.4f}")
    print(f"  MAP@5     = {mean_ap:.4f}")
    print()
    print("  VALIDITY WARNING:")
    print("  These metrics use IMPLICIT relevance labels (applications).")
    print("  They are NOT human-judged relevance. Report as COMPUTED-IMPLICIT.")
    print("  Do not compare directly with systems using controlled relevance.")

    return {
        "status":             "COMPUTED-IMPLICIT",
        "relevance_definition": "internships with application status in (applied, interview, offer)",
        "ground_truth_source":  "applications table ? implicit, NOT human-judged",
        "eval_users":         len(eval_users),
        "successful_cases":   len(ok_cases),
        "failed_cases":       len(cases) - len(ok_cases),
        "precision_at_5":     mean_p,
        "recall_at_5":        mean_r,
        "map_at_5":           mean_ap,
        "cases":              cases,
        "reason": (
            "Calculated from implicit relevance labels. Must be disclosed in paper."
        ),
    }


# ???????????????????????????????????????????????????????????????????????????????
# STEP 6 ? Generate human-review candidate file
# ???????????????????????????????????????????????????????????????????????????????

def generate_evaluation_candidates(
    db: Session,
    eligible_user_ids: list[int],
    max_users: int = 10,
) -> list[dict]:
    _banner("STEP 6 ? HUMAN-REVIEW CANDIDATE FILE")

    candidates = []
    target_users = eligible_user_ids[:max_users]

    for uid in target_users:
        try:
            engine = RecommendationEngine(db)
            recs = engine.get_recommendations(uid, limit=20)
        except Exception as exc:
            print(f"  user={uid} ERROR: {exc}")
            continue

        rec_list = []
        for rank, r in enumerate(recs[:10], 1):
            # Fetch internship skills for display
            skills = (
                db.query(InternshipSkill.skill_name)
                .filter(InternshipSkill.internship_id == r.internship_id)
                .all()
            )
            skill_names = [s[0] for s in skills if s[0]]

            rec_list.append({
                "rank":           rank,
                "internship_id":  r.internship_id,
                "title":          r.title,
                "company":        r.company,
                "location":       r.location,
                "match_percentage": r.match_percentage,
                "matched_skills": r.matched_skills or [],
                "missing_skills": r.missing_skills or [],
                "required_skills": skill_names,
            })

        # Fetch user's skills for context
        user_skills = (
            db.query(Skill.skill_name)
            .filter(Skill.user_id == uid)
            .all()
        )
        user_skill_names = [s[0] for s in user_skills if s[0]]

        candidates.append({
            "user_id":           uid,
            "user_skills":       user_skill_names,
            "recommendations":   rec_list,
            "human_relevance":   None,
            # Instructions for the human reviewer:
            "_instructions": (
                "For each recommendation, set human_relevance to a list of "
                "internship_ids you judge RELEVANT for this user based on their "
                "skills and the internship requirements. Leave as null if you "
                "cannot judge. Do not copy match_percentage as your judgment."
            ),
        })
        print(f"  user={uid}  top10 recommendations captured for labeling")

    CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    CANDIDATES_PATH.write_text(
        json.dumps(candidates, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n  Candidate file written: {CANDIDATES_PATH}")
    print(f"  {len(candidates)} user(s) ? have a human reviewer fill in human_relevance.")
    print("  After labeling, run evaluate_recommendation_performance.py with that file.")

    return candidates


# ???????????????????????????????????????????????????????????????????????????????
# STEP 7 ? Existing Phase 0 skill-extraction results
# ???????????????????????????????????????????????????????????????????????????????

def load_skill_extraction_results() -> dict:
    _banner("STEP 7 ? EXISTING SKILL-EXTRACTION PERFORMANCE (Phase 0)")

    # Find the most-recent eval_llm_* report
    reports_dir = BACKEND / "data" / "eval_reports"
    llm_reports = sorted(reports_dir.glob("eval_llm_*.json"), reverse=True)

    if not llm_reports:
        print("  No Phase 0 eval reports found.")
        return {"status": "NOT AVAILABLE", "reason": "No eval reports in data/eval_reports/"}

    latest = llm_reports[0]
    data = json.loads(latest.read_text(encoding="utf-8"))
    agg  = data.get("aggregate", {})

    precision = agg.get("macro_precision")
    recall    = agg.get("macro_recall")
    f1        = agg.get("macro_f1")
    n_cases   = data.get("n_cases")
    extractor = data.get("extractor")

    print(f"  Report file : {latest.name}")
    print(f"  Extractor   : {extractor}")
    print(f"  Cases       : {n_cases} (including {agg.get('n_thin', 0)} thin/garbage)")
    print(f"  Precision   : {precision}")
    print(f"  Recall      : {recall}")
    print(f"  F1          : {f1}")
    print(f"  Thin clean rate: {agg.get('thin_clean_rate')}")

    return {
        "status":         "VERIFIED",
        "source_file":    latest.name,
        "extractor":      extractor,
        "n_cases":        n_cases,
        "n_thin":         agg.get("n_thin"),
        "macro_precision": precision,
        "macro_recall":   recall,
        "macro_f1":       f1,
        "thin_clean_rate": agg.get("thin_clean_rate"),
    }


# ???????????????????????????????????????????????????????????????????????????????
# STEP 8 ? Write reports
# ???????????????????????????????????????????????????????????????????????????????

def _fmt(v: Any, decimals: int = 4) -> str:
    if v is None:
        return "NOT AVAILABLE"
    if isinstance(v, float):
        return f"{v:.{decimals}f}"
    return str(v)


def write_reports(
    inventory:       dict,
    exec_results:    dict,
    signal_info:     dict,
    ranking_metrics: dict,
    skill_results:   dict,
    candidates:      list,
) -> tuple[Path, Path]:
    _banner("STEP 8 ? WRITING REPORTS")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

    lat = exec_results.get("latency_stats", {})

    # ?? JSON report ????????????????????????????????????????????????????????????
    report_json = {
        "generated_at":   timestamp,
        "dataset":        inventory,
        "recommendation_execution": {
            "users_evaluated":    exec_results.get("users_evaluated"),
            "successful_runs":    exec_results.get("successful_runs"),
            "failed_runs":        exec_results.get("failed_runs"),
            "avg_recs_returned": (
                round(
                    statistics.mean(
                        u["recommendation_count"]
                        for u in exec_results.get("per_user", [])
                        if u.get("recommendation_count") is not None
                    ), 2
                ) if exec_results.get("per_user") else None
            ),
            "per_user_summary": [
                {k: v for k, v in u.items() if k != "errors"}
                for u in exec_results.get("per_user", [])
            ],
        },
        "latency_seconds": {
            "measurement_notes": (
                "time.perf_counter() wall-clock time of RecommendationEngine."
                "get_recommendations(). Includes DB retrieval, pgvector similarity "
                "query, skill scoring, behavior profile, and result ranking. "
                "EXCLUDES Groq LLM explanation calls (those fire only on explicit "
                "/explain endpoint, not on list retrieval)."
            ),
            **lat,
        },
        "relevance_signals":  signal_info["signals"],
        "ranking_metrics":    ranking_metrics,
        "skill_extraction":   skill_results,
        "candidate_file":     str(CANDIDATES_PATH) if candidates else None,
    }

    json_path = REPORTS_DIR / "recommendation_system_performance.json"
    json_path.write_text(json.dumps(report_json, indent=2, ensure_ascii=False), encoding="utf-8")

    # ?? Markdown report ????????????????????????????????????????????????????????
    rm  = ranking_metrics
    se  = skill_results
    inv = inventory

    p5_str   = _fmt(rm.get("precision_at_5"))
    r5_str   = _fmt(rm.get("recall_at_5"))
    map_str  = _fmt(rm.get("map_at_5"))
    rm_note  = rm.get("status", "NOT AVAILABLE")

    lat_mean   = _fmt(lat.get("mean"))
    lat_median = _fmt(lat.get("median"))
    lat_p95    = _fmt(lat.get("p95"))
    lat_min    = _fmt(lat.get("min"))
    lat_max    = _fmt(lat.get("max"))
    lat_n      = lat.get("n", 0)

    se_p   = _fmt(se.get("macro_precision"))
    se_r   = _fmt(se.get("macro_recall"))
    se_f1  = _fmt(se.get("macro_f1"))
    se_n   = se.get("n_cases", "?")

    avg_recs = report_json["recommendation_execution"]["avg_recs_returned"]

    md = f"""# CareerAI Recommendation System Performance Report

Generated: {timestamp}

---

## Dataset

| Metric | Value |
|--------|-------|
| Total users | {inv.get('total_users')} |
| Users with resumes | {inv.get('users_with_resume')} |
| Users with resume embeddings | {inv.get('users_with_embedding')} |
| Users eligible for recommendations | {exec_results.get('users_evaluated')} |
| Total internships | {inv.get('total_internships')} |
| Active internships | {inv.get('active_internships')} |
| Internships with embeddings | {inv.get('internships_with_embeddings')} |
| Active internships with embeddings | {inv.get('active_internships_with_embeddings')} |
| Total interaction events | {inv.get('total_interaction_events')} |
| Total applications | {inv.get('total_applications')} |

---

## Recommendation Execution

| Metric | Value |
|--------|-------|
| Users evaluated | {exec_results.get('users_evaluated')} |
| Successful runs | {exec_results.get('successful_runs')} |
| Failed runs | {exec_results.get('failed_runs')} |
| Average recommendations returned | {avg_recs} |

---

## Latency

**Measurement scope:** `RecommendationEngine.get_recommendations()` ?
includes DB retrieval, pgvector similarity query, skill scoring, behavior
profile, and ranking. **Excludes** Groq LLM explanation calls (those fire
only on `/explain`, not on list retrieval).

| Stat | Value (seconds) |
|------|----------------|
| N (total timed runs) | {lat_n} |
| Mean | {lat_mean} |
| Median | {lat_median} |
| P95 | {lat_p95} |
| Min | {lat_min} |
| Max | {lat_max} |

---

## Recommendation Quality

**Status: {rm_note}**

| Metric | Value | Status |
|--------|-------|--------|
| Precision@5 | {p5_str} | {rm_note} |
| Recall@5 | {r5_str} | {rm_note} |
| MAP@5 | {map_str} | {rm_note} |

{rm.get('reason', '')}

---

## Existing Skill Extraction (Phase 0)

**Status: {se.get('status', 'NOT AVAILABLE')}**

Source file: `{se.get('source_file', 'n/a')}`

| Metric | Value |
|--------|-------|
| Precision (macro) | {se_p} |
| Recall (macro) | {se_r} |
| F1 (macro) | {se_f1} |
| Labeled cases | {se_n} |
| Thin/garbage cases | {se.get('n_thin', '?')} |
| Thin clean rate | {_fmt(se.get('thin_clean_rate'))} |

---

## Relevance Signal Summary

| Signal | Records | Users | Usable for P@5? | Confidence |
|--------|---------|-------|-----------------|------------|
"""
    for s in signal_info["signals"]:
        u = str(s.get("distinct_users", "n/a"))
        md += (f"| {s['signal']} | {s['total_records']} | {u} | "
               f"{s['can_serve_as_relevance']} | {s['confidence']} |\n")

    md += f"""
---

## Human-Labeling Candidate File

A machine-generated candidate file for human labeling has been written to:

```
{CANDIDATES_PATH}
```

This file lists top-10 recommendations for {len(candidates)} user(s) alongside
their skill profiles. A human reviewer should fill in `human_relevance` for
each user to create a legitimate controlled ground truth.

---

## Reproducibility

```bash
cd backend
python -m scripts.evaluate_recommendation_system --latency-runs {lat_n // max(1, exec_results.get('users_evaluated', 1))} --max-users {exec_results.get('users_evaluated', 5)}
```

---

## Scientific Validity

1. **P@5** ? {p5_str} ({rm_note})
2. **R@5** ? {r5_str} ({rm_note})
3. **MAP@5** ? {map_str} ({rm_note})
4. **Response time** ? {lat_mean}s mean ({lat_n} timed runs) ? COMPUTED
5. **Comparison with Geethanjali et al. [1]:** This is a **cross-paper
   contextual comparison**, not a controlled experiment. Datasets, relevance
   definitions, and evaluation protocols differ across papers.
"""

    md_path = REPORTS_DIR / "recommendation_system_performance.md"
    md_path.write_text(md, encoding="utf-8")

    print(f"  JSON: {json_path}")
    print(f"  MD:   {md_path}")
    return json_path, md_path


# ???????????????????????????????????????????????????????????????????????????????
# STEP 9 ? Final summary
# ???????????????????????????????????????????????????????????????????????????????

def print_final_summary(
    exec_results: dict,
    ranking_metrics: dict,
    skill_results: dict,
) -> None:
    _banner("RESEARCH PERFORMANCE SUMMARY")

    lat = exec_results.get("latency_stats", {})
    rm  = ranking_metrics
    se  = skill_results

    print()
    print("=" * 52)
    print("  CAREERAI RESEARCH PERFORMANCE SUMMARY")
    print("=" * 52)
    print()
    print("  Recommendation:")
    print(f"    P@5       = {_fmt(rm.get('precision_at_5'))}")
    print(f"    R@5       = {_fmt(rm.get('recall_at_5'))}")
    print(f"    MAP@5     = {_fmt(rm.get('map_at_5'))}")
    print(f"    Mean time = {_fmt(lat.get('mean'))} seconds  "
          f"(n={lat.get('n', 0)}, median={_fmt(lat.get('median'))}s, "
          f"p95={_fmt(lat.get('p95'))}s)")
    print()
    print("  Skill extraction (Phase 0):")
    print(f"    Precision = {_fmt(se.get('macro_precision'))}")
    print(f"    Recall    = {_fmt(se.get('macro_recall'))}")
    print(f"    F1        = {_fmt(se.get('macro_f1'))}")
    print(f"    Cases     = {se.get('n_cases', '?')}")
    print()

    # LaTeX row
    p5  = rm.get("precision_at_5")
    r5  = rm.get("recall_at_5")
    mp  = rm.get("map_at_5")
    lt  = lat.get("mean")

    p5_tex  = f"{p5:.2f}"  if p5  is not None else "TBD"
    r5_tex  = f"{r5:.2f}"  if r5  is not None else "TBD"
    mp_tex  = f"{mp:.2f}"  if mp  is not None else "TBD"
    lt_tex  = f"{lt:.2f}"  if lt  is not None else "TBD"

    print("  LaTeX table row (recommendation metrics):")
    print(f"  CareerAI (Ours) & {p5_tex} & {r5_tex} & {mp_tex} & {lt_tex} \\\\")
    print()

    # Scientific validity
    print("  SCIENTIFIC VALIDITY:")
    print()

    rm_status = rm.get("status", "NOT AVAILABLE")
    if rm_status == "NOT AVAILABLE":
        print("  [?] P@5 ? CANNOT be legitimately reported.")
        print(f"      Reason: {rm.get('reason', 'No valid ground truth.')}")
        print("  [?] R@5 ? CANNOT be legitimately reported. Same reason.")
        print("  [?] MAP ? CANNOT be legitimately reported. Same reason.")
    elif rm_status == "COMPUTED-IMPLICIT":
        print("  [~] P@5 ? CAN be reported WITH strong caveats.")
        print("      Source: implicit labels from applications table.")
        print("      NOT human-judged relevance. Must be disclosed in paper.")
        print("  [~] R@5 ? Same caveat as P@5.")
        print("  [~] MAP ? Same caveat as P@5.")
    else:
        print("  [?] P@5 / R@5 / MAP ? VERIFIED from controlled ground truth.")

    if lat.get("mean") is not None:
        print("  [?] Response time ? COMPUTED from real engine runs.")
        print(f"      {lat.get('n')} timed calls, mean={_fmt(lat.get('mean'))}s.")
        print("      Scope: retrieval + ranking (no Groq LLM explanation).")
    else:
        print("  [?] Response time ? NOT AVAILABLE (no eligible users).")

    print()
    print("  Comparison with Geethanjali et al. [1]:")
    print("  This is a CROSS-PAPER CONTEXTUAL COMPARISON, not a controlled")
    print("  head-to-head experiment. The two systems use different datasets,")
    print("  different relevance definitions, and different evaluation protocols.")
    print("  The table must include a footnote stating this explicitly.")
    print()
    print("  Required before claiming recommendation-quality improvement:")
    print("  ? Human reviewers must label the file at:")
    print(f"    {CANDIDATES_PATH}")
    print("  ? Then run: python evaluate_recommendation_performance.py")
    print("              --ground-truth data/recommendation_ground_truth.json")


# ???????????????????????????????????????????????????????????????????????????????
# MAIN
# ???????????????????????????????????????????????????????????????????????????????

def main() -> None:
    parser = argparse.ArgumentParser(
        description="CareerAI recommendation system evaluation harness"
    )
    parser.add_argument(
        "--latency-runs", type=int, default=3,
        help="Number of timed runs per user for latency benchmarking (default: 3)"
    )
    parser.add_argument(
        "--max-users", type=int, default=10,
        help="Maximum number of users to evaluate (default: 10)"
    )
    args = parser.parse_args()

    print()
    print("CareerAI Recommendation System Evaluation Harness")
    print(f"Started: {datetime.utcnow().isoformat()}Z")
    print(f"Latency runs per user: {args.latency_runs}")
    print(f"Max users: {args.max_users}")

    db = SessionLocal()
    try:
        inventory        = collect_dataset_inventory(db)
        eligible_users   = select_eligible_users(db, args.max_users)
        exec_results     = run_recommendation_engine(db, eligible_users, args.latency_runs)
        signal_info      = investigate_relevance_signals(db)
        ranking_metrics  = calculate_ranking_metrics(db, signal_info, eligible_users)
        skill_results    = load_skill_extraction_results()
        candidates       = generate_evaluation_candidates(db, eligible_users, max_users=10)
        json_path, md_path = write_reports(
            inventory, exec_results, signal_info,
            ranking_metrics, skill_results, candidates
        )
        print_final_summary(exec_results, ranking_metrics, skill_results)

        print()
        print("  Files created:")
        print(f"    {json_path}")
        print(f"    {md_path}")
        print(f"    {CANDIDATES_PATH}")

    finally:
        db.close()


if __name__ == "__main__":
    main()
