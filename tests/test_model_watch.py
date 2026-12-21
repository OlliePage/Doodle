"""Knowing when a model is going, that one has gone, and what went wrong."""

from __future__ import annotations

import json
from datetime import date
from io import BytesIO
from urllib.error import HTTPError

import pytest

from colouring_factory import generators, model_watch
from colouring_factory.generators import GeneratorError
from colouring_factory.providers import PROVIDERS

OPENAI = PROVIDERS["openai"]
TODAY = date(2026, 12, 21)
LISTING = {
    "gpt-image-2": {"ends": "2027-02-10", "created": 100},
    "gpt-image-2.5-flare": {"ends": None, "created": 200},
    "gpt-image-2.6-flare": {"ends": None, "created": 300},
    "gpt-image-2.6-sunburst": {"ends": None, "created": 301},
    "gpt-image-2.6-sunburst-2026-10-28": {"ends": None, "created": 302},
    OPENAI.text_model: {"ends": None, "created": 250},
    OPENAI.text_backups[0]: {"ends": None, "created": 240},
}


@pytest.fixture
def listed(monkeypatch):
    """What OpenAI's model list says; tests change it. Counts the asking."""

    state = {"models": dict(LISTING), "asked": 0}

    def fetch(api_key, *, timeout):
        state["asked"] += 1
        if isinstance(state["models"], Exception):
            raise state["models"]
        return state["models"]

    monkeypatch.setattr(model_watch, "model_end_dates", fetch)
    return state


class _Gone(Exception):
    status_code = 404

    def __str__(self) -> str:
        return "The model `x` has been deprecated. code: model_not_found"


def test_the_end_date_is_known_and_counted_down(listed) -> None:
    model_watch.refresh("openai", "k", today=TODAY)
    standing = model_watch.standing("openai", "gpt-image-2", today=TODAY)
    assert standing.ends == date(2027, 2, 10)
    assert standing.days_left == 51
    assert not standing.gone


def test_a_model_past_its_date_or_off_the_list_has_gone(listed) -> None:
    model_watch.refresh("openai", "k", today=TODAY)
    # The date alone is enough: the list may be weeks old when Doodle is opened.
    later = date(2027, 2, 11)
    assert model_watch.standing("openai", "gpt-image-2", today=later).gone
    assert not model_watch.standing(
        "openai", "gpt-image-2", today=date(2027, 2, 10)
    ).gone
    assert model_watch.standing("openai", "gpt-image-1.5", today=TODAY).gone


def test_nothing_is_said_about_a_model_before_the_first_check() -> None:
    standing = model_watch.standing("openai", "gpt-image-2", today=TODAY)
    assert standing.ends is None and not standing.gone


def test_openai_is_asked_once_a_day(listed) -> None:
    for _ in range(3):
        model_watch.refresh("openai", "k", today=TODAY)
    assert listed["asked"] == 1
    model_watch.refresh("openai", "k", today=date(2026, 12, 22))
    assert listed["asked"] == 2


def test_a_failed_check_keeps_the_last_answer(listed) -> None:
    model_watch.refresh("openai", "k", today=TODAY)
    listed["models"] = GeneratorError("offline", code="network")
    model_watch.refresh("openai", "k", today=date(2026, 12, 22))
    assert model_watch.checked_on("openai") == TODAY
    assert model_watch.standing("openai", "gpt-image-2", today=TODAY).days_left == 51


def test_an_empty_list_is_not_read_as_every_model_gone(listed) -> None:
    listed["models"] = {}
    model_watch.refresh("openai", "k", today=TODAY)
    assert not model_watch.standing("openai", "gpt-image-2", today=TODAY).gone


def test_providers_that_publish_no_dates_are_not_asked(listed) -> None:
    model_watch.refresh("google", "k", today=TODAY)
    model_watch.refresh("openai", "", today=TODAY)
    assert listed["asked"] == 0


def test_the_two_newest_lasting_drawing_models_are_offered(listed) -> None:
    model_watch.refresh("openai", "k", today=TODAY)
    assert model_watch.replacements("openai", "gpt-image-2", today=TODAY) == [
        "gpt-image-2.6-sunburst",
        "gpt-image-2.6-flare",
    ]


def test_a_withdrawn_text_model_is_replaced_by_its_backup() -> None:
    tried: list[str] = []

    def call(model: str) -> str:
        tried.append(model)
        if model == OPENAI.text_model:
            raise _Gone()
        return "answer"

    assert model_watch.ask_text(OPENAI, call) == "answer"
    assert tried == [OPENAI.text_model, OPENAI.text_backups[0]]
    # Remembered, so the dead one is not tried before every later question.
    assert model_watch.ask_text(OPENAI, call) == "answer"
    assert tried[2:] == [OPENAI.text_backups[0]]
    assert model_watch.text_model_in_use(OPENAI) == OPENAI.text_backups[0]


def test_the_backup_is_only_for_a_model_that_has_gone() -> None:
    tried: list[str] = []

    def call(model: str) -> str:
        tried.append(model)
        raise RuntimeError("rate limit")

    with pytest.raises(RuntimeError):
        model_watch.ask_text(OPENAI, call)
    assert tried == [OPENAI.text_model]


def test_every_text_model_gone_is_said_plainly() -> None:
    def call(model: str) -> str:
        raise _Gone()

    with pytest.raises(GeneratorError) as caught:
        model_watch.ask_text(OPENAI, call)
    assert caught.value.code == "model_gone"


