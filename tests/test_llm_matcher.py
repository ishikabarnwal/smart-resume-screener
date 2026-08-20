"""Parsing tests for the matching service. No network calls are made."""

import json
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors

from backend.services import llm_matcher
from backend.services.llm_matcher import (
    MatchConfigurationError,
    MatchRequestError,
    MatchResponseError,
    match_candidate,
)

VALID_PAYLOAD = {
    "extracted_skills": ["Python", "FastAPI", "PostgreSQL"],
    "extracted_experience": [
        {
            "company": "Meridian Labs",
            "title": "Senior Backend Engineer",
            "duration": "2022 - Present",
            "summary": "Built REST APIs serving 40,000 requests per minute.",
        }
    ],
    "extracted_education": [
        {
            "degree": "B.E. Computer Science",
            "institution": "PSG College of Technology",
            "year": "2018",
        }
    ],
    "match_score": 8,
    "justification": "Strong Python and API background. No Kubernetes exposure.",
}


def part(text, thought=None):
    return SimpleNamespace(text=text, thought=thought)


def response_with(parts, finish_reason="STOP", block_reason=None):
    """Mirrors the shape of a real GenerateContentResponse."""
    feedback = SimpleNamespace(block_reason=block_reason) if block_reason else None
    candidate = SimpleNamespace(
        content=SimpleNamespace(parts=parts), finish_reason=finish_reason
    )
    return SimpleNamespace(candidates=[candidate], prompt_feedback=feedback)


class FakeModels:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._response


class FakeClient:
    """Stands in for genai.Client with the surface the service uses."""

    def __init__(self, response=None, error=None):
        self.models = FakeModels(response=response, error=error)


def client_returning(text, finish_reason="STOP", parts=None, block_reason=None):
    blocks = parts if parts is not None else [part(text)]
    return FakeClient(
        response_with(blocks, finish_reason=finish_reason, block_reason=block_reason)
    )


def run(client):
    return match_candidate(
        "Priya Nandakumar\nBackend Engineer", "Python and SQL.", client=client
    )


# --- the happy path ----------------------------------------------------------


def test_parses_a_valid_json_response():
    result = run(client_returning(json.dumps(VALID_PAYLOAD)))

    assert result == VALID_PAYLOAD


def test_returns_only_the_five_contract_fields():
    noisy = {**VALID_PAYLOAD, "confidence": 0.9, "notes": "ignore me"}

    result = run(client_returning(json.dumps(noisy)))

    assert set(result) == {
        "extracted_skills",
        "extracted_experience",
        "extracted_education",
        "match_score",
        "justification",
    }


def test_accepts_the_lowest_and_highest_scores():
    for score in (1, 10):
        payload = {**VALID_PAYLOAD, "match_score": score}
        assert run(client_returning(json.dumps(payload)))["match_score"] == score


def test_accepts_empty_extraction_lists():
    payload = {
        **VALID_PAYLOAD,
        "extracted_skills": [],
        "extracted_experience": [],
        "extracted_education": [],
    }

    result = run(client_returning(json.dumps(payload)))

    assert result["extracted_skills"] == []


def test_ignores_thought_parts():
    parts = [
        part("the candidate looks strong", thought=True),
        part(json.dumps(VALID_PAYLOAD)),
    ]

    result = run(client_returning(None, parts=parts))

    assert result["match_score"] == 8


def test_joins_text_split_across_parts():
    raw = json.dumps(VALID_PAYLOAD)
    parts = [part(raw[:20]), part(raw[20:])]

    assert run(client_returning(None, parts=parts)) == VALID_PAYLOAD


def test_unwraps_a_fenced_response():
    fenced = "```json\n" + json.dumps(VALID_PAYLOAD) + "\n```"

    assert run(client_returning(fenced)) == VALID_PAYLOAD


# --- what gets sent ----------------------------------------------------------


def test_the_request_carries_the_resume_and_the_job_description():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    match_candidate("RESUME BODY", "JOB BODY", client=client)

    sent = client.models.calls[0]
    assert "RESUME BODY" in sent["contents"]
    assert "JOB BODY" in sent["contents"]
    assert sent["config"].system_instruction == llm_matcher.SYSTEM_PROMPT
    assert sent["model"] == llm_matcher.MODEL


def test_the_request_asks_for_json_output():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    match_candidate("resume", "job", client=client)

    assert client.models.calls[0]["config"].response_mime_type == "application/json"


def test_only_one_call_is_made():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    match_candidate("resume", "job", client=client)

    assert len(client.models.calls) == 1


def test_empty_resume_is_rejected_before_any_call():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    with pytest.raises(MatchConfigurationError, match="empty resume"):
        match_candidate("   ", "Python.", client=client)

    assert client.models.calls == []


def test_empty_job_description_is_rejected_before_any_call():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    with pytest.raises(MatchConfigurationError, match="empty job description"):
        match_candidate("A resume.", "  ", client=client)

    assert client.models.calls == []


# --- malformed responses -----------------------------------------------------


