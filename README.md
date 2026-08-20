# Smart Resume Screener

Upload a job description and a batch of resumes, and get back a ranked shortlist
with per-candidate match scores and reasoning.

## Stack

- FastAPI (Python) backend
- SQLite for storage
- pdfplumber for resume text extraction
- LLM-based matching between resume text and job description

## Setup

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS / Linux

pip install -r requirements.txt

copy .env.example .env       # then fill in the values
```

## Running

```bash
uvicorn backend.main:app --reload
```

- API docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health check |
| POST | `/jobs` | Create a job from a title and description |
| GET | `/jobs` | List jobs, newest first |
| GET | `/jobs/{job_id}` | Fetch a single job |
| POST | `/jobs/{job_id}/candidates` | Upload a resume (`.pdf` or `.txt`), extract its text, store it |
| GET | `/jobs/{job_id}/candidates` | List the candidates uploaded for a job |

Uploads are capped at 10 MB and must be `.pdf` or `.txt`.

```bash
curl -X POST http://127.0.0.1:8000/jobs -H 'Content-Type: application/json' -d '{"title": "Backend Engineer", "description": "Python, FastAPI, PostgreSQL."}'

curl -X POST http://127.0.0.1:8000/jobs/1/candidates -F "file=@resume.pdf"
```

## Tests

```bash
pytest
```

## Layout

```
backend/
  main.py          app setup and router mounting
  config.py        settings loaded from the environment
  api/routes/      HTTP endpoints
  db/              database session and setup
  models/          database tables
  schemas/         request and response shapes
  services/        parsing, matching, scoring
tests/
data/              sample resumes and job descriptions
```
