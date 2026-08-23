from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy import nullslast, select
from sqlalchemy.orm import Session

from backend.api.deps import get_job_or_404
from backend.api.uploads import extract_upload_text, safe_filename
from backend.db.session import get_db
from backend.models import Candidate
from backend.schemas.candidate import (
    CandidateCreated,
    CandidateDetail,
    CandidateSummary,
)

router = APIRouter(prefix="/jobs/{job_id}/candidates", tags=["candidates"])


@router.post("", response_model=CandidateCreated, status_code=status.HTTP_201_CREATED)
def upload_candidate(
    job_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> CandidateCreated:
    """Upload a resume, extract its text, and store it against a job."""
    job = get_job_or_404(db, job_id)

    filename = safe_filename(file)
    raw_text = extract_upload_text(file, filename, kind="resume")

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
