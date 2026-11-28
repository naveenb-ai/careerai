import os
import sys
from dotenv import load_dotenv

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
    "cabd66a8-6b14-4347-9ab6-65208cf31316",  # User 3
    "aec7cd1d-4b20-429a-b956-94626406124f",  # User 4
    "494fe8fa-9acf-466b-8db2-9268152c7fc8",  # User 5
    "d59d2920-11fe-4be2-9b5c-cfd7034f760a"   # User 2
]

def main():
    db = SessionLocal()
    try:
        print("=== EXECUTING SCOPED SKILL MIGRATION & RECOMMENDATION RECOMPUTATION ===\n")
        engine = RecommendationEngine(db)

        for res_id in TARGET_RESUME_IDS:
            resume = db.query(Resume).filter(Resume.id == res_id).first()
            if not resume:
                print(f"[WARNING] Resume {res_id} not found in DB.")
                continue

            user_id = resume.user_id
            analysis = db.query(ResumeAnalysis).filter(ResumeAnalysis.resume_id == res_id).first()
            if not analysis:
                print(f"[WARNING] ResumeAnalysis for resume {res_id} not found. Creating new analysis record.")
                analysis = ResumeAnalysis(user_id=user_id, resume_id=resume.id)
                db.add(analysis)
                db.flush()

            # Compute new skills from file
            file_bytes = ResumeAnalyzer._download_file(resume.file_url)
            text = ResumeAnalyzer._extract_text(file_bytes, resume.file_type)
            raw_extracted = SkillExtractor.extract_skills(text)
            new_skills = sorted(list(set(SkillExtractor.normalize_skills(raw_extracted))))

            print(f"Processing User ID: {user_id} (Resume ID: {resume.id})")
            print(f"  Old extracted_skills: {analysis.extracted_skills}")
            print(f"  New extracted_skills: {new_skills}")

            # 1. Update ResumeAnalysis.extracted_skills
            analysis.extracted_skills = list(new_skills)
            db.add(analysis)
            db.flush()

            # 2. Update Skill table rows for user_id
            db.query(Skill).filter(Skill.user_id == user_id).delete()
            for s_name in new_skills:
                db.add(Skill(user_id=user_id, skill_name=s_name))

            db.commit()
            print(f"  -> Successfully updated ResumeAnalysis and Skill table.")

            # 3. Refresh recommendations
            recs = engine.refresh_for_user(user_id)
            print(f"  -> Refreshed recommendations: {len(recs)} generated.")
            print("-" * 70)

        print("\n=== MIGRATION AND RECOMPUTATION COMPLETED SUCCESSFULLY ===")
    except Exception as e:
        db.rollback()
        print(f"[ERROR] Migration failed: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    main()
