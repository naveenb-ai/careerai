import os
import sys
from io import BytesIO
from dotenv import load_dotenv

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

from app.database import SessionLocal
from app.models.resume_analysis import ResumeAnalysis
from app.models.resume import Resume
from app.services.resume_analyzer import ResumeAnalyzer
from app.services.skill_extractor import SkillExtractor

TARGET_RESUME_IDS = [
    "cabd66a8-6b14-4347-9ab6-65208cf31316",
    "aec7cd1d-4b20-429a-b956-94626406124f",
    "494fe8fa-9acf-466b-8db2-9268152c7fc8",
    "d59d2920-11fe-4be2-9b5c-cfd7034f760a"
]

def main():
    db = SessionLocal()
    try:
        print("--- STANDALONE REAL RESUME TAXONOMY EXTRACTION & DIFF CHECK ---")
        for res_id in TARGET_RESUME_IDS:
            resume = db.query(Resume).filter(Resume.id == res_id).first()
            if not resume:
                print(f"\n[WARNING] Resume record {res_id} not found in DB.")
                continue

            analysis = db.query(ResumeAnalysis).filter(ResumeAnalysis.resume_id == res_id).first()
            old_skills = sorted(list(set(analysis.extracted_skills))) if analysis and analysis.extracted_skills else []

            print(f"\nResume ID: {resume.id}")
            print(f"File Name: {resume.file_name} | Type: {resume.file_type}")
            print(f"File URL: {resume.file_url}")
            print(f"OLD Stored Skills ({len(old_skills)}): {old_skills}")

            try:
                # Download file bytes using ResumeAnalyzer's download method
                file_bytes = ResumeAnalyzer._download_file(resume.file_url)
                # Extract text using ResumeAnalyzer's extraction method
                text = ResumeAnalyzer._extract_text(file_bytes, resume.file_type)
                # Run SkillExtractor and normalize
                raw_extracted = SkillExtractor.extract_skills(text)
                new_skills = sorted(list(set(SkillExtractor.normalize_skills(raw_extracted))))

                print(f"NEW Extracted Skills ({len(new_skills)}): {new_skills}")

                added = sorted(list(set(new_skills) - set(old_skills)))
                removed = sorted(list(set(old_skills) - set(new_skills)))
                print(f"Diff -> Added: {added} | Removed: {removed}")
                if old_skills == new_skills:
                    print("Status: UNCHANGED")
                else:
                    print("Status: DIFFERENT")

            except Exception as e:
                print(f"[ERROR] Failed to download or extract: {e}")

    finally:
        db.close()

if __name__ == "__main__":
    main()
