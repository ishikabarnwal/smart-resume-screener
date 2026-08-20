"""Tests for the job title/description check. No network calls are made."""

import json
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors

from backend.services.title_check import (
    TitleCheckUnavailable,
    check_title_matches_description,
)

TITLE = "Aerospace Software Engineer"
DESCRIPTION = "Flight control software in C++ for satellite guidance systems."


def part(text, thought=None):
    return SimpleNamespace(text=text, thought=thought)


def response_with(parts):
    candidate = SimpleNamespace(
        content=SimpleNamespace(parts=parts), finish_reason="STOP"
    )
    return SimpleNamespace(candidates=[candidate], prompt_feedback=None)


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


def client_returning(payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return FakeClient(response_with([part(text)]))


def run(client, title=TITLE, description=DESCRIPTION):
    return check_title_matches_description(title, description, client=client)


# --- the two cases that matter -----------------------------------------------


def test_a_matching_title_is_accepted():
    client = client_returning(
        {"matches": True, "reason": "Both describe an aerospace software role."}
    )

    verdict = run(client)

    assert verdict.matches is True
    assert verdict.reason == "Both describe an aerospace software role."


def test_a_mismatched_title_is_rejected():
    client = client_returning(
        {"matches": False, "reason": "A doctor is not an aerospace software engineer."}
    )

    verdict = run(client, title="Doctor")

    assert verdict.matches is False
    assert "doctor" in verdict.reason.lower()


# --- what gets sent ----------------------------------------------------------


def test_both_the_title_and_description_reach_the_model():
    client = client_returning({"matches": True, "reason": "Fine."})

    run(client)

    prompt = client.models.calls[0]["contents"]
    assert TITLE in prompt
    assert DESCRIPTION in prompt


def test_the_call_stays_small():
    client = client_returning({"matches": True, "reason": "Fine."})

    run(client)

    config = client.models.calls[0]["config"]
    assert config.max_output_tokens <= 256
    assert config.response_mime_type == "application/json"


# --- anything else means "no opinion" ----------------------------------------


def test_a_missing_verdict_is_unavailable():
    with pytest.raises(TitleCheckUnavailable):
        run(client_returning({"reason": "Forgot the answer."}))


def test_a_non_boolean_verdict_is_unavailable():
    with pytest.raises(TitleCheckUnavailable):
        run(client_returning({"matches": "yes", "reason": "Wrong type."}))


def test_unparseable_json_is_unavailable():
    with pytest.raises(TitleCheckUnavailable):
        run(client_returning("not json at all"))


def test_an_empty_response_is_unavailable():
    with pytest.raises(TitleCheckUnavailable):
        run(FakeClient(response_with([])))


def test_a_thinking_only_response_is_unavailable():
    with pytest.raises(TitleCheckUnavailable):
        run(FakeClient(response_with([part("deciding...", thought=True)])))


def test_an_api_error_is_unavailable():
    error = errors.APIError(503, {"message": "overloaded", "status": "UNAVAILABLE"})

    with pytest.raises(TitleCheckUnavailable):
        run(FakeClient(error=error))


def test_a_network_error_is_unavailable():
    with pytest.raises(TitleCheckUnavailable):
        run(FakeClient(error=httpx.ConnectError("no route to host")))


def test_blank_input_is_unavailable():
    client = client_returning({"matches": True, "reason": "Fine."})

    with pytest.raises(TitleCheckUnavailable):
        run(client, title="   ")

    assert client.models.calls == []


def test_a_missing_reason_defaults_to_empty():
    verdict = run(client_returning({"matches": True}))

    assert verdict.matches is True
    assert verdict.reason == ""
