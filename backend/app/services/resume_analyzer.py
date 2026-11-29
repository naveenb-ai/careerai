import re
import logging
import time
import traceback
from datetime import date, datetime
from io import BytesIO
from typing import Any

import pdfplumber
from docx import Document
from sqlalchemy import delete, select

from app.database import SessionLocal
from app.models.resume import Resume
from app.models.resume_analysis import ResumeAnalysis
from app.models.skill import Skill
from app.models.experience import Experience
from app.models.project import Project
from app.services.skill_extractor import SkillExtractor
from app.services.r2_storage import get_storage

logger = logging.getLogger(__name__)


class ResumeAnalyzer:
    @staticmethod
    def process_resume(resume_id: str, user_id: int) -> None:
        # ── Observability: wall-clock start ───────────────────────────────────
        _t0 = time.monotonic()
        _quality: dict[str, Any] = {
            "resume_id": str(resume_id),
            "user_id": user_id,
            "extracted_text_length": None,
            "sections_detected": [],
            "skill_count_extracted": None,
            "experience_rows_created": None,
            "experience_rows_with_dates": None,
            "project_rows_created": None,
            "project_rows_with_technologies": None,
            # Whether the resume embedding was built from skills only or from
            # a richer text representation. See AUDIT.md §embedding_input_source.
            "embedding_input_source": None,
            "processing_duration_ms": None,
            "exception": None,
        }

        db = SessionLocal()
        try:
            resume = db.execute(
                select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
            ).scalar_one_or_none()
            if not resume:
                return
            file_bytes = ResumeAnalyzer._download_file(resume.file_url)
            text = ResumeAnalyzer._extract_text(file_bytes, resume.file_type)

            # ── metric 1: extracted_text_length ───────────────────────────────
            _quality["extracted_text_length"] = len(text)

            analysis = ResumeAnalyzer._analyze(text)

            # ── metrics 2 & 3: sections_detected, skill_count_extracted ───────
            _TRACKED_SECTIONS = ("education", "experience", "projects", "skills", "certifications")
            _quality["sections_detected"] = [
                s for s in _TRACKED_SECTIONS if analysis.get(s)
            ]
            _quality["skill_count_extracted"] = len(analysis.get("skills", []))

            ResumeAnalyzer._persist(db, user_id, resume.id, analysis)

            # ── metrics 4 & 5: row counts from DB (authoritative post-persist) ─
            exp_rows = db.execute(
                select(Experience).where(Experience.user_id == user_id)
            ).scalars().all()
            _quality["experience_rows_created"] = len(exp_rows)
            _quality["experience_rows_with_dates"] = sum(
                1 for r in exp_rows if r.start_date is not None
            )

            proj_rows = db.execute(
                select(Project).where(Project.user_id == user_id)
            ).scalars().all()
            _quality["project_rows_created"] = len(proj_rows)
            _quality["project_rows_with_technologies"] = sum(
                1 for r in proj_rows if r.technologies is not None
            )

            # ── metric 6: embedding_input_source ──────────────────────────────
            # _persist builds the embedding from skill_names only (not from the
            # full extracted text). This is logged here so the audit finding is
            # confirmed per-resume in the logs rather than only in source review.
            skill_names_used = [s.strip().lower() for s in analysis.get("skills", []) if s and s.strip()]
            _quality["embedding_input_source"] = (
                "skills_only" if skill_names_used else "none_no_skills_extracted"
            )

        except Exception as exc:
            # ── metric 8: exception logging ───────────────────────────────────
            # Capture the full traceback without altering existing swallow behaviour.
            tb_str = traceback.format_exc()
            _quality["exception"] = tb_str
            try:
                err_db = SessionLocal()
                try:
                    err_resume = err_db.execute(
                        select(Resume).where(Resume.id == resume_id)
                    ).scalar_one_or_none()
                    if err_resume:
                        err_resume.processing_failed = True
                        err_resume.failure_detail = str(exc) or "Unknown background processing error"
                        err_db.commit()
                finally:
                    err_db.close()
            except Exception as inner_exc:
                logger.error("Failed to mark resume processing failure in DB: %s", inner_exc)
            raise
        finally:
            # ── metric 7: processing_duration_ms ──────────────────────────────
            _quality["processing_duration_ms"] = round((time.monotonic() - _t0) * 1000, 1)
            logger.info("resume_analysis.quality_log %s", _quality)
            db.close()

    @staticmethod
    def _download_file(file_url: str) -> bytes:
        """
        Download a resume file using authenticated storage access.

        Handles both new storage keys and legacy public URLs.
        For keys: uses authenticated backend download via service credentials.
        For legacy URLs: validates against our project/bucket, extracts key,
        then downloads via authenticated storage access.
        No unauthenticated public fallback.
        """
        from app.config import settings
        from app.services.r2_storage import get_storage

        storage = get_storage()

        # Check if this is a legacy public URL or a storage key
        if file_url and str(file_url).lower().startswith("http"):
            # Legacy URL: validate it belongs to our project/bucket
            key = storage.parse_legacy_url(file_url)
            if not key:
                raise ValueError(
                    f"Legacy resume URL does not match configured Supabase project/bucket: {file_url}"
                )
        else:
            # New format: key directly
            key = file_url

        if not key:
            raise ValueError("No valid storage key or URL found for resume")

        # Download using authenticated service credentials
        return storage.download_private(key)

    @staticmethod
    def _extract_text(file_bytes: bytes, file_type: str) -> str:
        if file_type == "pdf":
            return ResumeAnalyzer._extract_pdf(file_bytes)
        if file_type == "docx":
            return ResumeAnalyzer._extract_docx(file_bytes)
        raise ValueError("Unsupported file type")

    @staticmethod
    def _extract_pdf(file_bytes: bytes) -> str:
        try:
            with pdfplumber.open(BytesIO(file_bytes)) as pdf:
                return "\n".join(page.extract_text() or "" for page in pdf.pages)
        except Exception as exc:
            raise ValueError("Corrupted PDF file") from exc

    @staticmethod
    def _extract_docx(file_bytes: bytes) -> str:
        try:
            doc = Document(BytesIO(file_bytes))
            return "\n".join(p.text for p in doc.paragraphs if p.text)
        except Exception as exc:
            raise ValueError("Corrupted DOCX file") from exc

    @staticmethod
    def _analyze(text: str) -> dict[str, Any]:
        name = ResumeAnalyzer._extract_name(text)
        email = ResumeAnalyzer._first_match(r"[\w\.-]+@[\w\.-]+", text)
        phone = ResumeAnalyzer._first_match(r"\+?\d[\d\s().-]{7,}\d", text)
        sections = ResumeAnalyzer._split_sections(text)

        skills = SkillExtractor.normalize_skills(
            SkillExtractor.extract_skills(sections.get("skills", text))
        )
        education = ResumeAnalyzer._split_lines(sections.get("education", ""))
        experience = ResumeAnalyzer._split_lines(sections.get("experience", ""))
        projects = ResumeAnalyzer._split_lines(sections.get("projects", ""))
        certifications = ResumeAnalyzer._split_lines(sections.get("certifications", ""))

        missing_sections = []
        if not name:
            missing_sections.append("name")
        if not email:
            missing_sections.append("email")
        if not phone:
            missing_sections.append("phone")
        if not skills:
            missing_sections.append("skills")
        if not education:
            missing_sections.append("education")
        if not experience:
            missing_sections.append("experience")
        if not projects:
            missing_sections.append("projects")
        if not certifications:
            missing_sections.append("certifications")

        ats_score = ResumeAnalyzer._score_resume(
            skills=skills,
            education=education,
            experience=experience,
            projects=projects,
            certifications=certifications,
            missing_sections=missing_sections,
        )

        return {
            "name": name,
            "email": email,
            "phone": phone,
            "skills": skills,
            "education": education,
            "experience": experience,
            "projects": projects,
            "certifications": certifications,
            "ats_score": ats_score,
            "missing_sections": missing_sections,
        }

    @staticmethod
    def _extract_name(text: str) -> str | None:
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if not lines:
            return None
        first = lines[0]
        if len(first.split()) <= 6:
            return first
        return None

    @staticmethod
    def _split_sections(text: str) -> dict[str, str]:
        sections: dict[str, list[str]] = {
            "education": [],
            "experience": [],
            "projects": [],
            "skills": [],
            "certifications": [],
        }
        current = None
        for line in text.splitlines():
            lower = line.strip().lower()
            if "education" in lower:
                current = "education"
                continue
            if "experience" in lower or "employment" in lower:
                current = "experience"
                continue
            if "project" in lower:
                current = "projects"
                continue
            if "skill" in lower:
                current = "skills"
                continue
            if "certification" in lower:
                current = "certifications"
                continue
            if current:
                sections[current].append(line)
        return {k: "\n".join(v) for k, v in sections.items()}

    @staticmethod
    def _split_lines(section_text: str) -> list[str]:
        return [l.strip() for l in section_text.splitlines() if l.strip()]

    @staticmethod
    def _score_resume(
        *,
        skills: list[str],
        education: list[str],
        experience: list[str],
        projects: list[str],
        certifications: list[str],
        missing_sections: list[str],
    ) -> int:
        # ── Skills quality (0–35) ─────────────────────────────────────────────
        skill_count = len(skills)
        if skill_count >= 12:
            skills_score = 35
        elif skill_count >= 8:
            skills_score = 28
        elif skill_count >= 5:
            skills_score = 20
        elif skill_count >= 2:
            skills_score = 10
        else:
            skills_score = 0

        # ── Section presence (0–30) ───────────────────────────────────────────
        section_score = (
            (10 if education else 0)
            + (12 if experience else 0)
            + (8 if projects else 0)
        )

        # ── Content quality (0–25) ────────────────────────────────────────────
        # Check for quantification (numbers) and strong action verbs in bullets.
        # These lines come from _split_lines so they still include titles/dates,
        # but any number (year counts) and any action verb (first word) still
        # provides a useful signal at section-level granularity.
        all_lines = experience + projects
        _STRONG_VERBS = {
            "built", "designed", "implemented", "developed", "created", "led",
            "engineered", "architected", "automated", "optimized", "deployed",
            "launched", "shipped", "improved", "reduced", "delivered",
            "streamlined", "integrated", "migrated", "refactored", "scaled",
        }
        has_numbers = any(
            any(ch.isdigit() for ch in line) for line in all_lines
        )
        has_action_verb = any(
            line.split()[0].lower().rstrip(".,") in _STRONG_VERBS
            for line in all_lines
            if line.split()
        )
        quality_score = (
            (12 if has_numbers else 0)
            + (8 if has_action_verb else 0)
            + (5 if certifications else 0)
        )

        total = skills_score + section_score + quality_score
        # Completeness penalty — capped at –10 so a missing cert doesn't crater
        # an otherwise strong resume.
        penalty = min(len(missing_sections) * 2, 10)
        # Hard ceiling at 92: a perfect 100 requires signals (LinkedIn, portfolio,
        # references) we don't validate. This keeps the score credible.
        return min(max(0, total - penalty), 92)

    @staticmethod
    def _persist(db, user_id: int, resume_id: str, analysis: dict[str, Any]) -> None:
        db.execute(delete(ResumeAnalysis).where(ResumeAnalysis.resume_id == resume_id))
        record = ResumeAnalysis(
            user_id=user_id,
            resume_id=resume_id,
            ats_score=analysis["ats_score"],
            extracted_skills=analysis["skills"],
            missing_sections=analysis["missing_sections"],
            analysis_json=analysis,
        )
        db.add(record)
        db.execute(delete(Skill).where(Skill.user_id == user_id))
        for skill_name in analysis["skills"]:
            if skill_name and skill_name.strip():
                db.add(Skill(user_id=user_id, skill_name=skill_name.strip().lower()))

        # Persist experiences to the experiences table (for seniority scoring)
        db.execute(delete(Experience).where(Experience.user_id == user_id))
        for exp_line in analysis.get("experience", []):
            if exp_line and len(exp_line) > 10:  # Skip trivial lines
                start_date, end_date = ResumeAnalyzer._parse_experience_dates(exp_line)
                db.add(Experience(
                    user_id=user_id,
                    description=exp_line,
                    start_date=start_date,
                    end_date=end_date,
                ))

        # Persist projects to the projects table (for depth scoring)
        db.execute(delete(Project).where(Project.user_id == user_id))
        for proj_line in analysis.get("projects", []):
            if proj_line and len(proj_line) > 10:  # Skip trivial lines
                technologies = ResumeAnalyzer._extract_project_technologies(proj_line)
                db.add(Project(
                    user_id=user_id,
                    description=proj_line,
                    technologies=technologies,
                ))

        db.commit()

        # Generate and save resume embedding for real match scores
        try:
            from app.services.embedding_service import embed_resume
            import sqlalchemy
            skill_names = [s.strip().lower() for s in analysis["skills"] if s and s.strip()]
            if skill_names:
                vector = embed_resume(skills=skill_names)
                db.execute(
                    sqlalchemy.text("UPDATE resumes SET embedding = CAST(:vec AS vector) WHERE id = :id"),
                    {"vec": str(vector), "id": resume_id}
                )
                db.commit()
                logger.info(f"Resume embedding saved for user {user_id} with {len(skill_names)} skills")
            else:
                # Clear stale embedding if no skills found
                db.execute(
                    sqlalchemy.text("UPDATE resumes SET embedding = NULL WHERE id = :id"),
                    {"id": resume_id}
                )
                db.commit()
                logger.info(f"Resume embedding cleared for user {user_id} (no skills extracted)")
        except Exception as e:
            logger.error(f"Resume embedding failed: {e}")
            # Don't fail the whole analysis if embedding fails

    @staticmethod
    def _first_match(pattern: str, text: str) -> str | None:
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(0) if match else None

    @staticmethod
    def _parse_experience_dates(text: str) -> tuple["date | None", "date | None"]:
        """
        Parse start and end dates from an experience line using python-dateutil parser.
        Supports common range separators ('-', 'to', '–', '—').
        If unparseable, logs a warning and returns (None, None).
        """
        from dateutil import parser as date_parser
        from dateutil.parser import ParserError

        patterns = [
            r"([A-Za-z]+\s+\d{4}|\d{2}/\d{4}|\d{4})\s*(?:-|–|—|\bto\b)\s*([A-Za-z]+\s+\d{4}|\d{2}/\d{4}|\d{4}|present|current)",
        ]

        start_dt = None
        end_dt = None

        matched_range = None
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                matched_range = m.groups()
                break

        if not matched_range:
            logger.info("resume_analysis.date_parse_failed text=%r", text)
            return None, None

        raw_start, raw_end = matched_range

        try:
            parsed_start = date_parser.parse(raw_start, default=date(2000, 1, 1))
            start_dt = date(parsed_start.year, parsed_start.month, 1)
        except (ParserError, ValueError, OverflowError):
            pass

        if raw_end and not any(w in raw_end.lower() for w in ["present", "current", "now"]):
            try:
                parsed_end = date_parser.parse(raw_end, default=date(2000, 1, 1))
                end_dt = date(parsed_end.year, parsed_end.month, 1)
            except (ParserError, ValueError, OverflowError):
                pass

        if not start_dt and not end_dt:
            logger.info("resume_analysis.date_parse_failed text=%r raw_start=%r raw_end=%r", text, raw_start, raw_end)

        return start_dt, end_dt

    @staticmethod
    def _extract_project_technologies(text: str) -> str | None:
        """
        Extract technologies from project description text using SkillExtractor.
        Returns a comma-separated string of matched technologies (matching Project.technologies format).
        """
        try:
            extracted = SkillExtractor.extract_skills(text)
            normalized = SkillExtractor.normalize_skills(extracted)
            if normalized:
                return ", ".join(sorted(list(set(normalized))))
        except Exception as exc:
            logger.debug("Project technology extraction error: %s", exc)
        return None







