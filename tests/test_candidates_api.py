import pytest
from sqlalchemy import select

from backend.models import Candidate, Job
from tests.conftest import FIXTURES_DIR


@pytest.fixture()
def job(session):
    job = Job(title="Backend Engineer", description="Python, FastAPI, SQL.")
    session.add(job)
    session.commit()
    return job


def upload(client, job_id, path, content_type="application/pdf"):
    with path.open("rb") as handle:
        return client.post(
            f"/jobs/{job_id}/candidates",
            files={"file": (path.name, handle, content_type)},
        )


def test_upload_stores_the_extracted_text(client, session, job):
    response = upload(client, job.id, FIXTURES_DIR / "sample_resume.pdf")

    assert response.status_code == 201
    body = response.json()
    assert body["job_id"] == job.id
    assert body["filename"] == "sample_resume.pdf"
    assert body["characters_extracted"] > 0

    stored = session.get(Candidate, body["id"])
    assert "Priya Nandakumar" in stored.raw_text
    assert "B.E. Computer Science, PSG College of Technology, 2018" in stored.raw_text


def test_upload_accepts_a_txt_resume(client, session, job):
    response = upload(
        client, job.id, FIXTURES_DIR / "sample_resume.txt", content_type="text/plain"
    )

    assert response.status_code == 201
    stored = session.get(Candidate, response.json()["id"])
    assert "Rahul Iyer" in stored.raw_text


def test_upload_leaves_the_step_4_fields_empty(client, session, job):
    response = upload(client, job.id, FIXTURES_DIR / "sample_resume.pdf")

    stored = session.get(Candidate, response.json()["id"])
    assert stored.extracted_skills == []
    assert stored.extracted_experience == []
    assert stored.extracted_education == []
    assert stored.match_score is None
    assert stored.justification is None


def test_upload_to_a_missing_job_is_404(client):
    response = upload(client, 999, FIXTURES_DIR / "sample_resume.pdf")

    assert response.status_code == 404
    assert "999" in response.json()["detail"]


def test_upload_rejects_an_unsupported_extension(client, session, job):
    response = client.post(
        f"/jobs/{job.id}/candidates",
        files={"file": ("resume.docx", b"PK\x03\x04 nope", "application/msword")},
    )

    assert response.status_code == 415
    assert session.scalars(select(Candidate)).all() == []


def test_upload_rejects_a_corrupt_pdf(client, session, job):
    response = upload(client, job.id, FIXTURES_DIR / "corrupt.pdf")

    assert response.status_code == 422
    assert "Could not read the PDF" in response.json()["detail"]
    assert session.scalars(select(Candidate)).all() == []


def test_upload_strips_directory_components_from_the_filename(client, session, job):
    with (FIXTURES_DIR / "sample_resume.pdf").open("rb") as handle:
        response = client.post(
            f"/jobs/{job.id}/candidates",
            files={
                "file": (
                    "../../etc/sample_resume.pdf",
                    handle,
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 201
    assert response.json()["filename"] == "sample_resume.pdf"


def test_list_candidates_returns_uploads_for_the_job(client, job):
    upload(client, job.id, FIXTURES_DIR / "sample_resume.pdf")
    upload(client, job.id, FIXTURES_DIR / "sample_resume.txt", content_type="text/plain")

    response = client.get(f"/jobs/{job.id}/candidates")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 2
    assert {row["filename"] for row in body} == {
        "sample_resume.pdf",
        "sample_resume.txt",
    }


def test_list_candidates_omits_raw_text(client, job):
    upload(client, job.id, FIXTURES_DIR / "sample_resume.pdf")

    row = client.get(f"/jobs/{job.id}/candidates").json()[0]

    assert "raw_text" not in row
    assert set(row) == {"id", "job_id", "filename", "match_score", "created_at"}


def test_list_candidates_is_scoped_to_one_job(client, session, job):
    other = Job(title="Data Analyst", description="SQL and dashboards.")
    session.add(other)
    session.commit()

    upload(client, job.id, FIXTURES_DIR / "sample_resume.pdf")

    assert len(client.get(f"/jobs/{job.id}/candidates").json()) == 1
    assert client.get(f"/jobs/{other.id}/candidates").json() == []


def test_list_candidates_for_a_missing_job_is_404(client):
    assert client.get("/jobs/999/candidates").status_code == 404
