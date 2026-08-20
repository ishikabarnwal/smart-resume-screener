"""Score a resume against a job description with a single model call."""

import json
import re
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from backend.config import get_settings

MODEL = "gemini-3.6-flash"
MAX_OUTPUT_TOKENS = 8192
TEMPERATURE = 0.0

MIN_SCORE = 1
MAX_SCORE = 10

LIST_FIELDS = ("extracted_skills", "extracted_experience", "extracted_education")
REQUIRED_FIELDS = (*LIST_FIELDS, "match_score", "justification")

# Reasons the model stopped that mean it withheld an answer rather than gave one.
DECLINED_REASONS = frozenset(
    {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}
)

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


def build_client() -> genai.Client:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise MatchConfigurationError(
            "GEMINI_API_KEY is not set, so resumes cannot be scored. "
            "Add it to your .env file."
        )
    return genai.Client(api_key=settings.gemini_api_key)


def match_candidate(
    resume_text: str,
    job_description: str,
    *,
    client: genai.Client | None = None,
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
        response = client.models.generate_content(
            model=MODEL,
            contents=USER_PROMPT_TEMPLATE.format(
                job_description=job_description.strip(),
                resume_text=resume_text.strip(),
            ),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                # Belt and braces alongside the prompt: the API itself refuses
                # to emit anything but JSON, so fences cannot come back.
                response_mime_type="application/json",
                temperature=TEMPERATURE,
                max_output_tokens=MAX_OUTPUT_TOKENS,
            ),
        )
    except errors.APIError as exc:
        raise MatchRequestError(
            f"The scoring request failed with status {exc.code}: {exc.message}"
        ) from exc
    except httpx.RequestError as exc:
        raise MatchRequestError(f"Could not reach the scoring service: {exc}") from exc

    return _parse_response(response)


def _parse_response(response: Any) -> dict[str, Any]:
    _check_prompt_was_accepted(response)
    _check_finish_reason(response)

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


def _check_prompt_was_accepted(response: Any) -> None:
    """A blocked prompt comes back with feedback and no usable candidate."""
    feedback = getattr(response, "prompt_feedback", None)
    block_reason = getattr(feedback, "block_reason", None) if feedback else None
    if block_reason:
        raise MatchResponseError(
            f"The prompt was blocked before scoring ({_name_of(block_reason)})"
        )


def _check_finish_reason(response: Any) -> None:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        raise MatchResponseError("The model returned no candidates")

    reason = _name_of(getattr(candidates[0], "finish_reason", None))
    if reason in DECLINED_REASONS:
        raise MatchResponseError(
            f"The model declined to score this resume ({reason})"
        )
    if reason == "MAX_TOKENS":
        raise MatchResponseError(
            "The response was cut off before the JSON was complete; "
            "raise MAX_OUTPUT_TOKENS and try again"
        )


def _response_text(response: Any) -> str:
    """Join the text parts, skipping any the model marked as its thinking."""
    candidate = response.candidates[0]
    content = getattr(candidate, "content", None)
    parts = getattr(content, "parts", None) or []

    return "".join(
        part.text
        for part in parts
        if getattr(part, "thought", None) is not True and getattr(part, "text", None)
    ).strip()


def _name_of(value: Any) -> str:
    """Enum members render as 'FinishReason.STOP', so take the bare name."""
    return getattr(value, "name", None) or str(value or "")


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
