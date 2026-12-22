"""The homepage's word about a model that is going, and the screens' about faults."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from colouring_factory import (
    appearance,
    generators,
    model_watch,
    variations,
    wordsearch_words,
)
from colouring_factory.generators import GeneratorError
from colouring_factory.models import GeneratedArtwork
from colouring_factory.providers import PROVIDERS
from colouring_factory.storage import load_settings, save_settings

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")
PICTURE = (ROOT / "assets" / "demo_dinosaur.png").read_bytes()
OPENAI = PROVIDERS["openai"]
SOON = date.today() + timedelta(days=51)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("COLOURING_FACTORY_DATA_DIR", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    for variable in ("GEMINI_API_KEY", "RECRAFT_API_TOKEN"):
        monkeypatch.delenv(variable, raising=False)


def _listing(monkeypatch, **changes) -> None:
    models = {
        "gpt-image-2": {"ends": None, "created": 1},
        "gpt-image-7-new": {"ends": None, "created": 9},
        "gpt-image-7-fast": {"ends": None, "created": 8},
        OPENAI.text_model: {"ends": None, "created": 5},
        OPENAI.text_backups[0]: {"ends": None, "created": 4},
    }
    for name, value in changes.items():
        name = {"image": "gpt-image-2", "text": OPENAI.text_model}[name]
        if value is None:
            del models[name]
        else:
            models[name]["ends"] = value.isoformat()
    monkeypatch.setattr(model_watch, "model_end_dates", lambda key, *, timeout: models)


def _home() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception
    return at


def _said(at: AppTest) -> str:
    return " ".join(str(w.value) for w in [*at.warning, *at.info, *at.error])


def test_a_drawing_model_with_an_end_date_is_announced_and_replaced(
    monkeypatch,
) -> None:
    _listing(monkeypatch, image=SOON)
    at = _home()
    said = _said(at)
    assert "gpt-image-2" in said and "51 days" in said
    assert f"{SOON.day} {SOON:%B %Y}" in said

    at.button(key="model_switch_gpt-image-7-new").click().run()
    assert not at.exception
    # Used for the next drawing, shown in the picker, and nothing left to say.
    assert load_settings()["openai_model"] == "gpt-image-7-new"
    assert at.selectbox(key="home_model_openai").value == "gpt-image-7-new"
    assert "gpt-image-2" not in _said(at)


def test_a_drawing_model_already_gone_says_doodle_cannot_draw(monkeypatch) -> None:
    _listing(monkeypatch, image=None)
    at = _home()
    assert "cannot draw" in _said(at)
    assert at.button(key="model_switch_gpt-image-7-new")


def test_models_with_no_end_date_are_not_mentioned(monkeypatch) -> None:
    _listing(monkeypatch)
    at = _home()
    assert _said(at) == ""


def test_the_homepage_opens_when_the_check_fails(monkeypatch) -> None:
    def offline(key, *, timeout):
        raise GeneratorError("offline", code="network")

    monkeypatch.setattr(model_watch, "model_end_dates", offline)
    assert _said(_home()) == ""


def test_a_text_model_swapped_for_its_backup_is_said_until_dismissed(
    monkeypatch,
) -> None:
    _listing(monkeypatch, text=None)
    at = _home()
    said = _said(at)
    assert OPENAI.text_model in said and OPENAI.text_backups[0] in said
    at.button(key="model_text_noted").click().run()
    assert not at.exception
    assert _said(at) == ""
    assert _said(_home()) == ""


def test_a_plain_title_says_why_on_the_sheet_and_in_studio(monkeypatch) -> None:
    _listing(monkeypatch)

    def broken(model, key, instruction):
        raise TimeoutError("timed out")

    monkeypatch.setattr(wordsearch_words, "_openai_text", broken)
    settings = load_settings()
    settings |= {"home_mode": "Word search", "wordsearch_pictures": False}
    save_settings(settings)
    at = _home()
    at.text_input(key="home_prompt").set_value("cat, dog, hen").run()
    next(b for b in at.button if b.label == "Make the word search").click().run()
    assert at.session_state["screen"] == "wordsearch_result"
    assert "plain" in _said(at) and "could not reach OpenAI" in _said(at)

    at.button(key="top_new_wordsearch").click().run()
    assert _said(at) == ""
    at.session_state["screen"] = "studio"
    at.run()
    assert not at.exception
    shown = " ".join(str(m.value) for m in at.sidebar.markdown)
    assert "plain" in shown and "could not reach OpenAI" in shown


def test_drawings_planned_without_the_text_model_say_so(monkeypatch) -> None:
    _listing(monkeypatch)

    def broken(model, key, instruction):
        raise TimeoutError("timed out")

    monkeypatch.setattr(variations, "_openai_text", broken)
    monkeypatch.setattr(
        generators,
        "generate_with_openai",
        lambda **kw: [GeneratedArtwork(PICTURE, kw["prompts"][0], "OpenAI", "m")],
    )
    settings = load_settings()
    settings |= {"quick_alternatives": 2, "quick_pair_grown_up": False}
    save_settings(settings)
    at = _home()
    at.text_input(key="home_prompt").set_value("a cat on a bicycle").run()
    at.session_state["screen"] = "generate"
    at.session_state["generation_idea"] = "a cat on a bicycle"
    at.session_state["quick_mode"] = "ai"
    for _ in range(6):
        at.run()
        if at.session_state["screen"] == "result":
            break
    assert at.session_state["screen"] == "result"
    assert "more alike" in _said(at)


def test_studio_says_so_as_soon_as_the_drawings_arrive(monkeypatch) -> None:
    def broken(model, key, instruction):
        raise TimeoutError("timed out")

    monkeypatch.setattr(variations, "_openai_text", broken)
    monkeypatch.setattr(
        generators,
        "generate_with_provider",
        lambda **kw: [GeneratedArtwork(PICTURE, "p", "OpenAI", "m")],
    )
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["screen"] = "studio"
    at.run()
    at.text_area(key="generation_idea").set_value("A bear flying a kite")
    next(b for b in at.button if b.label == "Draw it").click().run()
    assert not at.exception
    assert "more alike" in _said(at)


def test_a_photo_that_cannot_be_read_says_so_straight_away(monkeypatch) -> None:
    def broken(model, key, photos, instruction):
        raise TimeoutError("timed out")

    monkeypatch.setattr(appearance, "_openai_vision_text", broken)
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["screen"] = "characters"
    at.run()
    at.get("file_uploader")[0].set_value(("ida.png", PICTURE, "image/png")).run()
    assert not at.exception
    said = _said(at)
    assert said.count("description is blank") == 1
    assert said.count("No close-up") == 1


def test_drawing_with_a_withdrawn_model_leads_to_the_model_choice(monkeypatch) -> None:
    """The key works, so the screen that asks for a new one is no help."""

    _listing(monkeypatch, image=None)

    def gone(**kwargs):
        raise GeneratorError("no longer offered", provider="OpenAI", code="model_gone")

    monkeypatch.setattr(generators, "generate_with_provider", gone)
    at = _home()
    at.text_input(key="home_prompt").set_value("a rocket").run()
    next(b for b in at.button if b.label == "Draw it").click().run()
    assert not at.exception
    assert at.session_state["screen"] == "home"
    assert at.text_input(key="home_prompt").value == "a rocket"
    shown = _said(at) + " ".join(str(m.value) for m in at.markdown)
    assert "drawing model has been withdrawn" in shown
    assert at.button(key="model_switch_gpt-image-7-new")


def test_changing_provider_still_checks_the_new_one(monkeypatch) -> None:
    _listing(monkeypatch, image=SOON)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    save_settings({"image_provider": "google"})
    at = _home()
    assert "51 days" not in _said(at)
    save_settings({"image_provider": "openai"})
    at.run()
    assert "51 days" in _said(at)
