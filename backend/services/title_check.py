"""Check that a job title plausibly names the role its description describes.

This is a deliberately cheap counterpart to the scoring service: one short
prompt, a small token budget, and a yes/no answer with a one-line reason. It
reuses the Gemini client that llm_matcher already builds.
"""

import json
from dataclasses import dataclass
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from backend.services.llm_matcher import MODEL, build_client

MAX_OUTPUT_TOKENS = 256
TEMPERATURE = 0.0

SYSTEM_PROMPT = """\
You check whether a job title names the same role as the job description it \
was posted with.

Return ONLY a single JSON object with exactly these two keys:

"matches": boolean. true if the title is a plausible name for the role the
  description actually describes, false only if the two clearly describe
  different professions or domains.

"reason": string, one short sentence of at most 20 words explaining the answer.

Be permissive. A title is often shorter, vaguer, more senior or more junior
than the description, and all of that still counts as a match. Answer false
only when the title names a plainly different profession or field than the
description does, such as the title "Doctor" over a description of an
aerospace software engineering role."""

USER_PROMPT_TEMPLATE = """\
<job_title>
{title}
</job_title>

<job_description>
{description}
</job_description>

Does the title match the description? Return the JSON object."""


@dataclass(frozen=True)
class TitleVerdict:
    """The model's answer: whether the pair matches, and why."""

    matches: bool
    reason: str


class TitleCheckError(Exception):
    """Base class for every failure in the title check."""


class TitleCheckUnavailable(TitleCheckError):
    """The check could not be run: unconfigured, unreachable, or unparseable.

    Callers are expected to treat this as "no opinion" rather than a rejection.
    """


def check_title_matches_description(
    title: str,
    description: str,
    *,
    client: genai.Client | None = None,
) -> TitleVerdict:
    """Ask the model whether `title` fits `description`.

    Raises TitleCheckUnavailable if no usable answer came back, so that the
    caller can decide what an absent answer should mean.
    """
    if not title.strip() or not description.strip():
        raise TitleCheckUnavailable("Both a title and a description are needed")

    try:
        client = client or build_client()
    except Exception as exc:  # MatchConfigurationError, missing API key
        raise TitleCheckUnavailable(str(exc)) from exc

    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=USER_PROMPT_TEMPLATE.format(
                title=title.strip(), description=description.strip()
            ),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                temperature=TEMPERATURE,
                max_output_tokens=MAX_OUTPUT_TOKENS,
            ),
        )
    except errors.APIError as exc:
        raise TitleCheckUnavailable(
            f"The title check failed with status {exc.code}: {exc.message}"
        ) from exc
    except httpx.RequestError as exc:
        raise TitleCheckUnavailable(
            f"Could not reach the title check service: {exc}"
        ) from exc

    return _parse_response(response)


def _parse_response(response: Any) -> TitleVerdict:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        raise TitleCheckUnavailable("The model returned no candidates")

    content = getattr(candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    text = "".join(
        part.text
        for part in parts
        if getattr(part, "thought", None) is not True and getattr(part, "text", None)
    ).strip()

    if not text:
        raise TitleCheckUnavailable("The model returned an empty response")

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TitleCheckUnavailable(
            f"Expected a JSON object but could not parse the response ({exc.msg})"
        ) from exc

    if not isinstance(payload, dict):
        raise TitleCheckUnavailable(
            f"Expected a JSON object, got {type(payload).__name__}"
        )

    matches = payload.get("matches")
    if not isinstance(matches, bool):
        raise TitleCheckUnavailable(
            f"matches should be a boolean, got {type(matches).__name__}"
        )

    reason = payload.get("reason", "")
    return TitleVerdict(matches=matches, reason=reason if isinstance(reason, str) else "")
