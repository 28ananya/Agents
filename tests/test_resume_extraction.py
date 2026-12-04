from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from docx import Document
from pypdf import PdfWriter

from job_agent.domain.models import FactCategory
from job_agent.domain.resume import extract_candidates
from job_agent.domain.resume_files import (
    MAX_RESUME_BYTES,
    ResumeFileError,
    extract_resume_text,
    sanitize_filename,
)


def test_extract_candidates_are_literal_and_limited_to_recognized_sections() -> None:
    text = """Alex Example
Python developer
SKILLS
Python, SQL | FastAPI
EXPERIENCE
- Built reliable APIs for 4 services.
EDUCATION
MSc Computer Science
SUMMARY
Experienced Python engineer
"""

    candidates = extract_candidates(text)

    assert [candidate.category for candidate in candidates] == [
        FactCategory.SKILL,
        FactCategory.SKILL,
        FactCategory.SKILL,
        FactCategory.EXPERIENCE,
        FactCategory.EDUCATION,
    ]
    assert [candidate.value for candidate in candidates] == [
        "Python",
        "SQL",
        "FastAPI",
        "Built reliable APIs for 4 services.",
        "MSc Computer Science",
    ]
    assert candidates[0].evidence == "Python, SQL | FastAPI"
    assert all(candidate.value in candidate.evidence for candidate in candidates)


def test_extract_candidates_keeps_uppercase_skills_and_stops_at_summary() -> None:
    candidates = extract_candidates("SKILLS\nPYTHON\nSQL\nSUMMARY\nExperienced engineer")

    assert [candidate.value for candidate in candidates] == ["PYTHON", "SQL"]


def test_resume_text_extraction_accepts_docx_and_sanitizes_filename() -> None:
    document = Document()
    document.add_paragraph("SKILLS")
    document.add_paragraph("Python, PostgreSQL")
    output = BytesIO()
    document.save(output)

    extracted = extract_resume_text("../private/resume.docx", output.getvalue())

    assert extracted == "SKILLS\nPython, PostgreSQL"
    assert sanitize_filename(r"..\private\resume.docx") == "resume.docx"


def test_resume_file_validation_rejects_unsupported_and_oversized_files() -> None:
    with pytest.raises(ResumeFileError, match="PDF or DOCX"):
        extract_resume_text("resume.txt", b"Python")

    with pytest.raises(ResumeFileError, match="5 MB or smaller"):
        extract_resume_text("resume.pdf", b"%PDF-" + b"x" * MAX_RESUME_BYTES)

    with pytest.raises(ResumeFileError, match="could not be read"):
        extract_resume_text("resume.pdf", b"%PDF-not a valid PDF")


def test_extraction_limit_must_be_positive() -> None:
    assert extract_candidates("SKILLS\nPython", limit=0) == []


def test_pdf_page_count_and_selectable_text_are_checked() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)
    with pytest.raises(ResumeFileError, match="No selectable text"):
        extract_resume_text("resume.pdf", output.getvalue())

    writer = PdfWriter()
    for _ in range(31):
        writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)
    with pytest.raises(ResumeFileError, match="30 pages or fewer"):
        extract_resume_text("resume.pdf", output.getvalue())


def test_malformed_docx_xml_returns_a_user_facing_parse_error() -> None:
    document = Document()
    document.add_paragraph("Valid document")
    original = BytesIO()
    document.save(original)
    output = BytesIO()
    with (
        ZipFile(BytesIO(original.getvalue())) as source,
        ZipFile(output, "w", ZIP_DEFLATED) as target,
    ):
        for member in source.infolist():
            contents = (
                b"<not-xml" if member.filename == "word/document.xml" else source.read(member)
            )
            target.writestr(member, contents)

    with pytest.raises(ResumeFileError, match="could not be read"):
        extract_resume_text("resume.docx", output.getvalue())
