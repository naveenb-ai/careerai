import unittest
from datetime import date
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))
from app.services.resume_analyzer import ResumeAnalyzer

class TestResumeParsingEnrichment(unittest.TestCase):
    def test_parse_experience_dates_valid(self):
        self.assertEqual(ResumeAnalyzer._parse_experience_dates("Software Engineer | Jan 2022 - Present"), (date(2022, 1, 1), None))
        self.assertEqual(ResumeAnalyzer._parse_experience_dates("Developer (2021 - 2023)"), (date(2021, 1, 1), date(2023, 1, 1)))
        self.assertEqual(ResumeAnalyzer._parse_experience_dates("Intern 06/2021 – 03/2022"), (date(2021, 6, 1), date(2022, 3, 1)))

    def test_parse_experience_dates_invalid_or_missing(self):
        self.assertEqual(ResumeAnalyzer._parse_experience_dates("Software Engineer at Google"), (None, None))
        self.assertEqual(ResumeAnalyzer._parse_experience_dates("Invalid Date Range: Foo - Bar"), (None, None))

    def test_extract_project_technologies(self):
        project_text = "Built a full-stack web application using React, Python, FastAPI, and PostgreSQL."
        techs = ResumeAnalyzer._extract_project_technologies(project_text)
        self.assertIsNotNone(techs)
        self.assertIn("react", techs.lower())
        self.assertIn("python", techs.lower())
        self.assertIn("fastapi", techs.lower())

    def test_extract_project_technologies_none(self):
        project_text = "Helped organize the annual company bake sale."
        techs = ResumeAnalyzer._extract_project_technologies(project_text)
        self.assertIsNone(techs)

if __name__ == '__main__':
    unittest.main(verbosity=2)
