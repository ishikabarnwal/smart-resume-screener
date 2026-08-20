"""Turn an uploaded resume file into plain text."""

from pathlib import Path

import pdfplumber

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".txt"})

# Pages are joined with a blank line so page breaks stay visible in raw_text.
PAGE_SEPARATOR = "\n\n"


class ResumeParsingError(Exception):
    """A resume file exists but its text could not be read."""


class UnsupportedFileTypeError(ResumeParsingError):
    """The file extension is not one this parser handles."""


def extract_text(file_path: str | Path) -> str:
    """Read a resume file and return its text.

    Raises UnsupportedFileTypeError for anything other than .pdf or .txt, and
    ResumeParsingError if the file is missing, corrupt, or holds no text.
    """
    path = Path(file_path)

    if not path.is_file():
        raise ResumeParsingError(f"No file found at {path}")

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise UnsupportedFileTypeError(
            f"Cannot read {path.name!r}: {suffix or 'no extension'} is not supported "
            f"(supported: {supported})"
        )

    text = _read_pdf(path) if suffix == ".pdf" else _read_txt(path)
    text = _normalise(text)

    if not text:
        raise ResumeParsingError(
            f"No text could be extracted from {path.name!r}. "
            "A scanned or image-only resume needs OCR, which is not supported."
        )

    return text


def _read_pdf(path: Path) -> str:
    """Extract and join the text of every page in a PDF."""
    pages: list[str] = []

    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                pages.append(page.extract_text() or "")
    except Exception as exc:
        # pdfminer raises a wide range of types on malformed input, and the
        # useful detail is in the message rather than the class.
        raise ResumeParsingError(
            f"Could not read the PDF {path.name!r}: {exc}"
        ) from exc

    return PAGE_SEPARATOR.join(page for page in pages if page.strip())


def _read_txt(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        # Resumes exported from older editors are often cp1252.
        try:
            return path.read_text(encoding="latin-1")
        except OSError as exc:
            raise ResumeParsingError(
                f"Could not read the text file {path.name!r}: {exc}"
            ) from exc
    except OSError as exc:
        raise ResumeParsingError(
            f"Could not read the text file {path.name!r}: {exc}"
        ) from exc


def _normalise(text: str) -> str:
    """Standardise line endings, drop trailing spaces, collapse blank runs."""
    unified = text.replace("\r\n", "\n").replace("\r", "\n")
    stripped = "\n".join(line.rstrip() for line in unified.split("\n"))

    while "\n\n\n" in stripped:
        stripped = stripped.replace("\n\n\n", "\n\n")

    return stripped.strip()
