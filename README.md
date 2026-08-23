# Smart Resume Screener

Upload a job description, upload resumes against it, get back a ranked
shortlist. Every candidate carries a 1-10 match score, a written justification
for it, and the skills, work history and education pulled out of their resume.

## Live demo

- App: https://smart-resume-screener-project.vercel.app
- API: https://smart-resume-screener-api-semu.onrender.com

The API is on a free tier that sleeps when idle, so the first request after a
quiet spell takes 30-60 seconds while it wakes up. Later requests are normal.

## Architecture

FastAPI + SQLAlchemy over SQLite on the backend, React 18 + Vite on the front,
pdfplumber for PDF text, Gemini for the extraction/scoring pass and for a cheap
title/description check. No queues or background jobs - every step is one
request/response cycle.

```text
Browser (React + Vite)
   |
   |  POST /jobs                       title + description
   +--> title check (Gemini) ------->  422 if the title names a different
   |                                   role, otherwise the job row is written
   |
   |  POST /jobs/{id}/candidates       .pdf / .txt
   +--> pdfplumber -> raw_text ---->   candidates row
   |
   |  POST /candidates/{id}/score
   +--> Gemini, ONE call ---------->   skills + experience + education
   |                                   + match_score + justification,
   |                                   written back onto the same row
   |
   |  GET /jobs/{id}/candidates/shortlist
   +--> ranked, best score first, unscored last
```

See [PROMPTS.md](PROMPTS.md) for the exact LLM prompts used.

## Setup and run

Python 3.11+, Node 18+.

```bash
python -m venv venv

venv\Scripts\activate        # Windows
# source venv/bin/activate    # macOS / Linux

pip install -r requirements.txt

copy .env.example .env        # cp on macOS / Linux
```

Set `GEMINI_API_KEY` in `.env` (key from
[Google AI Studio](https://aistudio.google.com/apikey)). Jobs and uploads work
without it; scoring returns `503` until it is set.

```bash
uvicorn backend.main:app --reload
```

Docs at http://127.0.0.1:8000/docs. Tables are created on startup. No
migrations - after changing a model, delete `resume_screener.db` and let it
rebuild.

Frontend, in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Runs on http://localhost:5173, talks to http://localhost:8000. Both dev-server
origins are already in `cors_origins`. Override with `VITE_API_URL` in
`frontend/.env`.

Tests:

```bash
pytest
```

Nothing in the suite hits the network - the Gemini client is faked and the
title check is stubbed to approve.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health check |
| `POST` | `/jobs` | Create a job; `422` if the title does not match the description |
| `GET` | `/jobs` | List jobs, newest first |
| `GET` | `/jobs/{job_id}` | Fetch one job |
| `DELETE` | `/jobs/{job_id}` | Delete a job and, by cascade, its candidates |
| `POST` | `/jobs/{job_id}/candidates` | Upload a resume, extract its text, store it |
| `GET` | `/jobs/{job_id}/candidates` | List a job's candidates |
| `GET` | `/jobs/{job_id}/candidates/shortlist` | Rank a job's candidates, best first |
| `POST` | `/candidates/{candidate_id}/score` | Extract and score one resume, store the result |

Uploads are capped at 10 MB and must be `.pdf` or `.txt`.
