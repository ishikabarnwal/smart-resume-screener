# Smart Resume Screener

Upload a job description, upload resumes against it, and get back a ranked
shortlist where every candidate carries a 1-10 match score and a written
justification for that score. Skills, work history and education are pulled out
of each resume automatically, so the shortlist is readable without opening a
single PDF.

## Architecture

**Backend** - FastAPI serving a small REST API, SQLAlchemy 2.0 over SQLite,
pdfplumber for PDF text extraction, and Google Gemini for both the resume
extraction/scoring pass and a cheap title/description sanity check.

**Frontend** - React 18 single-page app built with Vite, plain CSS, no UI
library. It talks to the API over `fetch` and keeps all state in component
state, since the whole app is one screen.

### How data flows

```text
  Browser (React + Vite)
        |
        |  1. POST /jobs                     { title, description }
        v
   FastAPI  ---->  Gemini title check  ---->  422 if the title names a
        |                                     plainly different role;
        |                                     201 + row in SQLite otherwise
        |
        |  2. POST /jobs/{id}/candidates     resume file (.pdf / .txt)
        v
   FastAPI  ---->  pdfplumber  ---->  raw_text  ---->  SQLite (candidates)
        |
        |  3. POST /candidates/{id}/score
        v
   FastAPI  ---->  Gemini, ONE call  ---->  extracted_skills
        |                                   extracted_experience
        |                                   extracted_education
        |                                   match_score  (1-10)
        |                                   justification
        |                                        |
        |                                        v
        |                        written back to the same candidate row
        |
        |  4. GET /jobs/{id}/candidates/shortlist
        v
   Ranked list: highest score first, unscored candidates last
```

Nothing is queued or scheduled. Each step is a plain request/response cycle, so
a failed parse or a failed score never leaves a half-written record behind.

## LLM prompts

Both prompts go to `gemini-3.6-flash` at `temperature=0.0` with
`response_mime_type="application/json"`, so the API itself will not return prose
or markdown fences. Responses are still parsed with `json.loads` and
shape-checked before anything is written to the database, because valid JSON can
still be the wrong JSON.

### (a) Title / description matching

Runs before a job is created, in `backend/services/title_check.py`. This is
deliberately the cheap call: `max_output_tokens=256`, and the answer is a
two-key object rather than an analysis.

Sent as `system_instruction`:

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

Sent as `contents`, with the two fields substituted in:

```text
<job_title>
{title}
</job_title>

<job_description>
{description}
</job_description>

Does the title match the description? Return the JSON object.
```

Expected reply:

```json
{
  "matches": false,
  "reason": "A doctor is not an aerospace software engineer."
}
```

The prompt is permissive on purpose. A title that is vaguer, more senior or more
junior than the description still counts as a match; only a plainly different
profession or domain is rejected. Blocking a legitimate posting is a worse
failure here than letting an odd title through.

### (b) Resume extraction and scoring

Runs when a candidate is scored, in `backend/services/llm_matcher.py`, with
`max_output_tokens=8192` to leave room for a long resume's extraction.

Sent as `system_instruction`:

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

Sent as `contents`, with the job description and resume text substituted in:

```text
<job_description>
{job_description}
</job_description>

<resume>
{resume_text}
</resume>

Score this resume against the job description and return the JSON object.
```

Expected reply:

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

### Response validation

`match_candidate` rejects a reply that is not a JSON object, is missing any of
the five keys, has a non-list extraction field, has a `match_score` that is not
an integer from 1 to 10, or has a non-string `justification`. A reply the model
withheld on safety grounds, one cut short by the token limit, and a prompt that
was blocked outright are each reported as their own error. The endpoint maps
those to `502`, and a missing API key to `503`.

## Key design decisions

**Extraction and scoring are one LLM call, not two.** The model has to read the
whole resume in order to score it, so asking it to hand back what it read costs
one more response field instead of a second round trip. It also keeps the two in
sync: the justification cites the same experience that got extracted, which
would not be guaranteed if a separate extraction pass had produced it.

**`match_score` is an `Integer` column.** The prompt asks for a 1-10 integer and
the parser refuses anything else, so the column matches the contract exactly.
That makes ordering by score a plain numeric sort with no casting, and it stops
`"8/10"` or `8.0` from landing in the column the shortlist has to sort on.

**Unscored candidates stay in the shortlist.** They come back with a null
`match_score` and sort last via `nullslast`, rather than being filtered out. An
uploaded resume that has not been scored yet is a to-do item, and hiding it
would make the list look complete when it is not. Candidates on the same score
keep their upload order.

**The title check fails open.** If Gemini is unconfigured, unreachable, or
returns something unparseable, the service raises `TitleCheckUnavailable` and
the route treats that as "no opinion" and creates the job anyway. The check is a
guard rail against a mis-typed title, not an authorisation step, and blocking
every job creation on a third-party outage would be the worse failure.

