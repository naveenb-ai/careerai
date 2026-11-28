import re
from typing import Iterable

import spacy

from app.services.skill_taxonomy import CANONICAL_SKILLS, SKILL_ALIASES, normalize_skill

nlp = spacy.load("en_core_web_sm")


class SkillExtractor:
    @staticmethod
    def extract_skills(text: str) -> list[str]:
        """
        Extract skills from text by checking against CANONICAL_SKILLS and SKILL_ALIASES.
        Uses exact word boundary matching and phrase scanning for multi-word skills.
        """
        if not text:
            return []

        text_lower = text.lower()
        extracted = set()

        # Check multi-word and single-word canonical skills & aliases
        all_terms = set(CANONICAL_SKILLS.keys() if hasattr(CANONICAL_SKILLS, "keys") else CANONICAL_SKILLS) | set(SKILL_ALIASES.keys())

        # Sort terms by length descending so longer phrases match first (e.g. "spring boot" before "boot")
        sorted_terms = sorted(all_terms, key=len, reverse=True)

        for term in sorted_terms:
            # Escape special regex characters (like +, #, ., etc.)
            escaped = re.escape(term)
            # Use word boundaries where appropriate, handling punctuation gracefully
            if re.search(r"\b" + escaped + r"\b", text_lower):
                canonical = normalize_skill(term)
                if canonical:
                    extracted.add(canonical)

        return sorted(list(extracted))

    @staticmethod
    def normalize_skills(skills: Iterable[str]) -> list[str]:
        """
        Normalize and validate a collection of skill strings using the skill taxonomy.
        Drops any skill that cannot be normalized to a canonical skill.
        """
        normalized = set()
        for s in skills:
            if s and isinstance(s, str):
                canonical = normalize_skill(s)
                if canonical:
                    normalized.add(canonical)
        return sorted(list(normalized))
