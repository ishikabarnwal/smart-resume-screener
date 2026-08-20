"""Parsing tests for the matching service. No network calls are made."""

import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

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


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def thinking_block():
    return SimpleNamespace(type="thinking", thinking="considering the resume")


class FakeMessages:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._response


class FakeClient:
    """Stands in for anthropic.Anthropic with the surface the service uses."""

    def __init__(self, response=None, error=None):
        self.messages = FakeMessages(response=response, error=error)


def client_returning(text, stop_reason="end_turn", blocks=None):
    content = blocks if blocks is not None else [text_block(text)]
    return FakeClient(SimpleNamespace(content=content, stop_reason=stop_reason))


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


def test_ignores_thinking_blocks():
    blocks = [thinking_block(), text_block(json.dumps(VALID_PAYLOAD))]

    result = run(client_returning(None, blocks=blocks))

    assert result["match_score"] == 8


def test_joins_text_split_across_blocks():
    raw = json.dumps(VALID_PAYLOAD)
    blocks = [text_block(raw[:20]), text_block(raw[20:])]

    assert run(client_returning(None, blocks=blocks)) == VALID_PAYLOAD


def test_unwraps_a_fenced_response():
    fenced = "```json\n" + json.dumps(VALID_PAYLOAD) + "\n```"

    assert run(client_returning(fenced)) == VALID_PAYLOAD


# --- what gets sent ----------------------------------------------------------


def test_the_request_carries_the_resume_and_the_job_description():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    match_candidate("RESUME BODY", "JOB BODY", client=client)

    sent = client.messages.calls[0]
    prompt = sent["messages"][0]["content"]
    assert "RESUME BODY" in prompt
    assert "JOB BODY" in prompt
    assert sent["system"] == llm_matcher.SYSTEM_PROMPT
    assert sent["model"] == llm_matcher.MODEL


def test_only_one_call_is_made():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    match_candidate("resume", "job", client=client)

    assert len(client.messages.calls) == 1


def test_empty_resume_is_rejected_before_any_call():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    with pytest.raises(MatchConfigurationError, match="empty resume"):
        match_candidate("   ", "Python.", client=client)

    assert client.messages.calls == []


def test_empty_job_description_is_rejected_before_any_call():
    client = client_returning(json.dumps(VALID_PAYLOAD))

    with pytest.raises(MatchConfigurationError, match="empty job description"):
        match_candidate("A resume.", "  ", client=client)

    assert client.messages.calls == []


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


def test_a_refusal_raises():
    client = client_returning(json.dumps(VALID_PAYLOAD), stop_reason="refusal")

    with pytest.raises(MatchResponseError, match="declined"):
        run(client)


def test_a_truncated_turn_raises():
    client = client_returning(json.dumps(VALID_PAYLOAD), stop_reason="max_tokens")

    with pytest.raises(MatchResponseError, match="cut off"):
        run(client)


# --- transport failures ------------------------------------------------------


def test_an_api_status_error_is_wrapped():
    error = anthropic.RateLimitError(
        "rate limited",
        response=httpx.Response(
            429, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        ),
        body=None,
    )

    with pytest.raises(MatchRequestError, match="429"):
        run(FakeClient(error=error))


def test_a_connection_error_is_wrapped():
    error = anthropic.APIConnectionError(
        request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    )

    with pytest.raises(MatchRequestError, match="Could not reach"):
        run(FakeClient(error=error))


# --- client construction -----------------------------------------------------


def test_a_missing_api_key_raises_a_clear_error(monkeypatch):
    from backend.config import Settings

    monkeypatch.setattr(
        llm_matcher, "get_settings", lambda: Settings(anthropic_api_key=None)
    )

    with pytest.raises(MatchConfigurationError, match="ANTHROPIC_API_KEY is not set"):
        llm_matcher.build_client()
