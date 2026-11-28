"""
app/scraper/utils/extractor.py

3-layer skill extraction system:
  Layer 1: Rule-based keyword matching against 200+ skill dictionary (fast, free)
  Layer 2: Alias normalization ("JS" → "JavaScript", "k8s" → "Kubernetes")
  Layer 3: LLM via Groq ONLY when < 3 skills found (last resort, not default)

Returns: {"skills": List[str], "confidence": float}
"""
import logging
import re
from typing import Optional

# Canonical skill dictionary + alias map now live in the shared taxonomy module
# (single source of truth — Phase 2). Re-exported under the original names so the
# rest of this file (and any importer of these names) is unchanged.
from app.services.skill_taxonomy import (
    CANONICAL_SKILLS as SKILLS_DICTIONARY,
    SKILL_ALIASES,
)

logger = logging.getLogger(__name__)

# Pre-compile regex patterns for each skill (word boundary match)
# Done once at module load, not per extraction call
_SKILL_PATTERNS: dict[str, re.Pattern] = {
    skill: re.compile(r"\b" + re.escape(skill) + r"\b", re.IGNORECASE)
    for skill in SKILLS_DICTIONARY
}
_ALIAS_PATTERNS: dict[str, re.Pattern] = {
    alias: re.compile(r"\b" + re.escape(alias) + r"\b", re.IGNORECASE)
    for alias in SKILL_ALIASES
}


