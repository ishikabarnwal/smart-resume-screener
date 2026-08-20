from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CandidateCreated(BaseModel):
    """Returned after a resume is uploaded and its text extracted."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    filename: str
    characters_extracted: int


class CandidateSummary(BaseModel):
    """One row in the candidate list for a job.

    Deliberately omits raw_text, which is far too large for a list response.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    filename: str
    match_score: float | None
    created_at: datetime


class CandidateDetail(BaseModel):
    """A candidate with everything the screening produced."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    filename: str
    extracted_skills: list
    extracted_experience: list
    extracted_education: list
    match_score: float | None
    justification: str | None
    created_at: datetime
