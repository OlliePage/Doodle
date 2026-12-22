"""Every way of drawing a scene in the app sends its plan to the artist.

Ollie, 22 December 2026: "whatever you build make sure its scalable and
generalisable to any scene created".
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from streamlit.testing.v1 import AppTest

from colouring_factory import appearance, generators, variations
from colouring_factory.characters import save_character
from colouring_factory.models import GeneratedArtwork
from colouring_factory.storage import save_settings

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _picture() -> bytes:
    image = Image.new("L", (200, 300), 255)
    ImageDraw.Draw(image).rectangle((20, 20, 120, 200), outline=0, width=6)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def app(monkeypatch, tmp_path):
    """Prompts drawn from, and every request made of the planner."""

    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    for variable in ("GEMINI_API_KEY", "RECRAFT_API_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    record = {"drawn": [], "planned": [], "in_every_scene": []}

    def draw(prompt):
        record["drawn"].append(prompt)
        return GeneratedArtwork(_picture(), prompt, "OpenAI", "m")

    def plan(scenes, names=(), **more):
        record["planned"].append({"scenes": list(scenes), "names": list(names), **more})
        return tuple(
            variations.Staging(f"LAYOUT OF {scene}", "FACES" if names else "")
            for scene in scenes
        )

    monkeypatch.setattr(
        generators,
        "generate_with_provider",
        lambda **kw: [draw(prompt) for prompt in kw["prompts"]],
    )
    monkeypatch.setattr(
        generators, "refine_with_provider", lambda **kw: draw(kw["prompt"])
    )

    def briefs(idea, count, *, cast=(), **_keys):
        record["in_every_scene"].append(list(cast))
        return [f"{idea}, take {n + 1}" for n in range(count)]

    monkeypatch.setattr(variations, "build_variation_briefs", briefs)
    monkeypatch.setattr(variations, "stage_scenes", plan)
    monkeypatch.setattr(appearance, "describe_appearance", lambda *a, **k: "A rabbit.")
    return record


def _home(*, scenes: int = 1, style: str = "A scene", **state) -> AppTest:
    save_settings(
        {
            "quick_alternatives": scenes,
            "quick_age_profile": "6-9 years",
            "quick_pair_grown_up": False,
            "quick_style": style,
        }
    )
    at = AppTest.from_file(APP, default_timeout=120)
    for key, value in state.items():
        at.session_state[key] = value
    return at.run()


def _draw(at: AppTest, idea: str = "") -> AppTest:
    if idea:
        at.text_input(key="home_prompt").set_value(idea)
    next(b for b in at.button if b.label == "Draw it").click().run()
    assert not at.exception
    assert at.session_state["screen"] == "result"
    return at


@pytest.mark.parametrize("style", ["A scene", "Lifelike pencil"])
def test_a_scene_with_nobody_saved_in_it(app, style) -> None:
    at = _draw(_home(style=style), "a dragon at a campfire")

    assert "LAYOUT OF a dragon at a campfire" in app["drawn"][0]
    # Kept with the picture, so a scene that makes no sense can be traced to
    # its plan or to the drawing.
    generation = at.session_state["current_metadata"]["generation"]
    assert generation["layout"] == "LAYOUT OF a dragon at a campfire"


def test_each_of_several_scenes_gets_its_own_plan_from_one_request(app) -> None:
    _draw(_home(scenes=3), "a dragon")

    assert len(app["planned"]) == 1
    for number, prompt in enumerate(app["drawn"], start=1):
        assert f"LAYOUT OF a dragon, take {number}" in prompt


def test_a_badge_is_worked_out_again_for_the_circle(app) -> None:
    ted = save_character(
        photo=_picture(), portrait=_picture(), name="Ted", kind="toy", marks=""
    )
    at = _draw(_home(chosen_characters=[ted]), "Ted at sea")
    next(b for b in at.button if b.key == "draw_for_badge").click().run()

    assert not at.exception
    assert app["planned"][-1]["target"] == "Round badge"
    assert app["planned"][-1]["names"] == ["Ted"]
    assert "LAYOUT OF Ted at sea" in app["drawn"][-1]
    assert "FACES" in app["drawn"][-1]


def test_studio_plans_with_the_extra_direction(app) -> None:
    at = _home(screen="studio")
    at.text_area(key="generation_idea").set_value("a bear")
    next(t for t in at.text_input if t.label == "Extra direction").set_value(
        "on a bicycle"
    )
    next(b for b in at.button if b.label == "Draw it").click().run()

    assert not at.exception
    assert app["planned"][0]["scenes"][0] == "a bear, take 1 on a bicycle"
    assert "LAYOUT OF a bear, take 2 on a bicycle" in app["drawn"][1]


def test_a_dropped_picture_is_described_to_the_planner(app) -> None:
    at = _home()
    at.get("file_uploader")[0].set_value(("r.png", _picture(), "image/png")).run()
    _draw(at, "on the moon")

    (scene,) = app["planned"][0]["scenes"]
    assert scene.startswith("on the moon") and "A rabbit." in scene


def test_a_picture_dropped_without_words_is_not_rearranged(app) -> None:
    at = _home()
    at.get("file_uploader")[0].set_value(("r.png", _picture(), "image/png")).run()
    _draw(at)

    assert "How it is set out" not in app["drawn"][0]


def test_whoever_writes_the_alternatives_knows_who_was_ticked(app) -> None:
    """Rob and Aria, "planting a tree together", came back as a rabbit and a
    hedgehog: the idea named nobody, and nobody passed the names on."""

    ted = save_character(
        photo=_picture(), portrait=_picture(), name="Ted", kind="toy", marks=""
    )
    _draw(_home(scenes=2, chosen_characters=[ted]), "planting a tree together")

    assert app["in_every_scene"] == [["Ted (a toy)"]]


def test_whoever_writes_the_alternatives_knows_what_was_dropped(app) -> None:
    at = _home(scenes=2)
    at.get("file_uploader")[0].set_value(("r.png", _picture(), "image/png")).run()
    _draw(at, "on the moon")

    ((about,),) = app["in_every_scene"]
    assert "A rabbit." in about
