import sys
import os
import logging

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app.database import SessionLocal
from app.models.user import User
from app.models.resume import Resume
from app.services.resume_analyzer import ResumeAnalyzer

logging.basicConfig(level=logging.INFO)

db = SessionLocal()
user = db.query(User).first()
if not user:
    print("No user found in database!")
    sys.exit(1)

print(f"Using test user ID: {user.id}, Email: {user.email}")

resume_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../test_resumes'))
print(f"Resume dir: {resume_dir}")
resumes = [f for f in os.listdir(resume_dir) if f.endswith(('.pdf', '.docx'))]
print(f"Found {len(resumes)} test resumes: {resumes}")

# Clean up existing resume for this user if any
db.query(Resume).filter(Resume.user_id == user.id).delete()
db.commit()

for filename in resumes:
    path = os.path.join(resume_dir, filename)
    print(f"\n==========================================")
    print(f"Processing {filename} at {path}")
    print(f"==========================================")
    try:
        # Check actual Resume model fields: file_name, file_url, file_size, file_type
        file_size = os.path.getsize(path)
        file_type = "pdf" if filename.endswith(".pdf") else "docx"

        resume = Resume(
            user_id=user.id,
            file_name=filename,
            file_url=path,
            file_size=file_size,
            file_type=file_type
        )
        db.add(resume)
        db.commit()
        db.refresh(resume)

        with open(path, "rb") as f:
            file_bytes = f.read()

        # Test text extraction and analysis directly or mock _download_file for local files
        original_download = ResumeAnalyzer._download_file
        ResumeAnalyzer._download_file = lambda url: file_bytes

        try:
            print(f"Created Resume record ID {resume.id}, running process_resume...")
            ResumeAnalyzer.process_resume(resume.id, user.id)
            print(f"Successfully processed Resume ID {resume.id}")
        finally:
            ResumeAnalyzer._download_file = original_download

        # Delete resume record for next iteration to avoid unique constraint on user_id
        db.delete(resume)
        db.commit()

    except Exception as e:
        print(f"Error processing {filename}: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
db.close()
