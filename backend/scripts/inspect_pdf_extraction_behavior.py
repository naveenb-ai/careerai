"""Evidence harness for PDF extraction behavior and isolated normalization.

Creates two synthetic PDFs in a temporary directory, runs the current production
PDF extractor, and compares its raw fixture output with `normalize_resume_text`.
Run from the repository root with:

    python -I backend/scripts/inspect_pdf_extraction_behavior.py
"""

from __future__ import annotations

import difflib
import sys
import tempfile
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.resume_analyzer import ResumeAnalyzer  # noqa: E402
from app.services.text_normalizer import normalize_resume_text  # noqa: E402


def create_two_column_pdf(destination: Path) -> None:
    """Create independent left/right text columns to expose reading order."""
    pdf = canvas.Canvas(str(destination), pagesize=letter)
    for index, y in enumerate((720, 690, 660), start=1):
        pdf.drawString(72, y, f"LEFTLEFTLEFT-{index}")
    for index, y in enumerate((720, 690, 660), start=1):
        pdf.drawString(330, y, f"RIGHTRIGHTRIGHT-{index}")
    pdf.save()


def create_tight_spacing_pdf(destination: Path) -> None:
    """Create visually adjacent text-show operations without word spacing."""
    pdf = canvas.Canvas(str(destination), pagesize=letter)
    text = pdf.beginText(72, 720)
    text.setFont("Helvetica", 12)
    text.textOut("ALPHAAA")
    text.setCharSpace(-0.4)
    text.textOut("BETABBB")
    text.setCharSpace(0)
    text.textOut("GAMMACCC")
    pdf.drawText(text)
    pdf.save()


def print_block(label: str, value: str) -> None:
    print(f"--- {label} ---")
    print(value if value else "<EMPTY>")
    print(f"--- END {label} ---")


def print_diff(name: str, raw: str, normalized: str) -> None:
    diff = list(
        difflib.unified_diff(
            raw.splitlines(keepends=True),
            normalized.splitlines(keepends=True),
            fromfile=f"{name}: raw", tofile=f"{name}: normalized",
        )
    )
    if diff:
        print(f"--- NORMALIZER DIFF: {name} ---")
        print("".join(diff), end="" if diff[-1].endswith("\n") else "\n")
        print(f"--- END NORMALIZER DIFF: {name} ---")
    else:
        print(f"NORMALIZER_NO_CHANGE: {name}")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="resume-pdf-layout-") as temp_dir:
        temporary_path = Path(temp_dir)

        two_column = temporary_path / "two-column.pdf"
        create_two_column_pdf(two_column)
        print_block(
            "TWO-COLUMN CURRENT _extract_pdf",
            ResumeAnalyzer._extract_pdf(two_column.read_bytes()),
        )

        tight_spacing = temporary_path / "tight-spacing.pdf"
        create_tight_spacing_pdf(tight_spacing)
        print_block(
            "TIGHT-SPACING CURRENT _extract_pdf",
            ResumeAnalyzer._extract_pdf(tight_spacing.read_bytes()),
        )

    fixtures = sorted((PROJECT_DIR / "test_resumes").glob("*.pdf"))
    print(f"FIXTURE_COUNT: {len(fixtures)}")
    changed_count = 0
    for fixture in fixtures:
        raw = ResumeAnalyzer._extract_pdf(fixture.read_bytes())
        normalized = normalize_resume_text(raw)
        if raw != normalized:
            changed_count += 1
        print_diff(fixture.name, raw, normalized)
    print(f"NORMALIZER_CHANGED_FIXTURES: {changed_count}/{len(fixtures)}")


if __name__ == "__main__":
    main()
