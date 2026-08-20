from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.deps import get_job_or_404
from backend.db.session import get_db
from backend.models import Job
from backend.schemas.job import JobCreate, JobRead
from backend.services.title_check import (
    TitleCheckUnavailable,
    check_title_matches_description,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])

MISMATCH_DETAIL = (
    "Job title and description don't appear to match — "
    "please check and resubmit."
)


def _reject_mismatched_title(title: str, description: str) -> None:
    """Refuse a job whose title names a plainly different role than its text."""
    try:
        verdict = check_title_matches_description(title, description)
    except TitleCheckUnavailable:
        # The check is advisory. If the model is unconfigured or unreachable,
        # let the job through rather than blocking creation on an outage.
        return

    if not verdict.matches:
        detail = f"{MISMATCH_DETAIL} {verdict.reason}".strip()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail
        )


@router.post("", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, db: Session = Depends(get_db)) -> Job:
    """Open a new role that resumes can be screened against."""
    _reject_mismatched_title(payload.title, payload.description)

    job = Job(title=payload.title, description=payload.description)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("", response_model=list[JobRead])
def list_jobs(db: Session = Depends(get_db)) -> list[Job]:
    """List every job, newest first."""
    statement = select(Job).order_by(Job.created_at.desc(), Job.id.desc())
    return list(db.scalars(statement).all())


@router.get("/{job_id}", response_model=JobRead)
def get_job(job_id: int, db: Session = Depends(get_db)) -> Job:
    return get_job_or_404(db, job_id)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(job_id: int, db: Session = Depends(get_db)) -> Response:
    """Delete a job. Its candidates go with it, via the FK's ON DELETE CASCADE."""
    job = get_job_or_404(db, job_id)
    db.delete(job)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
