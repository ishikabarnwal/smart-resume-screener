"""Turn an uploaded file into text, with the HTTP errors the routes need.

Both the resume upload and the job-description upload accept the same formats
under the same size cap, so the streaming save, the extension check and the
error translation live here rather than in either route.
"""

import tempfile
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from backend.services.resume_parser import (
    SUPPORTED_EXTENSIONS,
    ResumeParsingError,
    UnsupportedFileTypeError,
    extract_text,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
CHUNK_SIZE = 64 * 1024


def safe_filename(upload: UploadFile) -> str:
    """The upload's own name, with any directory components a client sent off."""
    filename = Path(upload.filename or "").name
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Upload has no filename"
        )
    return filename


def extract_upload_text(upload: UploadFile, filename: str, *, kind: str) -> str:
    """Save the upload to a temp file and return the text extracted from it.

    `kind` only shapes the "not a supported ... format" message, so a resume
    and a job description can each say what they were.
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"{filename!r} is not a supported {kind} format "
            f"(supported: {supported})",
        )

    temp_dir = Path(tempfile.mkdtemp())
    temp_path = temp_dir / filename
    try:
        _save_upload(upload, temp_path)
        return extract_text(temp_path)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
        ) from exc
    except ResumeParsingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    finally:
        temp_path.unlink(missing_ok=True)
        temp_dir.rmdir()
        upload.file.close()


def _save_upload(upload: UploadFile, destination: Path) -> None:
    """Stream the upload to disk, refusing anything over the size limit."""
    written = 0

    with destination.open("wb") as buffer:
        while chunk := upload.file.read(CHUNK_SIZE):
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit",
                )
            buffer.write(chunk)
