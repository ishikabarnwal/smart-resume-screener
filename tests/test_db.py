import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.db.base import Base
from backend.db.session import build_engine
from backend.models import Candidate, Job


@pytest.fixture()
def engine(tmp_path):
    engine = build_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        yield session


def test_tables_are_created(engine):
    tables = inspect(engine).get_table_names()

    assert "jobs" in tables
    assert "candidates" in tables


def test_job_columns_match_the_model(engine):
    columns = {c["name"] for c in inspect(engine).get_columns("jobs")}

    assert columns == {"id", "title", "description", "created_at"}


def test_candidate_columns_match_the_model(engine):
    columns = {c["name"] for c in inspect(engine).get_columns("candidates")}

    assert columns == {
        "id",
        "job_id",
        "filename",
        "raw_text",
        "extracted_skills",
        "extracted_experience",
        "extracted_education",
        "match_score",
        "justification",
        "created_at",
    }


def test_insert_and_query_a_job(session):
    session.add(Job(title="Backend Engineer", description="Python and SQL."))
    session.commit()

    job = session.scalars(select(Job).where(Job.title == "Backend Engineer")).one()

    assert job.id is not None
    assert job.description == "Python and SQL."
    assert job.created_at is not None


def test_candidate_round_trips_its_json_columns(session):
    job = Job(title="Data Analyst", description="SQL, dashboards, stats.")
    session.add(job)
    session.flush()

    session.add(
        Candidate(
            job_id=job.id,
            filename="asha_verma.pdf",
            raw_text="Asha Verma\nData Analyst\n",
            extracted_skills=["SQL", "Python", "Tableau"],
            extracted_experience=[
                {"company": "Zeta Retail", "title": "Analyst", "years": 2}
            ],
            extracted_education=[
                {"degree": "B.Tech", "institution": "NIT Trichy", "year": 2022}
            ],
            match_score=82.5,
            justification="Strong SQL background, light on stats.",
        )
    )
    session.commit()
    session.expunge_all()

    candidate = session.scalars(select(Candidate)).one()

    assert candidate.extracted_skills == ["SQL", "Python", "Tableau"]
    assert candidate.extracted_experience[0]["company"] == "Zeta Retail"
    assert candidate.extracted_education[0]["year"] == 2022
    assert candidate.match_score == pytest.approx(82.5)
    assert candidate.justification == "Strong SQL background, light on stats."
    assert candidate.created_at is not None


def test_candidate_defaults_are_applied(session):
    job = Job(title="QA Engineer", description="Manual and automated testing.")
    session.add(job)
    session.flush()

    session.add(Candidate(job_id=job.id, filename="unparsed.pdf"))
    session.commit()
    session.expunge_all()

    candidate = session.scalars(select(Candidate)).one()

    assert candidate.raw_text is None
    assert candidate.extracted_skills == []
    assert candidate.extracted_experience == []
    assert candidate.extracted_education == []
    assert candidate.match_score is None
    assert candidate.justification is None


def test_job_exposes_its_candidates(session):
    job = Job(title="Frontend Engineer", description="React and TypeScript.")
    job.candidates = [
        Candidate(filename="one.pdf"),
        Candidate(filename="two.pdf"),
    ]
    session.add(job)
    session.commit()
    session.expunge_all()

    stored = session.scalars(select(Job)).one()

    assert {c.filename for c in stored.candidates} == {"one.pdf", "two.pdf"}
    assert stored.candidates[0].job.title == "Frontend Engineer"


def test_deleting_a_job_deletes_its_candidates(session):
    job = Job(title="Temp Role", description="Short term.")
    job.candidates = [Candidate(filename="one.pdf")]
    session.add(job)
    session.commit()

    session.delete(job)
    session.commit()

    assert session.scalars(select(Candidate)).all() == []


def test_candidate_requires_an_existing_job(session):
    session.add(Candidate(job_id=999, filename="orphan.pdf"))

    with pytest.raises(IntegrityError):
        session.commit()
