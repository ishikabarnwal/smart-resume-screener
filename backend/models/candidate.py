from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base, utcnow

if TYPE_CHECKING:
    from backend.models.job import Job


class Candidate(Base):
    """One uploaded resume, screened against a single job.

    The extracted_* columns are JSON. SQLAlchemy only notices changes to them
    when the attribute is reassigned, so replace the whole list rather than
    appending to it in place.
    """

    __tablename__ = "candidates"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )

    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text, default=None)

    extracted_skills: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    extracted_experience: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    extracted_education: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )

    # Scored 1-10 by the matching service; None until the candidate is scored.
    match_score: Mapped[int | None] = mapped_column(Integer, default=None)
    justification: Mapped[str | None] = mapped_column(Text, default=None)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    job: Mapped["Job"] = relationship(back_populates="candidates")

    def __repr__(self) -> str:
        return f"<Candidate id={self.id} filename={self.filename!r} score={self.match_score}>"
