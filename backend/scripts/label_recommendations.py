"""
scripts/label_recommendations.py

Interactive human-labeling tool for recommendation relevance.

Loads data/recommendation_evaluation_candidates.json, walks you through
every user + recommendation, asks "Relevant? [y/n/s/q]", and saves results
to data/recommendation_ground_truth.json.

Controls
--------
  y  = relevant (1)
  n  = not relevant (0)
  s  = skip this internship (not saved to ground truth)
  q  = quit and save progress so far

Resuming
--------
If data/recommendation_ground_truth.json already exists, already-labeled
(user_id, internship_id) pairs are skipped automatically.  Run the script
again to continue where you left off.

Usage (from backend/):
    python -m scripts.label_recommendations
    python -m scripts.label_recommendations --candidates data/recommendation_evaluation_candidates.json
    python -m scripts.label_recommendations --output data/recommendation_ground_truth.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

CANDIDATES_DEFAULT = BACKEND / "data" / "recommendation_evaluation_candidates.json"
OUTPUT_DEFAULT     = BACKEND / "data" / "recommendation_ground_truth.json"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_json(path: Path) -> list | dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _sep(char: str = "-", width: int = 60) -> None:
    print(char * width)


def _header(text: str) -> None:
    _sep("=")
    print(f"  {text}")
    _sep("=")


def _ask(prompt: str, valid: set[str]) -> str:
    while True:
        raw = input(prompt).strip().lower()
        if raw in valid:
            return raw
        print(f"  Please enter one of: {', '.join(sorted(valid))}")


# ---------------------------------------------------------------------------
# Load existing ground truth (for resume support)
# ---------------------------------------------------------------------------

def load_existing_labels(output_path: Path) -> dict[tuple[int, int], int]:
    """
    Returns {(user_id, internship_id): human_relevance} for every entry
    already saved.  Used to skip already-labeled pairs on resume.
    """
    if not output_path.exists():
        return {}
    try:
        data = _load_json(output_path)
        result = {}
        for user_block in data.get("users", []):
            uid = user_block["user_id"]
            for item in user_block.get("labeled_recommendations", []):
                iid = item["internship_id"]
                rel = item.get("human_relevance")
                if rel is not None:
                    result[(uid, iid)] = rel
        return result
    except Exception as exc:
        print(f"  Warning: could not parse existing output file: {exc}")
        return {}


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def _display_user(user: dict, index: int, total: int) -> None:
    _header(f"USER {index}/{total}  (user_id={user['user_id']})")
    skills = user.get("user_skills") or []
    if skills:
        print(f"  Skills: {', '.join(skills)}")
    else:
        print("  Skills: (none recorded)")
    print()


def _display_recommendation(rec: dict) -> None:
    _sep("-", 50)
    print(f"  Rank            : {rec['rank']}")
    print(f"  Internship ID   : {rec['internship_id']}")
    print(f"  Title           : {rec['title']}")
    print(f"  Company         : {rec['company']}")
    print(f"  Location        : {rec['location']}")

    req = rec.get("required_skills") or []
    if req:
        print(f"  Required skills : {', '.join(req)}")
    else:
        print("  Required skills : (none listed)")

    matched = rec.get("matched_skills") or []
    missing = rec.get("missing_skills") or []
    if matched:
        print(f"  Matched skills  : {', '.join(matched)}")
    if missing:
        print(f"  Missing skills  : {', '.join(missing)}")

    print(f"  System match %  : {rec.get('match_percentage', 0.0):.1f}%  "
          f"(informational only -- do NOT use this as your relevance judgment)")
    _sep("-", 50)


# ---------------------------------------------------------------------------
# Core labeling loop
# ---------------------------------------------------------------------------

def run_labeling(
    candidates_path: Path,
    output_path: Path,
) -> None:
    # ── Load candidates ───────────────────────────────────────────────────
    if not candidates_path.exists():
        print(f"ERROR: candidates file not found: {candidates_path}")
        sys.exit(1)

    candidates = _load_json(candidates_path)
    if not isinstance(candidates, list):
        print("ERROR: candidates file must be a JSON array.")
        sys.exit(1)

    total_users = len(candidates)
    print()
    _header("CareerAI Recommendation Labeling Tool")
    print(f"  Candidates file : {candidates_path}")
    print(f"  Output file     : {output_path}")
    print(f"  Users to label  : {total_users}")
    print()
    print("  For each recommendation, judge whether the internship is")
    print("  RELEVANT to the user based on their skills and the role.")
    print()
    print("  Controls:")
    print("    y = relevant       n = not relevant")
    print("    s = skip (not saved)   q = quit and save progress")
    print()

    # ── Load existing labels (resume support) ────────────────────────────
    existing = load_existing_labels(output_path)
    if existing:
        print(f"  Resuming: {len(existing)} pair(s) already labeled -- skipping them.")
        print()

    # ── Build output structure ────────────────────────────────────────────
    # We keep a dict keyed by user_id so resume-merge is straightforward.
    # At save time we serialise to a list.
    labeled_map: dict[int, dict] = {}

    # Pre-populate from existing labels so they are preserved on save.
    if output_path.exists():
        try:
            existing_data = _load_json(output_path)
            for ub in existing_data.get("users", []):
                labeled_map[ub["user_id"]] = ub
        except Exception:
            pass

    total_labeled = 0
    total_relevant = 0
    quit_requested = False

    for u_idx, user in enumerate(candidates, 1):
        uid = user["user_id"]
        recs = user.get("recommendations") or []
        user_skills = user.get("user_skills") or []

        # Check if every recommendation for this user is already labeled
        already_done = all(
            (uid, r["internship_id"]) in existing
            for r in recs
            if r.get("internship_id") is not None
        )
        if already_done and recs:
            print(f"  User {uid}: all {len(recs)} recommendations already labeled -- skipping.")
            continue

        _display_user(user, u_idx, total_users)

        # Ensure this user has a slot in labeled_map
        if uid not in labeled_map:
            labeled_map[uid] = {
                "user_id": uid,
                "user_skills": user_skills,
                "labeled_recommendations": [],
            }

        # Build set of already-labeled internship IDs for this user
        already_labeled_iids = {
            item["internship_id"]
            for item in labeled_map[uid]["labeled_recommendations"]
        }

        for rec in recs:
            iid = rec.get("internship_id")
            if iid is None:
                continue

            # Skip already-labeled pairs
            if iid in already_labeled_iids:
                print(f"  [skip] Rank {rec['rank']} internship_id={iid} already labeled.")
                continue

            _display_recommendation(rec)

            answer = _ask(
                f"\n  Relevant to this user? [y/n/s/q]: ",
                {"y", "n", "s", "q"},
            )

            if answer == "q":
                print("\n  Quit requested. Saving progress...")
                quit_requested = True
                break

            if answer == "s":
                print("  Skipped (not saved).")
                continue

            relevance = 1 if answer == "y" else 0
            labeled_map[uid]["labeled_recommendations"].append({
                "rank":             rec["rank"],
                "internship_id":    iid,
                "title":            rec.get("title", ""),
                "company":          rec.get("company", ""),
                "human_relevance":  relevance,
            })

            total_labeled += 1
            if relevance == 1:
                total_relevant += 1

            print(f"  Saved: relevant={relevance}")
            print()

        if quit_requested:
            break

        print(f"\n  Done with user {uid}.\n")

    # ── Save ground truth ─────────────────────────────────────────────────
    output = {
        "meta": {
            "generated_by":   "scripts/label_recommendations.py",
            "candidates_file": str(candidates_path),
            "labeled_at":     datetime.utcnow().isoformat() + "Z",
            "relevance_definition": (
                "human_relevance=1 means a human reviewer judged this internship "
                "RELEVANT to the user based on the user's listed skills and the "
                "internship's required skills. 0 means not relevant."
            ),
            "note": (
                "This is a human-judged ground truth. It may be used as input to "
                "evaluate_recommendation_performance.py after converting to the "
                "required format (see recommendation_ground_truth_schema.md)."
            ),
        },
        "users": list(labeled_map.values()),
    }
    _save_json(output_path, output)

    # ── Summary ───────────────────────────────────────────────────────────
    print()
    _header("LABELING SUMMARY")
    users_with_labels = sum(
        1 for ub in labeled_map.values()
        if ub["labeled_recommendations"]
    )
    total_labels_all = sum(
        len(ub["labeled_recommendations"])
        for ub in labeled_map.values()
    )
    total_relevant_all = sum(
        item["human_relevance"]
        for ub in labeled_map.values()
        for item in ub["labeled_recommendations"]
    )

    print(f"  Users with at least one label : {users_with_labels}")
    print(f"  Total recommendations labeled : {total_labels_all}")
    print(f"  Relevant (human_relevance=1)  : {total_relevant_all}")
    print(f"  Not relevant (human_relevance=0): {total_labels_all - total_relevant_all}")
    print(f"  Output file                   : {output_path}")
    print()

    if quit_requested:
        print("  Run this script again to continue labeling from where you left off.")
    else:
        print("  All users processed.")
        print()
        print("  Next step: convert to evaluate_recommendation_performance.py format:")
        print("    python -m scripts.convert_labels_to_ground_truth")
        print("  Or run the evaluator directly:")
        print("    python evaluate_recommendation_performance.py \\")
        print("      --ground-truth data/recommendation_ground_truth.json")
    print()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Interactive relevance labeling for CareerAI recommendations"
    )
    parser.add_argument(
        "--candidates",
        default=str(CANDIDATES_DEFAULT),
        help="Path to recommendation_evaluation_candidates.json",
    )
    parser.add_argument(
        "--output",
        default=str(OUTPUT_DEFAULT),
        help="Path to write recommendation_ground_truth.json",
    )
    args = parser.parse_args()

    run_labeling(
        candidates_path=Path(args.candidates),
        output_path=Path(args.output),
    )


if __name__ == "__main__":
    main()