def test_a_model_back_on_the_list_is_used_again(listed) -> None:
    def gone_once(model: str) -> str:
        if model == OPENAI.text_model:
            raise _Gone()
        return "answer"

    model_watch.ask_text(OPENAI, gone_once)
    model_watch.refresh("openai", "k", today=TODAY)
    assert model_watch.text_model_in_use(OPENAI) == OPENAI.text_model


@pytest.mark.parametrize(
    ("error", "words"),
    [
        (_Gone(), "withdrawn"),
        (GeneratorError("x", code="billing"), "credit"),
        (TimeoutError("timed out"), "could not reach OpenAI"),
        (ValueError("bad JSON"), "could not use"),
    ],
)
def test_a_problem_is_kept_with_a_reason_a_parent_can_read(error, words) -> None:
    model_watch.record_problem("title", "The title is a plain one.", error, "openai")
    (problem,) = model_watch.problems()
    assert problem["what"] == "The title is a plain one."
    assert words in problem["why"]


def _refused(status: int, body: str) -> HTTPError:
    # How Google's refusals arrive: the words are in the body, not the error.
    return HTTPError("https://x", status, "Refused", {}, BytesIO(body.encode()))


@pytest.mark.parametrize(
    ("status", "body", "words"),
    [
        (400, "API key not valid. Please pass a valid key.", "did not accept the key"),
        (401, "", "did not accept the key"),
        (403, "", "not allowed"),
        (429, "", "too busy"),
        # An answer of any kind means the internet connection is working.
        (500, "Internal error", "could not use"),
    ],
)
@pytest.mark.parametrize("wrapped", [False, True])
def test_a_refusal_from_google_is_not_called_a_lost_connection(
    status, body, words, wrapped
) -> None:
    error: Exception = _refused(status, body)
    if wrapped:
        outer = GeneratorError("Could not reach Google Gemini", code="network")
        outer.__cause__ = error
        error = outer
    model_watch.record_problem("title", "w", error, "google")
    (problem,) = model_watch.problems()
    assert words in problem["why"]
    assert body in problem["detail"]


def test_a_stray_not_found_is_forgotten_once_the_model_answers() -> None:
    google = PROVIDERS["google"]
    replies: list = [_refused(404, "not found"), "answer"]

    def call(model: str) -> str:
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    with pytest.raises(GeneratorError):
        model_watch.ask_text(google, call)
    assert model_watch.standing("google", google.text_model).gone
    # Google publishes no list to put it right, so its own answer has to.
    assert model_watch.ask_text(google, call) == "answer"
    assert not model_watch.standing("google", google.text_model).gone


def test_the_reason_is_found_beneath_a_wrapped_error() -> None:
    try:
        try:
            raise TimeoutError("timed out")
        except TimeoutError as exc:
            raise GeneratorError(
                "could not describe", code="appearance_failed"
            ) from exc
    except GeneratorError as wrapped:
        model_watch.record_problem("photo", "No description.", wrapped, "openai")
    (problem,) = model_watch.problems()
    assert "could not reach OpenAI" in problem["why"]
    assert problem["detail"] == "timed out"


def test_a_provider_that_was_never_connected_is_not_a_problem() -> None:
    for code in ("missing_key", "no_text_model"):
        model_watch.record_problem("t", "w", GeneratorError("x", code=code), "openai")
    assert model_watch.problems() == []


def test_no_key_is_written_down() -> None:
    model_watch.record_problem(
        "title", "w", RuntimeError("Incorrect key sk-proj-abc_123-XYZ given"), "openai"
    )
    kept = model_watch.problems_path().read_text(encoding="utf-8")
    assert "abc_123" not in kept and "Incorrect key" in kept


def test_only_the_last_hundred_are_kept_and_since_filters_them() -> None:
    for n in range(103):
        model_watch.record_problem("t", str(n), RuntimeError("x"), "openai")
    kept = model_watch.problems()
    assert [kept[0]["what"], kept[-1]["what"], len(kept)] == ["3", "102", 100]
    assert model_watch.problems(since=kept[-1]["at"])[-1]["what"] == "102"
    assert model_watch.problems(since="9999") == []


def test_a_damaged_file_is_ignored() -> None:
    model_watch.problems_path().write_text("{not json", encoding="utf-8")
    model_watch.models_path().write_text(json.dumps([1, 2]), encoding="utf-8")
    assert model_watch.problems() == []
    assert not model_watch.standing("openai", "gpt-image-2", today=TODAY).gone
    model_watch.record_problem("t", "w", RuntimeError("x"), "openai")
    assert len(model_watch.problems()) == 1


@pytest.mark.parametrize(
    ("status", "details", "code"),
    [
        (404, "The model `gpt-image-2` does not exist", "model_gone"),
        (None, "error code: model_not_found", "model_gone"),
        # A key without permission for a model is a different fix.
        (403, "Project does not have access to model. model_not_found", "permission"),
        # A finished picture's link that has expired says nothing about a model.
        (404, "Not Found", "unknown"),
    ],
)
def test_a_withdrawn_drawing_model_has_its_own_explanation(
    status, details, code
) -> None:
    error = generators._normalise_error(
        "OpenAI", RuntimeError(""), status_code=status, details=details
    )
    assert error.code == code
