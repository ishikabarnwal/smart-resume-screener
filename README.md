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
