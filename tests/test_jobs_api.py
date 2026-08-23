from sqlalchemy import func, select

from backend.api.routes import jobs
from backend.models import Candidate, Job
from backend.services.title_check import TitleCheckUnavailable, TitleVerdict
from tests.conftest import FIXTURES_DIR


def answer_with(monkeypatch, verdict):
    """Replace the title check with a fixed answer, or an error to raise."""
    calls = []

    def fake_check(title, description):
        calls.append((title, description))
        if isinstance(verdict, Exception):
            raise verdict
        return verdict

    monkeypatch.setattr(jobs, "check_title_matches_description", fake_check)
    return calls


def count_of(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_create_job_returns_the_stored_row(client, session):
    response = client.post(
        "/jobs",
        json={"title": "Backend Engineer", "description": "Python, FastAPI, SQL."},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Backend Engineer"
    assert body["description"] == "Python, FastAPI, SQL."
    assert body["created_at"]

    stored = session.get(Job, body["id"])
    assert stored.title == "Backend Engineer"


def test_create_job_trims_surrounding_whitespace(client):
    response = client.post(
        "/jobs",
        json={"title": "  Data Analyst  ", "description": "  SQL and dashboards.  "},
    )

    body = response.json()
    assert body["title"] == "Data Analyst"
    assert body["description"] == "SQL and dashboards."


def test_create_job_rejects_a_blank_title(client):
    response = client.post("/jobs", json={"title": "   ", "description": "Valid."})

    assert response.status_code == 422


def test_create_job_rejects_a_blank_description(client):
    response = client.post("/jobs", json={"title": "Valid", "description": ""})

    assert response.status_code == 422


def test_create_job_requires_both_fields(client):
    assert client.post("/jobs", json={"title": "Only a title"}).status_code == 422


def test_list_jobs_is_newest_first(client):
    first = client.post("/jobs", json={"title": "First", "description": "One."}).json()
    second = client.post("/jobs", json={"title": "Second", "description": "Two."}).json()

    response = client.get("/jobs")

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [second["id"], first["id"]]


def test_list_jobs_is_empty_before_anything_is_created(client):
    assert client.get("/jobs").json() == []


def test_get_a_single_job(client):
    created = client.post(
        "/jobs", json={"title": "QA Engineer", "description": "Test plans."}
    ).json()

    response = client.get(f"/jobs/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_get_a_missing_job_is_404(client):
    response = client.get("/jobs/999")

    assert response.status_code == 404
    assert "999" in response.json()["detail"]


def test_a_created_job_accepts_candidate_uploads(client):
    """The two routers share the /jobs prefix, so check they coexist."""
    job = client.post(
        "/jobs", json={"title": "Backend Engineer", "description": "Python."}
    ).json()

    assert client.get(f"/jobs/{job['id']}/candidates").json() == []


# --- title / description agreement -------------------------------------------


def test_a_matching_title_is_created(client, monkeypatch):
    calls = answer_with(
        monkeypatch,
        TitleVerdict(matches=True, reason="Both describe a backend engineer."),
    )

    response = client.post(
        "/jobs",
        json={
            "title": "Backend Engineer",
            "description": "Python and FastAPI services on PostgreSQL.",
        },
    )

    assert response.status_code == 201
    assert calls == [
        ("Backend Engineer", "Python and FastAPI services on PostgreSQL.")
    ]


def test_a_mismatched_title_is_rejected(client, session, monkeypatch):
    answer_with(
        monkeypatch,
        TitleVerdict(
            matches=False, reason="A doctor is not an aerospace software engineer."
        ),
    )

    response = client.post(
        "/jobs",
        json={
            "title": "doctor",
            "description": "Flight control software in C++ for satellite guidance.",
        },
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "don't appear to match" in detail
    assert "aerospace software engineer" in detail
    # Nothing was written.
    assert count_of(session, Job) == 0


def test_a_job_is_still_created_when_the_check_is_unavailable(client, monkeypatch):
    """The check is advisory, so an outage must not block job creation."""
    answer_with(monkeypatch, TitleCheckUnavailable("GEMINI_API_KEY is not set"))

    response = client.post(
        "/jobs", json={"title": "Backend Engineer", "description": "Python and SQL."}
    )

    assert response.status_code == 201


def test_the_check_runs_on_the_trimmed_values(client, monkeypatch):
    calls = answer_with(monkeypatch, TitleVerdict(matches=True, reason=""))

    client.post(
        "/jobs", json={"title": "  Data Analyst  ", "description": "  SQL.  "}
    )

    assert calls == [("Data Analyst", "SQL.")]


def test_an_invalid_payload_never_reaches_the_check(client, monkeypatch):
    calls = answer_with(monkeypatch, TitleVerdict(matches=True, reason=""))

    assert client.post("/jobs", json={"title": "  "}).status_code == 422
    assert calls == []


# --- delete ------------------------------------------------------------------


def test_delete_removes_the_job(client, session):
    job = client.post(
        "/jobs", json={"title": "Doctor", "description": "Sees patients."}
    ).json()

    response = client.delete(f"/jobs/{job['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/jobs/{job['id']}").status_code == 404
    assert count_of(session, Job) == 0


def test_delete_cascades_to_the_jobs_candidates(client, session):
    job = Job(title="Backend Engineer", description="Python and SQL.")
    job.candidates = [
        Candidate(filename="priya.pdf", raw_text="Priya Nandakumar"),
        Candidate(filename="arjun.pdf", raw_text="Arjun Rao"),
    ]
    keeper = Job(title="Data Analyst", description="Dashboards.")
    keeper.candidates = [Candidate(filename="meera.pdf", raw_text="Meera Iyer")]
    session.add_all([job, keeper])
    session.commit()

    response = client.delete(f"/jobs/{job.id}")

    assert response.status_code == 204
    session.expire_all()
    # The other job and its candidate are untouched.
    assert count_of(session, Job) == 1
    assert count_of(session, Candidate) == 1
    remaining = session.scalars(select(Candidate)).all()
    assert [row.filename for row in remaining] == ["meera.pdf"]


def test_delete_a_missing_job_is_404(client):
    response = client.delete("/jobs/999")

    assert response.status_code == 404
    assert "999" in response.json()["detail"]


def test_delete_is_not_repeatable(client):
    job = client.post(
        "/jobs", json={"title": "Temp", "description": "Short lived."}
    ).json()

    assert client.delete(f"/jobs/{job['id']}").status_code == 204
    assert client.delete(f"/jobs/{job['id']}").status_code == 404


# --- the description as an uploaded file --------------------------------------


def create_with_file(client, path, title="Senior Backend Engineer", content_type=None):
    """POST /jobs as multipart, with the description carried by a file."""
    guessed = content_type or (
        "application/pdf" if path.suffix == ".pdf" else "text/plain"
    )
    with path.open("rb") as handle:
        return client.post(
            "/jobs",
            data={"title": title},
            files={"file": (path.name, handle, guessed)},
        )


def test_create_job_from_a_txt_description(client, session):
    response = create_with_file(client, FIXTURES_DIR / "sample_job_description.txt")

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Senior Backend Engineer"
    assert "Python, FastAPI, PostgreSQL" in body["description"]

    # Stored exactly like a pasted description: plain text on the job row.
    stored = session.get(Job, body["id"])
    assert stored.description == body["description"]


def test_create_job_from_a_pdf_description(client, session):
    response = create_with_file(client, FIXTURES_DIR / "sample_job_description.pdf")

    assert response.status_code == 201
    body = response.json()
    assert "Nice to have: Kubernetes" in body["description"]
    assert session.get(Job, body["id"]).description == body["description"]


def test_the_uploaded_description_reaches_the_title_check(client, monkeypatch):
    """The check must see the extracted text, not an empty description."""
    calls = answer_with(monkeypatch, TitleVerdict(matches=True, reason=""))

    create_with_file(client, FIXTURES_DIR / "sample_job_description.txt")

    assert len(calls) == 1
    title, description = calls[0]
    assert title == "Senior Backend Engineer"
    assert "FastAPI" in description


def test_a_mismatched_title_is_rejected_on_the_upload_path(client, session, monkeypatch):
    answer_with(
        monkeypatch, TitleVerdict(matches=False, reason="A chef is not an engineer.")
    )

    response = create_with_file(client, FIXTURES_DIR / "sample_job_description.txt", title="Chef")

    assert response.status_code == 422
    assert "don't appear to match" in response.json()["detail"]
    assert count_of(session, Job) == 0


def test_an_unsupported_description_file_is_rejected(client, session, tmp_path):
    path = tmp_path / "description.docx"
    path.write_bytes(b"not really a word document")

    response = create_with_file(client, path, content_type="application/octet-stream")

    assert response.status_code == 415
    assert count_of(session, Job) == 0


def test_an_unreadable_description_pdf_is_rejected(client, session):
    response = create_with_file(client, FIXTURES_DIR / "corrupt.pdf")

    assert response.status_code == 422
    assert count_of(session, Job) == 0


def test_a_form_without_a_title_is_rejected(client, session):
    response = create_with_file(client, FIXTURES_DIR / "sample_job_description.txt", title="  ")

    assert response.status_code == 422
    assert count_of(session, Job) == 0


def test_a_form_with_neither_a_file_nor_a_description_is_rejected(client):
    response = client.post("/jobs", data={"title": "Backend Engineer"})

    assert response.status_code == 422


def test_a_form_can_still_send_the_description_as_text(client):
    """Multipart without a file behaves like the JSON path."""
    response = client.post(
        "/jobs", data={"title": "Data Analyst", "description": "SQL and dashboards."}
    )

    assert response.status_code == 201
    assert response.json()["description"] == "SQL and dashboards."
