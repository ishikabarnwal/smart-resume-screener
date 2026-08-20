import pytest

from backend.api.routes import scoring
from backend.models import Candidate, Job
from backend.services.llm_matcher import (
    MatchConfigurationError,
    MatchRequestError,
    MatchResponseError,
)

RESULT = {
    "extracted_skills": ["Python", "FastAPI"],
    "extracted_experience": [
        {
            "company": "Meridian Labs",
            "title": "Senior Backend Engineer",
            "duration": "2022 - Present",
            "summary": "Built REST APIs.",
        }
    ],
    "extracted_education": [
        {"degree": "B.E.", "institution": "PSG College", "year": "2018"}
    ],
    "match_score": 8,
    "justification": "Strong Python background, no Kubernetes exposure.",
}


@pytest.fixture()
def candidate(session):
    job = Job(title="Backend Engineer", description="Python, FastAPI, PostgreSQL.")
    job.candidates = [
        Candidate(filename="priya.pdf", raw_text="Priya Nandakumar\nBackend Engineer")
    ]
    session.add(job)
    session.commit()
    return job.candidates[0]


@pytest.fixture()
def recorded_calls(monkeypatch):
    """Replace the matcher so the endpoint never reaches the network."""
    calls = []

    def fake_match(resume_text, job_description, **kwargs):
        calls.append((resume_text, job_description))
        return dict(RESULT)

    monkeypatch.setattr(scoring, "match_candidate", fake_match)
    return calls


def raise_with(monkeypatch, error):
    def fake_match(*args, **kwargs):
        raise error

    monkeypatch.setattr(scoring, "match_candidate", fake_match)


def test_scoring_writes_every_field_to_the_row(client, session, candidate, recorded_calls):
    response = client.post(f"/candidates/{candidate.id}/score")

    assert response.status_code == 200
    body = response.json()
    assert body["match_score"] == 8
    assert body["extracted_skills"] == ["Python", "FastAPI"]
    assert body["justification"] == RESULT["justification"]

    session.expire_all()
    stored = session.get(Candidate, candidate.id)
    assert stored.match_score == 8
    assert stored.extracted_skills == ["Python", "FastAPI"]
    assert stored.extracted_experience[0]["company"] == "Meridian Labs"
    assert stored.extracted_education[0]["institution"] == "PSG College"
    assert stored.justification == RESULT["justification"]


def test_scoring_passes_the_resume_and_the_parent_job_description(
    client, candidate, recorded_calls
):
    client.post(f"/candidates/{candidate.id}/score")

    resume_text, job_description = recorded_calls[0]
    assert "Priya Nandakumar" in resume_text
    assert job_description == "Python, FastAPI, PostgreSQL."


def test_scoring_twice_overwrites_the_previous_result(
    client, session, candidate, monkeypatch
):
    monkeypatch.setattr(scoring, "match_candidate", lambda *a, **k: dict(RESULT))
    client.post(f"/candidates/{candidate.id}/score")

    second = {**RESULT, "match_score": 3, "justification": "Reassessed downward."}
    monkeypatch.setattr(scoring, "match_candidate", lambda *a, **k: dict(second))
    response = client.post(f"/candidates/{candidate.id}/score")

    assert response.json()["match_score"] == 3
    session.expire_all()
    assert session.get(Candidate, candidate.id).justification == "Reassessed downward."


def test_the_score_shows_up_in_the_candidate_list(client, candidate, recorded_calls):
    client.post(f"/candidates/{candidate.id}/score")

    rows = client.get(f"/jobs/{candidate.job_id}/candidates").json()

    assert rows[0]["match_score"] == 8


def test_scoring_a_missing_candidate_is_404(client, recorded_calls):
    response = client.post("/candidates/999/score")

    assert response.status_code == 404
    assert "999" in response.json()["detail"]
    assert recorded_calls == []


def test_scoring_a_candidate_without_text_is_409(client, session, recorded_calls):
    job = Job(title="QA", description="Testing.")
    job.candidates = [Candidate(filename="empty.pdf", raw_text=None)]
    session.add(job)
    session.commit()

    response = client.post(f"/candidates/{job.candidates[0].id}/score")

    assert response.status_code == 409
    assert "no extracted text" in response.json()["detail"]
    assert recorded_calls == []


def test_a_missing_api_key_is_503(client, candidate, monkeypatch):
    raise_with(monkeypatch, MatchConfigurationError("ANTHROPIC_API_KEY is not set"))

    response = client.post(f"/candidates/{candidate.id}/score")

    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_an_unparseable_response_is_502(client, session, candidate, monkeypatch):
    raise_with(monkeypatch, MatchResponseError("could not parse the response"))

    response = client.post(f"/candidates/{candidate.id}/score")

    assert response.status_code == 502
    session.expire_all()
    assert session.get(Candidate, candidate.id).match_score is None


def test_a_transport_failure_is_502(client, candidate, monkeypatch):
    raise_with(monkeypatch, MatchRequestError("Could not reach the scoring service"))

    assert client.post(f"/candidates/{candidate.id}/score").status_code == 502
