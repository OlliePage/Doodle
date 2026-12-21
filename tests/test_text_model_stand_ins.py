"""A withdrawn text model must not quietly stop Doodle reading photographs.

OpenAI switched gpt-5-mini off, and from then on every saved person was drawn
with no close-up of their face and no description, with nothing on screen.
"""

from __future__ import annotations

import pytest

from colouring_factory import appearance
from colouring_factory.generators import GeneratorError, ask_text_model
from colouring_factory.providers import PROVIDERS, get_provider


class _Gone(Exception):
    status_code = 404


def test_a_withdrawn_model_hands_over_to_its_stand_in(monkeypatch) -> None:
    asked: list[str] = []

    def fake(model, api_key, photos, instruction):
        asked.append(model)
        if len(asked) == 1:
            raise _Gone("The model has been deprecated")
        return "Brown eyes."

    monkeypatch.setattr(appearance, "_openai_vision_text", fake)

    said = appearance.describe_appearance(b"photo", provider_id="openai", api_key="sk")

    spec = get_provider("openai")
    assert said == "Brown eyes."
    assert asked == [spec.text_model, spec.spare_text_models[0]]


def test_any_other_failure_is_not_retried_on_another_model() -> None:
    asked: list[str] = []

    def refuse(model: str) -> str:
        asked.append(model)
        raise ConnectionError("no network")

    with pytest.raises(ConnectionError):
        ask_text_model(PROVIDERS["openai"], refuse)
    assert len(asked) == 1


def test_every_model_withdrawn_is_said_plainly() -> None:
    def gone(model: str) -> str:
        raise _Gone("deprecated")

    with pytest.raises(GeneratorError) as refused:
        ask_text_model(PROVIDERS["openai"], gone)
    assert refused.value.code == "no_text_model"
