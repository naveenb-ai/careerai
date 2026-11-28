"""Compare exact pre-Step-5 skill extraction with the current taxonomy.

The legacy keyword set and matching procedure are copied from
`1c40a9e^:backend/app/services/skill_extractor.py`. Fixtures are parsed using
the current, reverted production PDF extractor; both extractors consume exactly
the same Skills section text.

Run from repository root:
    python -I backend/scripts/compare_step5_taxonomy.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import spacy

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.resume_analyzer import ResumeAnalyzer  # noqa: E402
from app.services.skill_extractor import SkillExtractor  # noqa: E402

# Exact legacy `SKILL_KEYWORDS` data from the parent of commit 1c40a9e.
OLD_SKILL_KEYWORDS = {
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
    "sql", "postgresql", "mysql", "mongodb", "redis", "docker", "kubernetes",
    "aws", "gcp", "azure", "fastapi", "django", "flask", "react", "node",
    "nodejs", "html", "css", "git", "linux", "pandas", "numpy",
    "scikit-learn", "tensorflow", "pytorch", "nlp",
}


def old_extract_skills(text: str) -> list[str]:
    """Exact legacy algorithm, including its spaCy token pass."""
    nlp = spacy.load("en_core_web_sm")
    doc = nlp(text)
    tokens = [token.text.lower() for token in doc if not token.is_stop and token.is_alpha]
    text_lower = text.lower()

    skills: set[str] = set()
    for skill in OLD_SKILL_KEYWORDS:
        if re.search(r"\b" + re.escape(skill) + r"\b", text_lower):
            skills.add(skill)
    for token in tokens:
        if token in OLD_SKILL_KEYWORDS:
            skills.add(token)
    return sorted(skills)


def main() -> None:
    fixtures = sorted((PROJECT_DIR / "test_resumes").glob("*.pdf"))
    print(f"OLD_KEYWORD_COUNT: {len(OLD_SKILL_KEYWORDS)}")
    print(f"FIXTURE_COUNT: {len(fixtures)}")

    for fixture in fixtures:
        text = ResumeAnalyzer._extract_pdf(fixture.read_bytes())
        skill_text = ResumeAnalyzer._split_sections(text).get("skills", text)
        old = old_extract_skills(skill_text)
        new = SkillExtractor.normalize_skills(SkillExtractor.extract_skills(skill_text))
        added = sorted(set(new) - set(old))
        removed = sorted(set(old) - set(new))
        print(f"=== {fixture.name} ===")
        print(f"OLD ({len(old)}): {old}")
        print(f"NEW ({len(new)}): {new}")
        print(f"ADDED ({len(added)}): {added}")
        print(f"REMOVED ({len(removed)}): {removed}")


if __name__ == "__main__":
    main()