def test_non_json_response_raises():
    with pytest.raises(MatchResponseError, match="could not parse"):
        run(client_returning("Here is my assessment: the candidate looks good."))


def test_truncated_json_raises():
    with pytest.raises(MatchResponseError, match="could not parse"):
        run(client_returning('{"extracted_skills": ["Python"'))


def test_the_error_quotes_the_start_of_the_response():
    with pytest.raises(MatchResponseError, match="Sorry, I cannot"):
        run(client_returning("Sorry, I cannot help with that request."))


def test_a_json_array_is_rejected():
    with pytest.raises(MatchResponseError, match="got list"):
        run(client_returning('["Python", "SQL"]'))


def test_missing_fields_are_named_in_the_error():
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "justification"}

    with pytest.raises(
        MatchResponseError, match="missing required field.*justification"
    ):
        run(client_returning(json.dumps(payload)))


def test_a_non_list_skills_field_raises():
    payload = {**VALID_PAYLOAD, "extracted_skills": "Python, SQL"}

    with pytest.raises(MatchResponseError, match="extracted_skills should be a list"):
        run(client_returning(json.dumps(payload)))


def test_a_score_outside_the_range_raises():
    for score in (0, 11, -3):
        payload = {**VALID_PAYLOAD, "match_score": score}
        with pytest.raises(MatchResponseError, match="between 1 and 10"):
            run(client_returning(json.dumps(payload)))


def test_a_non_integer_score_raises():
    payload = {**VALID_PAYLOAD, "match_score": "8"}

    with pytest.raises(MatchResponseError, match="match_score should be an integer"):
        run(client_returning(json.dumps(payload)))


def test_a_boolean_score_raises():
    payload = {**VALID_PAYLOAD, "match_score": True}

    with pytest.raises(MatchResponseError, match="match_score should be an integer"):
        run(client_returning(json.dumps(payload)))


def test_a_non_string_justification_raises():
    payload = {**VALID_PAYLOAD, "justification": ["good", "fit"]}

    with pytest.raises(MatchResponseError, match="justification should be a string"):
        run(client_returning(json.dumps(payload)))


def test_an_empty_response_raises():
    with pytest.raises(MatchResponseError, match="empty response"):
        run(client_returning(""))


def test_a_response_with_no_candidates_raises():
    client = FakeClient(SimpleNamespace(candidates=[], prompt_feedback=None))

    with pytest.raises(MatchResponseError, match="no candidates"):
        run(client)


# --- withheld answers --------------------------------------------------------


def test_a_safety_stop_raises():
    client = client_returning(json.dumps(VALID_PAYLOAD), finish_reason="SAFETY")

    with pytest.raises(MatchResponseError, match="declined"):
        run(client)


def test_other_declining_finish_reasons_raise():
    for reason in ("PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
        client = client_returning(json.dumps(VALID_PAYLOAD), finish_reason=reason)
        with pytest.raises(MatchResponseError, match="declined"):
            run(client)


def test_a_truncated_turn_raises():
    client = client_returning(json.dumps(VALID_PAYLOAD), finish_reason="MAX_TOKENS")

    with pytest.raises(MatchResponseError, match="cut off"):
        run(client)


def test_a_blocked_prompt_raises():
    client = client_returning(
        json.dumps(VALID_PAYLOAD), finish_reason="SAFETY", block_reason="SAFETY"
    )

    with pytest.raises(MatchResponseError, match="blocked before scoring"):
        run(client)


def test_an_enum_finish_reason_is_read_by_name():
    """Real responses carry a FinishReason enum, not a bare string."""
    enum_like = SimpleNamespace(name="MAX_TOKENS")
    client = client_returning(json.dumps(VALID_PAYLOAD), finish_reason=enum_like)

    with pytest.raises(MatchResponseError, match="cut off"):
        run(client)


# --- transport failures ------------------------------------------------------


def test_an_api_error_is_wrapped():
    error = errors.ClientError(
        429,
        {"error": {"code": 429, "message": "rate limited", "status": "RESOURCE_EXHAUSTED"}},
    )

    with pytest.raises(MatchRequestError, match="429"):
        run(FakeClient(error=error))


def test_a_server_error_is_wrapped():
    error = errors.ServerError(
        503,
        {"error": {"code": 503, "message": "model overloaded", "status": "UNAVAILABLE"}},
    )

    with pytest.raises(MatchRequestError, match="model overloaded"):
        run(FakeClient(error=error))


def test_a_connection_error_is_wrapped():
    error = httpx.ConnectError("connection refused")

    with pytest.raises(MatchRequestError, match="Could not reach"):
        run(FakeClient(error=error))


# --- client construction -----------------------------------------------------


def test_a_missing_api_key_raises_a_clear_error(monkeypatch):
    from backend.config import Settings

    monkeypatch.setattr(
        llm_matcher, "get_settings", lambda: Settings(gemini_api_key=None)
    )

    with pytest.raises(MatchConfigurationError, match="GEMINI_API_KEY is not set"):
        llm_matcher.build_client()
