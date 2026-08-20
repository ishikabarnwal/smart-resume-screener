import pytest

from backend.services.resume_parser import (
    ResumeParsingError,
    UnsupportedFileTypeError,
    extract_text,
)
from tests.conftest import FIXTURES_DIR


def test_extracts_text_from_a_txt_file():
    text = extract_text(FIXTURES_DIR / "sample_resume.txt")

    assert "Rahul Iyer" in text
    assert "SQL, Python, Tableau, dbt, Excel" in text
    assert "B.Sc. Statistics, Christ University, 2021" in text


def test_extracts_text_from_a_pdf():
    text = extract_text(FIXTURES_DIR / "sample_resume.pdf")

    assert "Priya Nandakumar" in text
    assert "Python, FastAPI, PostgreSQL, Docker, AWS, Redis" in text


def test_joins_text_across_pdf_pages():
    text = extract_text(FIXTURES_DIR / "sample_resume.pdf")

    # "Priya Nandakumar" is on page one, the education line is on page two.
    assert "Priya Nandakumar" in text
    assert "B.E. Computer Science, PSG College of Technology, 2018" in text
    assert text.index("Priya Nandakumar") < text.index("EDUCATION")


def test_pdf_extraction_keeps_parenthesised_text():
    text = extract_text(FIXTURES_DIR / "sample_resume.pdf")

    assert "Senior Backend Engineer, Meridian Labs (2022 - Present)" in text


def test_extension_check_is_case_insensitive(tmp_path):
    upper = tmp_path / "RESUME.TXT"
    upper.write_text("Anita Rao\nProduct Manager\n", encoding="utf-8")

    assert "Anita Rao" in extract_text(upper)


def test_output_is_normalised(tmp_path):
    messy = tmp_path / "messy.txt"
    messy.write_bytes(
        b"Anita Rao   \r\n\r\n\r\n\r\n  Indented line\r\nTrailing spaces   \r\n   \r\n"
    )

    text = extract_text(messy)

    # CRLF folded, per-line trailing spaces gone, blank runs collapsed to one,
    # document trimmed at both ends, but indentation inside the text survives.
    assert text == "Anita Rao\n\n  Indented line\nTrailing spaces"


def test_falls_back_to_latin1_for_non_utf8_text(tmp_path):
    legacy = tmp_path / "legacy.txt"
    legacy.write_bytes("Zoë Fernández\nDesigner\n".encode("latin-1"))

    assert "Designer" in extract_text(legacy)


def test_corrupt_pdf_raises_a_clear_error():
    with pytest.raises(ResumeParsingError, match="Could not read the PDF"):
        extract_text(FIXTURES_DIR / "corrupt.pdf")


def test_unsupported_extension_raises(tmp_path):
    doc = tmp_path / "resume.docx"
    doc.write_bytes(b"PK\x03\x04 not really a docx")

    with pytest.raises(UnsupportedFileTypeError, match="not supported"):
        extract_text(doc)


def test_unsupported_error_is_a_parsing_error(tmp_path):
    doc = tmp_path / "resume.docx"
    doc.write_bytes(b"whatever")

    # Callers that only care about failure can catch the base class.
    with pytest.raises(ResumeParsingError):
        extract_text(doc)


def test_missing_file_raises(tmp_path):
    with pytest.raises(ResumeParsingError, match="No file found"):
        extract_text(tmp_path / "nope.pdf")


def test_empty_file_raises(tmp_path):
    blank = tmp_path / "blank.txt"
    blank.write_text("   \n\n  \n", encoding="utf-8")

    with pytest.raises(ResumeParsingError, match="No text could be extracted"):
        extract_text(blank)
