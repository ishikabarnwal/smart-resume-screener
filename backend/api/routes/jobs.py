from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.datastructures import FormData
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from backend.api.deps import get_job_or_404
from backend.api.uploads import extract_upload_text, safe_filename
from backend.db.session import get_db
from backend.models import Job
from backend.schemas.job import JobCreate, JobRead
from backend.services.title_check import (
    TitleCheckUnavailable,
    check_title_matches_description,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])

# Anything else on the create route is read as a JSON body.
FORM_CONTENT_TYPES = ("multipart/form-data", "application/x-www-form-urlencoded")

MISMATCH_DETAIL = (
    "Job title and description don't appear to match — "
    "please check and resubmit."
)

# The create route reads its own body so it can take either spelling, which
# leaves it with no declared schema. Describe both to keep /docs honest.
CREATE_JOB_BODY = {
    "required": True,
    "content": {
        "application/json": {
            "schema": {
                "type": "object",
                "required": ["title", "description"],
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                },
            }
        },
        "multipart/form-data": {
            "schema": {
                "type": "object",
                "required": ["title"],
                "properties": {
                    "title": {"type": "string"},
                    "description": {
                        "type": "string",
                        "description": "The description as text. Ignored if a file is sent.",
                    },
                    "file": {
                        "type": "string",
                        "format": "binary",
                        "description": "A .pdf or .txt holding the description.",
                    },
                },
            }
        },
    },
}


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


async def job_payload(request: Request) -> JobCreate:
    """Read a new job from either a JSON body or a multipart form.

    The form may carry the description as text or as a .pdf/.txt upload. When
    a file is sent its extracted text becomes the description, so both paths
    reach the database as the same plain string.
    """
    content_type = request.headers.get("content-type", "")

    if content_type.startswith(FORM_CONTENT_TYPES):
        async with request.form() as form:
            return await _from_form(form)

    return _validated_json(await request.body())


def _validated_json(raw: bytes) -> JobCreate:
    try:
        return JobCreate.model_validate_json(raw)
    except ValidationError as exc:
        # Hand pydantic's errors to FastAPI's own handler so a bad body still
        # comes back as the usual 422, exactly as a declared model would.
        raise RequestValidationError(exc.errors()) from exc


async def _from_form(form: FormData) -> JobCreate:
    upload = form.get("file")

    if isinstance(upload, UploadFile) and upload.filename:
        filename = safe_filename(upload)
        # Reading a PDF is blocking work, so keep it off the event loop.
        description = await run_in_threadpool(
            extract_upload_text, upload, filename, kind="job description"
        )
    else:
        description = form.get("description")

    try:
        return JobCreate.model_validate({"title": form.get("title"), "description": description})
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


@router.post(
    "",
    response_model=JobRead,
    status_code=status.HTTP_201_CREATED,
    openapi_extra={"requestBody": CREATE_JOB_BODY},
)
def create_job(
    payload: JobCreate = Depends(job_payload),
    db: Session = Depends(get_db),
) -> Job:
    """Open a new role that resumes can be screened against.

    The description arrives either as JSON text or as an uploaded .pdf/.txt.
    """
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
