from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.api.deps import get_candidate_or_404
from backend.db.session import get_db
from backend.models import Candidate
from backend.schemas.candidate import CandidateDetail
from backend.services.llm_matcher import (
    MatchConfigurationError,
    MatchRequestError,
    MatchResponseError,
    match_candidate,
)

router = APIRouter(prefix="/candidates", tags=["scoring"])


@router.post("/{candidate_id}/score", response_model=CandidateDetail)
def score_candidate(
    candidate_id: int,
    db: Session = Depends(get_db),
) -> Candidate:
    """Score a candidate's resume against the job it was uploaded for."""
    candidate = get_candidate_or_404(db, candidate_id)

    if not (candidate.raw_text or "").strip():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Candidate {candidate_id} has no extracted text to score",
        )

    try:
        result = match_candidate(candidate.raw_text, candidate.job.description)
    except MatchConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except (MatchRequestError, MatchResponseError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc

    candidate.extracted_skills = result["extracted_skills"]
    candidate.extracted_experience = result["extracted_experience"]
    candidate.extracted_education = result["extracted_education"]
    candidate.match_score = result["match_score"]
    candidate.justification = result["justification"]

    db.commit()
    db.refresh(candidate)
    return candidate
