"""
backend/scripts/backfill_taxonomy_dry_run.py

Dry-run-only taxonomy backfill script for existing ResumeAnalysis records.
Scans all resume analyses, parses extracted skills against the current canonical skill taxonomy,
reports schema versioning and proposed updates, and writes zero database changes.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))

from app.database import SessionLocal
from app.models.resume_analysis import ResumeAnalysis
from app.services.skill_taxonomy import normalize_skill


def dry_run_backfill():
    print("=== TAXONOMY BACKFILL DRY RUN ===")
    db = SessionLocal()
    try:
        analyses = db.query(ResumeAnalysis).all()
        print(f"Found {len(analyses)} ResumeAnalysis records in database.\n")

        total_checked = 0
        total_changed = 0

        for ra in analyses:
            total_checked += 1
            skills = ra.extracted_skills or []
            normalized_skills = []
            dropped_skills = []

            for s in skills:
                canonical = normalize_skill(s)
                if canonical:
                    if canonical not in normalized_skills:
                        normalized_skills.append(canonical)
                else:
                    dropped_skills.append(s)

            current_version = getattr(ra, "version", 1)
            proposed_version = 2

            changed = (set(skills) != set(normalized_skills)) or (current_version < proposed_version)
            if changed:
                total_changed += 1

            print(f"ResumeAnalysis ID: {ra.id} (User ID: {ra.user_id}, Resume ID: {ra.resume_id})")
            print(f"  Current Version: {current_version} -> Proposed Version: {proposed_version}")
            print(f"  Existing Skills ({len(skills)}): {skills}")
            print(f"  Normalized Skills ({len(normalized_skills)}): {normalized_skills}")
            if dropped_skills:
                print(f"  Dropped Non-Canonical Terms ({len(dropped_skills)}): {dropped_skills}")
            print(f"  Status: {'WOULD UPDATE' if changed else 'NO CHANGE NEEDED'}\n")

        print("=== DRY RUN SUMMARY ===")
        print(f"Total Records Scanned: {total_checked}")
        print(f"Records Requiring Taxonomy/Version Update: {total_changed}")
        print(f"Records Up-to-Date: {total_checked - total_changed}")
        print("[DRY RUN COMPLETE] Zero database mutations performed.")

    finally:
        db.close()


if __name__ == "__main__":
    dry_run_backfill()
