    @staticmethod
    def _parse_experience_dates(text: str) -> tuple[date | None, date | None]:
        """
        Parse start and end dates from an experience line using python-dateutil parser.
        Supports common range separators ('-', 'to', '–', '—').
        If unparseable, logs a warning and returns (None, None).
        """
        from dateutil import parser as date_parser
        from dateutil.parser import ParserError

        # Look for typical date range patterns separated by hyphen/dash/to
        # e.g., "Jan 2022 - Present", "06/2021 – 03/2022", "2021 - 2023"
        patterns = [
            r"([A-Za-z]+\s+\d{4}|\d{2}/\d{4}|\d{4})\s*[-–—to]+\s*([A-Za-z]+\s+\d{4}|\d{2}/\d{4}|\d{4}|present|current)",
            r"([A-Za-z]+\s+\d{4}|\d{2}/\d{4}|\d{4})\s*[-–—to]+\s*([A-Za-z]+\s+\d{1,2}|\d{1,2}/\d{1,2})",  # fallback for month-month ranges in same year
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
            # Log parsing failure for observability into date extraction quality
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