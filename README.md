# Smart Resume Screener

Upload a job description, upload resumes against it, get back a ranked
shortlist. Every candidate carries a 1-10 match score, a written justification
for it, and the skills, work history and education pulled out of their resume.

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

## LLM prompts

Both go to `gemini-3.6-flash` at `temperature=0.0` with
`response_mime_type="application/json"`, so the API will not return prose or
fences. Replies are still `json.loads`-ed and shape-checked before anything is
stored - valid JSON can still be the wrong JSON.

### (a) Title / description check

`backend/services/title_check.py`. The cheap one: `max_output_tokens=256`,
answer is `{"matches": bool, "reason": str}`. Written to be permissive - a
vaguer or more/less senior title still matches, only a plainly different
profession is rejected.

`system_instruction`:

```text
You check whether a job title names the same role as the job description it was posted with.

Return ONLY a single JSON object with exactly these two keys:

"matches": boolean. true if the title is a plausible name for the role the
  description actually describes, false only if the two clearly describe
  different professions or domains.

"reason": string, one short sentence of at most 20 words explaining the answer.

Be permissive. A title is often shorter, vaguer, more senior or more junior
than the description, and all of that still counts as a match. Answer false
only when the title names a plainly different profession or field than the
description does, such as the title "Doctor" over a description of an
aerospace software engineering role.
```

`contents`:

```text
<job_title>
{title}
</job_title>

<job_description>
{description}
</job_description>

Does the title match the description? Return the JSON object.
```

### (b) Resume extraction and scoring

`backend/services/llm_matcher.py`, `max_output_tokens=8192`.

`system_instruction`:

```text
You are a technical recruiter screening one resume against one job description.

Return ONLY a single JSON object and nothing else. Do not wrap it in markdown code fences. Do not write any explanation before or after it.

The object must have exactly these five keys:

"extracted_skills": array of strings. The concrete skills, tools, languages and
  frameworks named in the resume, using the resume's own wording. Empty array if
  the resume names none.

"extracted_experience": array of objects, most recent role first. Each object
  has "company" (string), "title" (string), "duration" (string, as written in
  the resume) and "summary" (string, one sentence on what they did there).
  Empty array if the resume lists no roles.

"extracted_education": array of objects. Each object has "degree" (string),
  "institution" (string) and "year" (string). Empty array if the resume lists
  no education.

"match_score": integer from 1 to 10 for how well this candidate fits this job
  description. 1 means no fit at all, 10 means an excellent fit. Weigh the
  required skills the candidate has and lacks, the depth and relevance of their
  experience, and whether their seniority matches the role.

"justification": string of two or three sentences explaining that score. Name
  the specific strengths and the specific gaps that drove it. Refer to details
  from the resume rather than speaking in generalities.

Use only what the resume actually states. Never invent employers, dates,
qualifications or skills. If a text field is missing from the resume use an
empty string, and if a list has nothing in it use an empty array.
```

`contents`:

```text
<job_description>
{job_description}
</job_description>

<resume>
{resume_text}
</resume>

Score this resume against the job description and return the JSON object.
```

Reply:

```json
{
  "extracted_skills": ["Python", "FastAPI", "PostgreSQL"],
  "extracted_experience": [
    {
      "company": "Meridian Labs",
      "title": "Senior Backend Engineer",
      "duration": "2022 - Present",
      "summary": "Built REST APIs serving 40,000 requests per minute."
    }
  ],
  "extracted_education": [
    {
      "degree": "B.E. Computer Science",
      "institution": "PSG College of Technology",
      "year": "2018"
    }
  ],
  "match_score": 8,
  "justification": "Strong Python and API background. No Kubernetes exposure."
}
```

## Design decisions

- Extraction and scoring are one call, not two - the model reads the whole
  resume either way, and the justification then cites what was extracted.
- `match_score` is an `Integer` column, so ordering is a plain numeric sort.
- Unscored candidates stay in the shortlist with a null score, sorted last.
- The title check fails open: if Gemini is down or unconfigured the job is
  created anyway.
- `candidates.job_id` is `ON DELETE CASCADE` with `passive_deletes=True`, so
  deleting a job clears its candidates in the database.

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

Runs on http://localhost:5173, talks to http://127.0.0.1:8000. Both dev-server
origins are already in `cors_origins`. Override with `VITE_API_BASE` in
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

```bash
curl -X POST http://127.0.0.1:8000/jobs \
  -H 'Content-Type: application/json' \
  -d '{"title": "Backend Engineer", "description": "Python, FastAPI, PostgreSQL."}'

curl -X POST http://127.0.0.1:8000/jobs/1/candidates -F "file=@resume.pdf"
curl -X POST http://127.0.0.1:8000/candidates/1/score
curl http://127.0.0.1:8000/jobs/1/candidates/shortlist
```

## Stack

Backend: fastapi 0.141.1, uvicorn 0.52.4, pydantic 2.13.4, pydantic-settings
2.15.0, python-multipart 0.0.32, sqlalchemy 2.0.52, pdfplumber 0.11.10,
google-genai 2.19.0, httpx 0.28.1, python-dotenv 1.2.3, pytest 9.1.1.

Frontend: react 18.3.1, vite 6.0.7, @vitejs/plugin-react 4.3.4. Plain CSS in
`src/styles.css` - no CSS framework, no component library.

httpx is a direct dependency rather than a transitive one because the matcher
catches its connection errors by name.
