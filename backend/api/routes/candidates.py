import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import nullslast, select
from sqlalchemy.orm import Session

from backend.api.deps import get_job_or_404
from backend.db.session import get_db
from backend.models import Candidate
from backend.schemas.candidate import (
    CandidateCreated,
    CandidateDetail,
    CandidateSummary,
)
from backend.services.resume_parser import (
    SUPPORTED_EXTENSIONS,
    ResumeParsingError,
    UnsupportedFileTypeError,
    extract_text,
)

router = APIRouter(prefix="/jobs/{job_id}/candidates", tags=["candidates"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
CHUNK_SIZE = 64 * 1024


def _save_upload(upload: UploadFile, destination: Path) -> None:
    """Stream the upload to disk, refusing anything over the size limit."""
    written = 0

    with destination.open("wb") as buffer:
        while chunk := upload.file.read(CHUNK_SIZE):
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Resume exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit",
                )
            buffer.write(chunk)


@router.post("", response_model=CandidateCreated, status_code=status.HTTP_201_CREATED)
def upload_candidate(
    job_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> CandidateCreated:
    """Upload a resume, extract its text, and store it against a job."""
    job = get_job_or_404(db, job_id)

    # Path().name drops any directory components a client may have sent.
    filename = Path(file.filename or "").name
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Upload has no filename"
        )

    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"{filename!r} is not a supported resume format (supported: {supported})",
        )

    temp_dir = Path(tempfile.mkdtemp())
    temp_path = temp_dir / filename
    try:
        _save_upload(file, temp_path)
        raw_text = extract_text(temp_path)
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
        file.file.close()

    candidate = Candidate(job_id=job.id, filename=filename, raw_text=raw_text)
    db.add(candidate)
    db.commit()
    db.refresh(candidate)

    return CandidateCreated(
        id=candidate.id,
        job_id=candidate.job_id,
        filename=candidate.filename,
        characters_extracted=len(raw_text),
    )


@router.get("", response_model=list[CandidateSummary])
def list_candidates(
    job_id: int,
    db: Session = Depends(get_db),
) -> list[Candidate]:
    """List every candidate uploaded against a job, newest first."""
    get_job_or_404(db, job_id)

    statement = (
        select(Candidate)
        .where(Candidate.job_id == job_id)
        .order_by(Candidate.created_at.desc(), Candidate.id.desc())
    )
    return list(db.scalars(statement).all())


@router.get("/shortlist", response_model=list[CandidateDetail])
def shortlist_candidates(
    job_id: int,
    db: Session = Depends(get_db),
) -> list[Candidate]:
    """Rank a job's candidates by match score, best first.

    Candidates that have not been scored yet are kept in the list rather than
    hidden, and sort to the bottom with a null match_score. Candidates on the
    same score keep their upload order.
    """
    get_job_or_404(db, job_id)

    statement = (
        select(Candidate)
        .where(Candidate.job_id == job_id)
        .order_by(nullslast(Candidate.match_score.desc()), Candidate.id)
    )
    return list(db.scalars(statement).all())
