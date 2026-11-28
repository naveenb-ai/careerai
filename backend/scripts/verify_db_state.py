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

TARGET_USER_IDS = [3, 4, 5, 2]

def main():
    db = SessionLocal()
    try:
        print("=== FRESH DATABASE INSPECTION FOR TARGET USERS ===\n")
        for u_id in TARGET_USER_IDS:
            resume = db.query(Resume).filter(Resume.user_id == u_id).first()
            analysis = db.query(ResumeAnalysis).filter(ResumeAnalysis.user_id == u_id).first()
            skills = db.query(Skill).filter(Skill.user_id == u_id).all()
            recs = db.query(Recommendation).filter(Recommendation.user_id == u_id).all()

            ext_skills = sorted(analysis.extracted_skills) if analysis and analysis.extracted_skills else []
            skill_table = sorted([s.skill_name for s in skills])
            rec_count = len(recs)
            # sort recs by ranking score or id if available
            top_recs = sorted(recs, key=lambda r: getattr(r, 'ranking_score', 0), reverse=True)[:3]
            top_recs_summary = [(r.internship_id, getattr(r, 'match_percentage', getattr(r, 'score', 'N/A')), getattr(r, 'ranking_score', 'N/A')) for r in top_recs]

            print(f"User ID: {u_id} | Resume ID: {resume.id if resume else 'N/A'} ({resume.file_name if resume else 'N/A'})")
            print(f"  1. ResumeAnalysis.extracted_skills ({len(ext_skills)}): {ext_skills}")
            print(f"  2. Current Skill table rows ({len(skill_table)}): {skill_table}")
            print(f"  3. Recommendations count: {rec_count}")
            print(f"     Top 3 recommendations (internship_id, match_percentage, ranking_score): {top_recs_summary}")
            print("-" * 70)

    finally:
        db.close()

if __name__ == "__main__":
    main()
