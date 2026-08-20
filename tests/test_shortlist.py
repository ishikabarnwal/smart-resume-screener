import pytest

from backend.models import Candidate, Job


def make_candidate(filename, score=None, **kwargs):
    return Candidate(
        filename=filename,
        raw_text=f"resume text for {filename}",
        match_score=score,
        justification=None if score is None else f"Scored {score}.",
        **kwargs,
    )


@pytest.fixture()
def job(session):
    job = Job(title="Backend Engineer", description="Python, FastAPI, PostgreSQL.")
    session.add(job)
    session.commit()
    return job


def shortlist(client, job_id):
    return client.get(f"/jobs/{job_id}/candidates/shortlist")


def test_scored_candidates_come_back_highest_first(client, session, job):
    job.candidates = [
        make_candidate("mid.pdf", score=5),
        make_candidate("best.pdf", score=9),
        make_candidate("worst.pdf", score=2),
    ]
    session.commit()

    response = shortlist(client, job.id)

    assert response.status_code == 200
    assert [row["filename"] for row in response.json()] == [
        "best.pdf",
        "mid.pdf",
        "worst.pdf",
    ]
    assert [row["match_score"] for row in response.json()] == [9, 5, 2]


def test_unscored_candidates_sort_last(client, session, job):
    job.candidates = [
        make_candidate("unscored_first.pdf"),
        make_candidate("low.pdf", score=3),
        make_candidate("unscored_second.pdf"),
        make_candidate("high.pdf", score=10),
    ]
    session.commit()

    rows = shortlist(client, job.id).json()

    assert [row["filename"] for row in rows] == [
        "high.pdf",
        "low.pdf",
        "unscored_first.pdf",
        "unscored_second.pdf",
    ]
    assert [row["match_score"] for row in rows] == [10, 3, None, None]


def test_unscored_candidates_are_kept_not_dropped(client, session, job):
    job.candidates = [make_candidate("scored.pdf", score=7), make_candidate("new.pdf")]
    session.commit()

    rows = shortlist(client, job.id).json()

    assert len(rows) == 2
    assert rows[-1]["filename"] == "new.pdf"
    assert rows[-1]["match_score"] is None


def test_candidates_on_the_same_score_keep_upload_order(client, session, job):
    job.candidates = [
        make_candidate("first.pdf", score=6),
        make_candidate("second.pdf", score=6),
        make_candidate("third.pdf", score=6),
    ]
    session.commit()

    rows = shortlist(client, job.id).json()

    assert [row["filename"] for row in rows] == [
        "first.pdf",
        "second.pdf",
        "third.pdf",
    ]


def test_every_scored_field_is_returned(client, session, job):
    candidate = make_candidate("priya.pdf", score=9)
    candidate.extracted_skills = ["Python", "FastAPI"]
    candidate.extracted_experience = [
        {
            "company": "Meridian Labs",
            "title": "Senior Backend Engineer",
            "duration": "2022 - Present",
            "summary": "Built REST APIs.",
        }
    ]
    candidate.extracted_education = [
        {"degree": "B.E.", "institution": "PSG College", "year": "2018"}
    ]
    candidate.justification = "Strong Python background."
    job.candidates = [candidate]
    session.commit()

    row = shortlist(client, job.id).json()[0]

    assert row["filename"] == "priya.pdf"
    assert row["extracted_skills"] == ["Python", "FastAPI"]
    assert row["extracted_experience"][0]["company"] == "Meridian Labs"
    assert row["extracted_education"][0]["institution"] == "PSG College"
    assert row["match_score"] == 9
    assert row["justification"] == "Strong Python background."


def test_a_job_with_no_candidates_returns_an_empty_list(client, job):
    response = shortlist(client, job.id)

    assert response.status_code == 200
    assert response.json() == []


def test_a_job_with_only_unscored_candidates_still_returns_them(client, session, job):
    job.candidates = [make_candidate("one.pdf"), make_candidate("two.pdf")]
    session.commit()

    rows = shortlist(client, job.id).json()

    assert [row["filename"] for row in rows] == ["one.pdf", "two.pdf"]
    assert all(row["match_score"] is None for row in rows)


def test_an_unknown_job_is_404(client):
    response = shortlist(client, 999)

    assert response.status_code == 404
    assert "999" in response.json()["detail"]


def test_the_shortlist_is_scoped_to_one_job(client, session, job):
    other = Job(title="Data Analyst", description="SQL and dashboards.")
    other.candidates = [make_candidate("analyst.pdf", score=10)]
    session.add(other)
    job.candidates = [make_candidate("backend.pdf", score=4)]
    session.commit()

    rows = shortlist(client, job.id).json()

    assert [row["filename"] for row in rows] == ["backend.pdf"]
    assert rows[0]["job_id"] == job.id


def test_shortlist_reflects_a_score_written_by_the_scoring_endpoint(
    client, session, job, monkeypatch
):
    """End to end: an unscored candidate moves up once it is scored."""
    from backend.api.routes import scoring

    job.candidates = [
        make_candidate("already_scored.pdf", score=6),
        make_candidate("pending.pdf"),
    ]
    session.commit()
    pending_id = job.candidates[1].id

    assert [r["filename"] for r in shortlist(client, job.id).json()] == [
        "already_scored.pdf",
        "pending.pdf",
    ]

    monkeypatch.setattr(
        scoring,
        "match_candidate",
        lambda *a, **k: {
            "extracted_skills": ["Python"],
            "extracted_experience": [],
            "extracted_education": [],
            "match_score": 9,
            "justification": "Now scored.",
        },
    )
    assert client.post(f"/candidates/{pending_id}/score").status_code == 200

    rows = shortlist(client, job.id).json()
    assert [row["filename"] for row in rows] == [
        "pending.pdf",
        "already_scored.pdf",
    ]
    assert rows[0]["match_score"] == 9
