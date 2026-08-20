# Smart Resume Screener

Upload a job description and a batch of resumes, and get back a ranked shortlist
with per-candidate match scores and reasoning.

## Stack

- FastAPI (Python) backend
- SQLite for storage
- pdfplumber for resume text extraction
- Google Gemini for matching resume text against a job description
- React (Vite) frontend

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

Tables are created on startup if they do not exist. There are no migrations,
so after changing a model, delete `resume_screener.db` and let it be rebuilt.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health check |
| POST | `/jobs` | Create a job from a title and description |
| GET | `/jobs` | List jobs, newest first |
| GET | `/jobs/{job_id}` | Fetch a single job |
| POST | `/jobs/{job_id}/candidates` | Upload a resume (`.pdf` or `.txt`), extract its text, store it |
| GET | `/jobs/{job_id}/candidates` | List the candidates uploaded for a job |
| GET | `/jobs/{job_id}/candidates/shortlist` | Rank a job's candidates by match score, best first |
| POST | `/candidates/{candidate_id}/score` | Score a candidate's resume against its job and store the result |

Uploads are capped at 10 MB and must be `.pdf` or `.txt`.

The shortlist keeps candidates that have not been scored yet rather than
hiding them: they sort to the bottom with a null `match_score`. Candidates on
the same score stay in upload order.

```bash
curl -X POST http://127.0.0.1:8000/jobs -H 'Content-Type: application/json' -d '{"title": "Backend Engineer", "description": "Python, FastAPI, PostgreSQL."}'

curl -X POST http://127.0.0.1:8000/jobs/1/candidates -F "file=@resume.pdf"
```

## LLM Prompts

Scoring is a single call to Google's `gemini-3.6-flash`
(`backend/services/llm_matcher.py`), sent with `temperature=0.0` and
`max_output_tokens=8192`. The prompt asks for one JSON object and nothing
else, and the request also sets `response_mime_type="application/json"` so the
API itself will not return prose or code fences. The reply is still parsed with
`json.loads` and validated before it reaches the database, because valid JSON
can still be the wrong shape.

### System prompt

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

### User prompt

The job description and resume text are substituted into this template and sent
as `contents`:

```text
<job_description>
{job_description}
</job_description>

<resume>
{resume_text}
</resume>

Score this resume against the job description and return the JSON object.
```

### Expected response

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

### Validation

`match_candidate` rejects a response that is not a JSON object, is missing any
of the five keys, has a non-list extraction field, has a `match_score` that is
not an integer from 1 to 10, or has a non-string `justification`. A
reply the model withheld on safety grounds, one cut short by the token limit,
and a prompt that was blocked outright are each reported as their own error.
The endpoint maps these to 502, and a missing API key to 503.

## Frontend

A single-page React app in `frontend/`. Start the backend first, then:

```bash
cd frontend
npm install
npm run dev
```

It opens on http://localhost:5173 and talks to http://127.0.0.1:8000 by default.
Point it somewhere else by copying `frontend/.env.example` to `frontend/.env`
and setting `VITE_API_BASE`. Those two dev-server origins are already in the
backend's `cors_origins`, so no extra setup is needed.

The page lets you create a job, pick one from the list, upload a `.pdf` or
`.txt` resume against it, score any candidate, and read the resulting shortlist
with its skills, experience, education and justification.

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
