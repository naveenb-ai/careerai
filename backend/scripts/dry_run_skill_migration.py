import os
import sys
from dotenv import load_dotenv

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

from app.database import SessionLocal
from app.models.resume_analysis import ResumeAnalysis
from app.models.resume import Resume
from app.models.skill import Skill
from app.models.recommendation import Recommendation
from app.services.resume_analyzer import ResumeAnalyzer
from app.services.skill_extractor import SkillExtractor
from app.services.recommendation_engine import RecommendationEngine

TARGET_RESUME_IDS = [
    "cabd66a8-6b14-4347-9ab6-65208cf31316", # User 3
    "aec7cd1d-4b20-429a-b956-94626406124f", # User 4
    "494fe8fa-9acf-466b-8db2-9268152c7fc8", # User 5
    "d59d2920-11fe-4be2-9b5c-cfd7034f760a"  # User 2
]

def main():
    db = SessionLocal()
    try:
        print("=== DRY RUN: SCOPED SKILL MIGRATION & RECOMMENDATION RECOMPUTATION ===\n")

        for res_id in TARGET_RESUME_IDS:
            resume = db.query(Resume).filter(Resume.id == res_id).first()
            if not resume:
                print(f"[WARNING] Resume {res_id} not found in DB.")
                continue

            user_id = resume.user_id
            analysis = db.query(ResumeAnalysis).filter(ResumeAnalysis.resume_id == res_id).first()
            old_extracted_skills = sorted(list(set(analysis.extracted_skills))) if analysis and analysis.extracted_skills else []

            old_skill_rows = sorted([s.skill_name for s in db.query(Skill).filter(Skill.user_id == user_id).all()])
            old_recs = db.query(Recommendation).filter(Recommendation.user_id == user_id).all()
            old_recs_summary = [(r.internship_id, getattr(r, 'match_score', getattr(r, 'score', 'N/A'))) for r in old_recs]

            print(f"--- User ID: {user_id} | Resume ID: {resume.id} ({resume.file_name}) ---")
            print(f"  Old ResumeAnalysis.extracted_skills ({len(old_extracted_skills)}): {old_extracted_skills}")
            print(f"  Old Skill table rows ({len(old_skill_rows)}): {old_skill_rows}")
            print(f"  Old Recommendations count: {len(old_recs)}")
            print(f"  Old Recommendations (internship_id, match_score): {old_recs_summary}")

            # Compute new skills from file
            try:
                file_bytes = ResumeAnalyzer._download_file(resume.file_url)
                text = ResumeAnalyzer._extract_text(file_bytes, resume.file_type)
                raw_extracted = SkillExtractor.extract_skills(text)
                new_skills = sorted(list(set(SkillExtractor.normalize_skills(raw_extracted))))
            except Exception as e:
                print(f"  [ERROR] Failed to download/extract file for new skills: {e}")
                continue

            print(f"  New Computed Skills ({len(new_skills)}): {new_skills}")
            print(f"  New Skill table rows will be: {new_skills}")

            # Simulate recommendation engine recomputation
            # We can calculate simulated match scores or show what RecommendationEngine.refresh_for_user would do
            print(f"  Action planned: Update ResumeAnalysis.extracted_skills, replace Skill table rows with new skills, and run RecommendationEngine.refresh_for_user({user_id}).")
            print("-" * 70)

    finally:
        db.close()

if __name__ == "__main__":
    main()
