"""The connection screen opens on the service Doodle was trying to use."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from colouring_factory import generators
from colouring_factory.errors import GeneratorError
from colouring_factory.storage import save_settings

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture(autouse=True)
def drawing_with_google(monkeypatch, tmp_path):
    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("COLOURING_FACTORY_DATA_DIR", raising=False)
    for variable in ("OPENAI_API_KEY", "GEMINI_API_KEY", "RECRAFT_API_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    save_settings({"image_provider": "google"})


def _draw_from_the_homepage() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.text_input(key="home_prompt").set_value("a bear flying a kite")
    next(button for button in at.button if button.label == "Draw it").click().run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state["screen"] == "connect"
    return at


def _service_shown(at: AppTest) -> str:
    return next(r for r in at.radio if r.label == "Choose a provider").value


def test_with_no_key_it_opens_on_the_chosen_service() -> None:
    assert _service_shown(_draw_from_the_homepage()) == "Google Gemini"


def test_a_refused_key_is_explained_on_the_service_that_refused_it(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test")

    def refuse(**_kwargs):
        raise GeneratorError(
            "Google Gemini needs credits.", provider="Google Gemini", code="billing"
        )

    monkeypatch.setattr(generators, "generate_with_provider", refuse)

    at = _draw_from_the_homepage()

    assert _service_shown(at) == "Google Gemini"
    assert "Google Gemini needs credits." in [error.value for error in at.error]