**SQLite with `ON DELETE CASCADE` for job deletion.** The `candidates.job_id`
foreign key is declared `ondelete="CASCADE"` and the relationship sets
`passive_deletes=True`, so deleting a job clears its candidates in the database
rather than by loading every child row into the ORM first. SQLite ignores
foreign keys unless they are switched on per connection, so `PRAGMA
foreign_keys=ON` is set from a connection event listener in
`backend/db/session.py`.

## Setup and run

From a clean clone. Needs Python 3.11+ and Node 18+.

### Backend

```bash
python -m venv venv

venv\Scripts\activate        # Windows
# source venv/bin/activate    # macOS / Linux

pip install -r requirements.txt

copy .env.example .env        # Windows
# cp .env.example .env        # macOS / Linux
```

Then open `.env` and set `GEMINI_API_KEY` to a key from
[Google AI Studio](https://aistudio.google.com/apikey). Creating jobs and
uploading resumes works without it; scoring returns `503` until it is set.

```bash
uvicorn backend.main:app --reload
```

- API: http://127.0.0.1:8000
- Interactive docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

Tables are created on startup if they do not exist. There are no migrations, so
after changing a model, delete `resume_screener.db` and let it be rebuilt.

### Frontend

In a second terminal, with the backend already running:

```bash
cd frontend
npm install
npm run dev
```

Opens on http://localhost:5173 and talks to http://127.0.0.1:8000 by default.
Both dev-server origins are already in the backend's `cors_origins`, so there is
nothing else to configure. To point it elsewhere, copy `frontend/.env.example`
to `frontend/.env` and set `VITE_API_BASE`.

### Tests

```bash
pytest
```

The suite covers the parser, both model services, every endpoint, and the delete
cascade. No test makes a network call: the Gemini client is faked at the call
boundary, and the title check is stubbed to approve by default so creating a job
in a test never reaches the API.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service health check |
| `POST` | `/jobs` | Create a job; `422` if the title does not match the description |
| `GET` | `/jobs` | List jobs, newest first |
| `GET` | `/jobs/{job_id}` | Fetch a single job |
| `DELETE` | `/jobs/{job_id}` | Delete a job and, by cascade, all of its candidates |
| `POST` | `/jobs/{job_id}/candidates` | Upload a resume (`.pdf` or `.txt`), extract its text, store it |
| `GET` | `/jobs/{job_id}/candidates` | List the candidates uploaded for a job |
| `GET` | `/jobs/{job_id}/candidates/shortlist` | Rank a job's candidates by match score, best first |
| `POST` | `/candidates/{candidate_id}/score` | Extract and score one resume against its job, then store the result |

Uploads are capped at 10 MB and must be `.pdf` or `.txt`.

```bash
curl -X POST http://127.0.0.1:8000/jobs \
  -H 'Content-Type: application/json' \
  -d '{"title": "Backend Engineer", "description": "Python, FastAPI, PostgreSQL."}'

curl -X POST http://127.0.0.1:8000/jobs/1/candidates -F "file=@resume.pdf"

curl -X POST http://127.0.0.1:8000/candidates/1/score

curl http://127.0.0.1:8000/jobs/1/candidates/shortlist
```

## Tech stack

| Library | Version | Why |
| --- | --- | --- |
| fastapi | 0.141.1 | Typed request/response models and generated OpenAPI docs for free |
| uvicorn[standard] | 0.52.4 | ASGI server for FastAPI, with reload during development |
| pydantic | 2.13.4 | Validates payloads at the edge, so routes never see a blank title |
| pydantic-settings | 2.15.0 | Loads config from `.env` into a typed `Settings` object |
| python-multipart | 0.0.32 | Required by FastAPI to accept the resume file upload |
| sqlalchemy | 2.0.52 | ORM with typed `Mapped[]` columns; declares the cascade the delete relies on |
| pdfplumber | 0.11.10 | Reliable per-page text extraction from PDF resumes |
| google-genai | 2.19.0 | Official Gemini SDK; supports the JSON response mode both prompts depend on |
| httpx | 0.28.1 | Transport under the SDK; its errors are caught by name for clean failures |
| python-dotenv | 1.2.3 | Reads `.env` during local development |
| pytest | 9.1.1 | Test runner; fixtures hand each test a throwaway SQLite database |
| react / react-dom | 18.3.1 | Component state is enough for a one-screen app |
| vite | 6.0.7 | Fast dev server and build, with `VITE_API_BASE` for pointing at another API |
| @vitejs/plugin-react | 4.3.4 | JSX transform and fast refresh |

Styling is plain CSS in `frontend/src/styles.css`. No CSS framework, no
component library.

## Project layout

```text
backend/
  main.py          app setup, CORS, router mounting
  config.py        settings loaded from the environment
  api/routes/      HTTP endpoints, one module per resource
  api/deps.py      shared lookups (get_job_or_404, get_candidate_or_404)
  db/              engine, session, SQLite foreign-key pragma
  models/          SQLAlchemy tables
  schemas/         request and response shapes
  services/        resume_parser, llm_matcher, title_check
frontend/
  src/components/  JobForm, JobList, ResumeUpload, Shortlist
  src/api.js       every call to the backend
tests/             one module per unit under test
data/              sample resumes and job descriptions
```