class SkillExtractor:
    """
    3-layer skill extraction.

    Usage:
        extractor = SkillExtractor()
        result = extractor.extract("We need Python, React, and Docker experience...")
        # {"skills": ["docker", "python", "react"], "confidence": 0.9, "layer_used": 1}
    """

    def __init__(self, groq_api_key: Optional[str] = None):
        self._groq_key = groq_api_key
        self._groq_client = None  # lazy init

    # Non-tech job signals — if title/description matches these,
    # skip LLM entirely (sales/marketing/HR jobs never have tech skills)
    _NON_TECH_SIGNALS = {
        "sales", "marketing", "social media", "business development",
        "campus ambassador", "outreach", "telecalling", "hr internship",
        "human resources", "content creator", "graphic design", "video editor",
        "3d animator", "campus coordinator", "campus recruitment",
        "brand marketing", "lead generation", "seo internship",
    }

    def extract(self, text: str, title: str = "") -> dict:
        """
        Main extraction entry point.
        Returns dict with: skills, confidence, layer_used
        """
        if not text and not title:
            return {"skills": [], "confidence": 0.0, "layer_used": 0}

        combined = f"{title} {text}".strip()

        # Layer 1: Rule-based (always runs)
        skills = self._layer1_rule_based(combined)

        # Layer 2: Alias normalization (always runs, adds more from aliases)
        alias_skills = self._layer2_alias_match(combined)
        skills = list(dict.fromkeys(skills + alias_skills))  # merge, preserve order, dedupe

        # Docstring: "LLM only when < 3 skills found" — so return early when
        # rule-based + alias matching finds 3 or more. (Previously ">= 2" which
        # skipped the LLM even for exactly 2 skills, contradicting the docstring.)
        if len(skills) >= 3:
            return {
                "skills": sorted(skills),
                "confidence": 0.9,
                "layer_used": 1,
            }

        # Skip LLM for non-tech jobs — they will never have extractable
        # tech skills and calling Groq wastes API quota + hits rate limits.
        # These jobs still get stored and embedded — just with fewer skills.
        title_lower = title.strip().lower()
        if any(signal in title_lower for signal in self._NON_TECH_SIGNALS):
            logger.debug(
                "skill_extractor.skip_llm_non_tech title=%s", title[:50]
            )
            return {
                "skills": sorted(skills),
                "confidence": 0.4,
                "layer_used": 1,
            }

        # Also skip LLM if title is empty — nothing useful to send
        if not title.strip():
            return {
                "skills": sorted(skills),
                "confidence": 0.3,
                "layer_used": 1,
            }

        # Layer 3: LLM fallback (only when rule-based found < 3 AND job looks tech)
        logger.info(
            "skill_extractor.using_llm title=%s rule_based_count=%d",
            title[:50], len(skills)
        )
        import time
        time.sleep(2.5)  # 2.5s delay = max ~24 LLM calls/min, safely under Groq free tier limit
        llm_skills = self._layer3_llm_fallback(title, text[:600])
        if llm_skills:
            merged = list(dict.fromkeys(skills + llm_skills))
            return {
                "skills": sorted(merged),
                "confidence": 0.7,
                "layer_used": 3,
            }

        # Return whatever we have even if < 3
        return {
            "skills": sorted(skills),
            "confidence": 0.5 if skills else 0.0,
            "layer_used": 1,
        }

    def _layer1_rule_based(self, text: str) -> list[str]:
        """Match text against pre-compiled skill patterns."""
        found = []
        for skill, pattern in _SKILL_PATTERNS.items():
            if pattern.search(text):
                found.append(skill)
        return found

    def _layer2_alias_match(self, text: str) -> list[str]:
        """Match aliases and return their canonical form."""
        found = []
        for alias, canonical in SKILL_ALIASES.items():
            pattern = _ALIAS_PATTERNS.get(alias)
            if pattern and pattern.search(text):
                found.append(canonical)
        return found

    def _layer3_llm_fallback(self, title: str, description: str) -> list[str]:
        """
        Call Groq to extract skills when rule-based finds < 3.
        Only called for jobs with unusual/vague descriptions.
        Cost: ~$0.0001 per call. At 100 calls/day = $0.01/day.

        LLM output is grounded against the canonical skill taxonomy via
        normalize_skill() so only recognized skills reach the DB. This
        prevents taxonomy drift between the scraper path and the
        recommendation engine's skill-matching path (REC-02).
        """
        try:
            client = self._get_groq_client()
            if not client:
                return []

            prompt = f"""Extract technical skills from this job posting. Return ONLY a JSON array of skill strings, nothing else.

Job title: {title}
Description: {description}

Rules:
- Only extract concrete technical skills (languages, frameworks, tools, platforms)
- Normalize to canonical names (e.g. "JS" → "JavaScript")
- Maximum 10 skills
- Return: ["skill1", "skill2", ...]"""

            response = client.chat.completions.create(
                model=self._llm_model(),
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,   # deterministic for structured output
                max_tokens=150,
                timeout=self._llm_timeout(),
            )

            import json
            raw = response.choices[0].message.content.strip()
            # Strip markdown fences if present
            if "```" in raw:
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            raw = raw.strip()

            # Find array boundaries
            start, end = raw.find("["), raw.rfind("]") + 1
            if start != -1 and end > start:
                skills = json.loads(raw[start:end])
                # Ground each candidate against the canonical taxonomy (REC-02).
                # normalize_skill returns a canonical name or None for unknowns.
                # Only taxonomy-recognized skills are stored so the scraper path
                # stays consistent with the recommendation engine's matching path.
                from app.services.skill_taxonomy import normalize_skill
                grounded = []
                for s in skills:
                    if not isinstance(s, str) or not s.strip():
                        continue
                    canonical = normalize_skill(s.strip())
                    if canonical:
                        grounded.append(canonical)
                return grounded[:10]

        except Exception as exc:
            logger.warning("skill_extractor.llm_failed error=%s", exc)

        return []

    def _llm_model(self) -> str:
        """Return the configured provider model for scraper extraction."""
        from app.config import settings
        return getattr(settings, "LLM_EXTRACTION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")

    def _llm_timeout(self) -> float:
        """Return the configured LLM call timeout in seconds (REC-03)."""
        from app.config import settings
        return float(getattr(settings, "LLM_EXTRACTION_TIMEOUT_S", 8.0))

    def _get_groq_client(self):
        """Lazy-init Groq client."""
        if self._groq_client is None and self._groq_key:
            try:
                from groq import Groq
                self._groq_client = Groq(api_key=self._groq_key)
            except Exception as exc:
                logger.error("skill_extractor.groq_init_failed error=%s", exc)
        return self._groq_client


# ---------------------------------------------------------------------------
# Backward-compatible alias — old code imports DescriptionExtractor
# ---------------------------------------------------------------------------
class DescriptionExtractor:
    """Backward-compatible wrapper. New code should use SkillExtractor directly."""

    def __init__(self) -> None:
        self._extractor = SkillExtractor()

    def extract_skills(self, description: str) -> list[str]:
        result = self._extractor.extract(description)
        return result["skills"]