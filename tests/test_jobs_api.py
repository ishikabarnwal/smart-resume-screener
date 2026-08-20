from backend.models import Job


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
