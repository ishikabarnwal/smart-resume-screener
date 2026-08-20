"""Score a resume against a job description with a single model call."""

import json
import re
from typing import Any

import anthropic

from backend.config import get_settings

MODEL = "claude-opus-5"
MAX_TOKENS = 16000
EFFORT = "medium"

MIN_SCORE = 1
MAX_SCORE = 10

LIST_FIELDS = ("extracted_skills", "extracted_experience", "extracted_education")
REQUIRED_FIELDS = (*LIST_FIELDS, "match_score", "justification")

SYSTEM_PROMPT = """\
You are a technical recruiter screening one resume against one job description.

Return ONLY a single JSON object and nothing else. Do not wrap it in markdown \
code fences. Do not write any explanation before or after it.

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
empty string, and if a list has nothing in it use an empty array."""

USER_PROMPT_TEMPLATE = """\
<job_description>
{job_description}
</job_description>

<resume>
{resume_text}
</resume>

Score this resume against the job description and return the JSON object."""

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


class MatchError(Exception):
    """Base class for every failure in the matching service."""


class MatchConfigurationError(MatchError):
    """The service is not configured well enough to make a call."""


class MatchRequestError(MatchError):
    """The API call itself failed."""


class MatchResponseError(MatchError):
    """A response came back but was not the JSON object that was asked for."""


def build_client() -> anthropic.Anthropic:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise MatchConfigurationError(
            "ANTHROPIC_API_KEY is not set, so resumes cannot be scored. "
            "Add it to your .env file."
        )
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def match_candidate(
    resume_text: str,
    job_description: str,
    *,
    client: anthropic.Anthropic | None = None,
) -> dict[str, Any]:
    """Compare one resume to one job description and return the parsed result.

    The returned dict holds extracted_skills, extracted_experience,
    extracted_education, match_score and justification.
    """
    if not resume_text.strip():
        raise MatchConfigurationError("Cannot score an empty resume")
    if not job_description.strip():
        raise MatchConfigurationError("Cannot score against an empty job description")

    client = client or build_client()

    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            output_config={"effort": EFFORT},
            messages=[
                {
                    "role": "user",
                    "content": USER_PROMPT_TEMPLATE.format(
                        job_description=job_description.strip(),
                        resume_text=resume_text.strip(),
                    ),
                }
            ],
        )
    except anthropic.APIStatusError as exc:
        raise MatchRequestError(
            f"The scoring request failed with status {exc.status_code}: {exc.message}"
        ) from exc
    except anthropic.APIConnectionError as exc:
        raise MatchRequestError(f"Could not reach the scoring service: {exc}") from exc

    return _parse_response(response)


def _parse_response(response: Any) -> dict[str, Any]:
    stop_reason = getattr(response, "stop_reason", None)
    if stop_reason == "refusal":
        raise MatchResponseError("The model declined to score this resume")
    if stop_reason == "max_tokens":
        raise MatchResponseError(
            "The response was cut off before the JSON was complete; "
            "raise MAX_TOKENS and try again"
        )

    text = _response_text(response)
    if not text:
        raise MatchResponseError("The model returned an empty response")

    try:
        payload = json.loads(_strip_code_fences(text))
    except json.JSONDecodeError as exc:
        raise MatchResponseError(
            f"Expected a JSON object but could not parse the response ({exc.msg}). "
            f"Response began: {text[:200]!r}"
        ) from exc

    return _validate(payload)


def _response_text(response: Any) -> str:
    """Join the text blocks, skipping thinking blocks and anything else."""
    return "".join(
        block.text for block in response.content if getattr(block, "type", None) == "text"
    ).strip()


def _strip_code_fences(text: str) -> str:
    """Unwrap a fenced block if one slipped through despite the instruction."""
    match = _FENCE.match(text.strip())
    return match.group(1) if match else text


def _validate(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise MatchResponseError(
            f"Expected a JSON object, got {type(payload).__name__}"
        )

    missing = [field for field in REQUIRED_FIELDS if field not in payload]
    if missing:
        raise MatchResponseError(
            f"Response is missing required field(s): {', '.join(sorted(missing))}"
        )

    for field in LIST_FIELDS:
        if not isinstance(payload[field], list):
            raise MatchResponseError(
                f"{field} should be a list, got {type(payload[field]).__name__}"
            )

    score = payload["match_score"]
    # bool is a subclass of int, so reject it explicitly.
    if isinstance(score, bool) or not isinstance(score, int):
        raise MatchResponseError(
            f"match_score should be an integer, got {type(score).__name__}"
        )
    if not MIN_SCORE <= score <= MAX_SCORE:
        raise MatchResponseError(
            f"match_score should be between {MIN_SCORE} and {MAX_SCORE}, got {score}"
        )

    justification = payload["justification"]
    if not isinstance(justification, str):
        raise MatchResponseError(
            f"justification should be a string, got {type(justification).__name__}"
        )

    return {
        "extracted_skills": payload["extracted_skills"],
        "extracted_experience": payload["extracted_experience"],
        "extracted_education": payload["extracted_education"],
        "match_score": score,
        "justification": justification,
    }
