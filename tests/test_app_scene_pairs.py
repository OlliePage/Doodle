"""Several scenes, each with its own grown-up version.

Ollie, 21 December 2026: with 3 pictures and "Also draw one for me" both on,
the stable scene came back as one scene and one grown-up copy. He wanted three
scenes with a grown-up version of each, and a screen that makes that plain.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from streamlit.testing.v1 import AppTest

from colouring_factory import generators, variations
from colouring_factory.characters import save_character
from colouring_factory.generators import GeneratorError
from colouring_factory.models import GeneratedArtwork
from colouring_factory.storage import load_doodle, save_settings

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _sheet(number: int) -> bytes:
    """A small line drawing unlike every other number's."""

    image = Image.new("L", (200, 300), 255)
    ImageDraw.Draw(image).rectangle(
        (20, 20, 60 + 12 * number, 90 + 20 * number), outline=0, width=6
    )
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def drawn(monkeypatch, tmp_path):
    """Every request made, in order; `stop_after` and `fail_at` end a batch."""

    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("COLOURING_FACTORY_DATA_DIR", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    for variable in ("GEMINI_API_KEY", "RECRAFT_API_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    record = {"calls": [], "stop_after": 0, "fail_at": 0, "tries": 0}

    def draw(prompt, references) -> GeneratedArtwork:
        record["tries"] += 1
        number = record["tries"]
        if number == record["fail_at"]:
            raise GeneratorError("busy", provider="OpenAI", code="rate_limit")
        record["calls"].append({"prompt": prompt, "references": references})
        if number == record["stop_after"]:
            import streamlit as st

            st.session_state["generation_stop_requested"] = True
        return GeneratedArtwork(_sheet(number), prompt, "OpenAI", "m")

    monkeypatch.setattr(
        generators,
        "generate_with_provider",
        lambda **kw: [draw(kw["prompts"][0], ())],
    )
    monkeypatch.setattr(
        generators,
        "refine_with_provider",
        lambda **kw: draw(kw["prompt"], kw["reference_images"]),
    )
    monkeypatch.setattr(
        variations,
        "build_variation_briefs",
        lambda idea, count, **kw: [f"stable scene {n + 1}" for n in range(count)],
    )
    return record


def _draw(scenes: int = 3) -> AppTest:
    save_settings(
        {
            "quick_alternatives": scenes,
            "quick_age_profile": "6-9 years",
            "quick_pair_grown_up": True,
        }
    )
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.text_input(key="home_prompt").set_value("the first Christmas").run()
    next(b for b in at.button if b.label == "Draw it").click().run()
    assert not at.exception
    assert at.session_state["screen"] == "result"
    return at


def _words(at: AppTest) -> str:
    return " ".join(str(e.value) for e in [*at.markdown, *at.caption, *at.warning])


def test_every_scene_is_drawn_with_its_own_grown_up_version(drawn) -> None:
    at = _draw()
    calls = drawn["calls"]
    assert len(calls) == 6
    for scene in range(3):
        theirs, yours = calls[2 * scene], calls[2 * scene + 1]
        # The same words both times, and the second drawn from the first.
        assert f"stable scene {scene + 1}" in theirs["prompt"]
        assert f"stable scene {scene + 1}" in yours["prompt"]
        assert "150 or more small colouring regions" in yours["prompt"]
        assert yours["references"][0] == _sheet(2 * scene + 1)
    scenes = at.session_state["candidates"]
    assert [s.image_bytes for s in scenes] == [_sheet(1), _sheet(3), _sheet(5)]
    assert [s.grown_up for s in scenes] == [_sheet(2), _sheet(4), _sheet(6)]
    assert at.session_state["pair_raw"] == _sheet(2)


def test_the_result_shows_each_scene_beside_its_grown_up_version(drawn) -> None:
    at = _draw()
    words = _words(at)
    assert "Your 3 scenes are ready" in words
    for scene in ("Scene 1", "Scene 2", "Scene 3"):
        assert f"**{scene}**" in words
    captions = [
        picture.caption for image in at.get("image") for picture in image.proto.imgs
    ]
    assert captions.count("Theirs") == 3
    assert captions.count("Yours") == 3


def test_opening_a_scene_brings_its_own_grown_up_version(drawn) -> None:
    at = _draw()
    at.button(key="quick_candidate_1").click().run()
    assert not at.exception
    assert at.session_state["current_raw"] == _sheet(3)
    assert at.session_state["pair_raw"] == _sheet(4)
    kept = load_doodle(at.session_state["current_doodle_id"])
    assert (kept["raw"], kept["pair_raw"]) == (_sheet(3), _sheet(4))


def test_stopping_halfway_through_a_scene_keeps_what_was_drawn(drawn) -> None:
    drawn["stop_after"] = 3
    at = _draw()
    assert len(drawn["calls"]) == 3
    assert [s.grown_up for s in at.session_state["candidates"]] == [_sheet(2), None]
    assert "grown-up version was not drawn" in _words(at)
    # Opening the half-finished scene must not borrow the first one's sheet.
    at.button(key="quick_candidate_1").click().run()
    assert not at.exception
    assert at.session_state["pair_raw"] is None
    assert not at.session_state["pair_pdf"]


def test_a_failure_partway_keeps_the_finished_scenes_whole(drawn) -> None:
    drawn["fail_at"] = 5
    at = _draw()
    assert [s.grown_up for s in at.session_state["candidates"]] == [
        _sheet(2),
        _sheet(4),
    ]
    assert "4 of the 6 pictures" in _words(at)


def test_one_failed_grown_up_version_does_not_cost_the_other_scenes(drawn) -> None:
    drawn["fail_at"] = 2
    at = _draw()
    assert [s.image_bytes for s in at.session_state["candidates"]] == [
        _sheet(1),
        _sheet(3),
        _sheet(5),
    ]
    assert [s.grown_up for s in at.session_state["candidates"]] == [
        None,
        _sheet(4),
        _sheet(6),
    ]
    assert "grown-up version of scene 1 could not be drawn" in _words(at)
    assert "too busy" in _words(at)


def test_a_provider_that_takes_no_pictures_is_not_asked_for_pairs(
    drawn, monkeypatch
) -> None:
    """Recraft cannot draw one page from another, so every grown-up version
    would fail; the homepage must not promise them either."""

    monkeypatch.setenv("RECRAFT_API_TOKEN", "test")
    save_settings(
        {
            "image_provider": "recraft",
            "quick_alternatives": 3,
            "quick_pair_grown_up": True,
        }
    )
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not [box for box in at.checkbox if box.key == "home_pair_grown_up"]
    at.text_input(key="home_prompt").set_value("the first Christmas").run()
    next(b for b in at.button if b.label == "Draw it").click().run()
    assert not at.exception
    assert len(drawn["calls"]) == 3
    assert len(at.session_state["candidates"]) == 3


def test_opening_a_character_leaves_the_scenes_behind(drawn) -> None:
    portrait = _sheet(9)
    save_character(
        photo=portrait, portrait=portrait, name="Ida", kind="person", marks=""
    )
    at = _draw()
    at.session_state["screen"] = "characters"
    at.run()
    next(b for b in at.button if b.label == "Open as a doodle").click().run()
    assert not at.exception
    assert at.session_state["current_raw"] == portrait
    assert "scenes are ready" not in _words(at)
    assert not at.session_state["pair_processed"]


def test_the_homepage_says_how_many_pictures_that_makes(drawn) -> None:
    save_settings({"quick_alternatives": 3, "quick_pair_grown_up": True})
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()

    def labels(block) -> list[str]:
        own = (
            [block.proto.popover.label]
            if getattr(block, "type", "") == "popover"
            else []
        )
        children = getattr(block, "children", {}).values()
        return own + [label for child in children for label in labels(child)]

    assert "3 scenes, 6 pictures" in labels(at.main)
    at.checkbox(key="home_pair_grown_up").set_value(False).run()
    assert "3 pictures" in labels(at.main)
