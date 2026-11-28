import os
import sys
from io import BytesIO

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.database import SessionLocal
from app.models.resume_analysis import ResumeAnalysis
from app.models.resume import Resume
from app.services.resume_analyzer import ResumeAnalyzer

def extract_text_from_file(file_bytes: bytes, file_type: str) -> str:
    ft = file_type.lower()
    if "pdf" in ft:
        try:
            with pdfplumber.open(BytesIO(file_bytes)) as pdf:
                return "\n".join(page.extract_text() or "" for page in pdf.pages)
        except Exception as e:
            raise ValueError(f"Failed to extract PDF: {e}")
    elif "docx" in ft or "wordprocessingml" in ft:
        try:
            doc = Document(BytesIO(file_bytes))
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception as e:
            raise ValueError(f"Failed to extract DOCX: {e}")
    else:
        # Fallback text decode
        try:
            return file_bytes.decode("utf-8", errors="ignore")
        except Exception as e:
            raise ValueError(f"Failed to decode file bytes: {e}")

def main():
    db = SessionLocal()

    try:
        analyses = db.query(ResumeAnalysis).all()
        print(f"Total ResumeAnalysis records found: {len(analyses)}\n")

        total_records = len(analyses)
        diff_count = 0
        unchanged_count = 0
        synthetic_count = 0

        for analysis in analyses:
            rec_id = analysis.id
            user_id = analysis.user_id
            resume_id = analysis.resume_id
            old_skills = analysis.extracted_skills or []
            # Ensure old_skills are normalized for accurate comparison or use as stored
            old_skills_sorted = sorted(list(set(old_skills)))

            print(f"--- Analysis ID: {rec_id} | User ID: {user_id} | Resume ID: {resume_id} ---")

            # Check for synthetic / test data indicators
            is_synthetic = False
            synthetic_reasons = []
            if not resume_id:
                is_synthetic = True
                synthetic_reasons.append("resume_id is None")

            # Fetch resume and file if resume_id exists
            new_skills = []
            file_downloaded = False
            if resume_id:
                resume = db.query(Resume).filter(Resume.id == resume_id).first()
                if resume:
                    file_url = resume.file_url
                    file_type = resume.file_type
                    print(f"  Resume File Name: {resume.file_name} | Type: {file_type} | URL/Key: {file_url}")
                    try:
                        file_bytes = ResumeAnalyzer._download_file(resume.file_url)
                        file_downloaded = True
                        text = ResumeAnalyzer._extract_text(file_bytes, resume.file_type)
                        # Re-run the exact skill extraction path used by live upload (SkillExtractor.extract_skills on text, normalized)
                        raw_extracted = SkillExtractor.extract_skills(text)
                        new_skills = SkillExtractor.normalize_skills(raw_extracted)
                    except Exception as e:
                        print(f"  [ERROR] Failed to download or extract file via ResumeAnalyzer: {e}")
                else:
                    print(f"  [WARNING] Resume record {resume_id} not found in database!")
                    is_synthetic = True
                    synthetic_reasons.append("Resume record missing in DB")
            else:
                synthetic_reasons.append("resume_id is null")

            new_skills_sorted = sorted(list(set(new_skills)))

            # Check if old skills look suspiciously round/clean or empty while text exists
            if len(old_skills_sorted) > 0 and all(s in ["python", "sql", "javascript", "fastapi", "react", "docker"] for s in old_skills_sorted) and len(old_skills_sorted) <= 5:
                # Might be synthetic, but let's check further
                pass

            added = sorted(list(set(new_skills_sorted) - set(old_skills_sorted)))
            removed = sorted(list(set(old_skills_sorted) - set(new_skills_sorted)))

            print(f"  OLD Stored Skills ({len(old_skills_sorted)}): {old_skills_sorted}")
            print(f"  NEW Extracted Skills ({len(new_skills_sorted)}): {new_skills_sorted}")
            print(f"  Diff -> Added: {added} | Removed: {removed}")

            if old_skills_sorted != new_skills_sorted:
                diff_count += 1
                print(f"  Status: DIFFERENT")
            else:
                unchanged_count += 1
                print(f"  Status: UNCHANGED")

            if is_synthetic:
                synthetic_count += 1
                print(f"  [SYNTHETIC / TEST FLAG] Flagged as synthetic/test data. Reasons: {', '.join(synthetic_reasons)}")
            print()

        print("="*60)
        print("SUMMARY:")
        print(f"Total ResumeAnalysis records: {total_records}")
        print(f"Records showing a real skill difference: {diff_count}")
        print(f"Records unchanged: {unchanged_count}")
        print(f"Records flagged as synthetic/test/fixture: {synthetic_count}")
        print("="*60)

    finally:
        db.close()

if __name__ == "__main__":
    main()
