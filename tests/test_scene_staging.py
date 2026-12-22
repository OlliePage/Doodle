"""Working a scene out before it is drawn.

Ollie, 2 December 2026, asked for faces that suit the scene. On 22 December he
saw Aria reach along a pond's bank rather than over it: "she'd be dropping her
food on the grass".
"""

import json

import pytest

from colouring_factory import model_watch
from colouring_factory.apis import openai_api
from colouring_factory.prompts import (
    DEFAULT_STYLE,
    PENCIL_STYLE,
    build_character_scene_prompt,
    build_colouring_prompt,
)
from colouring_factory.variations import Staging, stage_scenes  # the real one

CAST = [("Aria", "person", "", ""), ("Naomi", "person", "", "")]


def _replying(monkeypatch, reply) -> list[str]:
    asked: list[str] = []

    def fake_text(model, api_key, instruction):
        asked.append(instruction)
        return reply if isinstance(reply, str) else json.dumps(reply)

    monkeypatch.setattr(openai_api, "write", fake_text)
    return asked


def _stage(scenes, names=(), **more):
    return stage_scenes(scenes, names, provider_id="openai", api_key="sk-test", **more)


def test_every_scene_in_a_batch_is_worked_out_in_one_request(monkeypatch) -> None:
    asked = _replying(
        monkeypatch,
        [
            {"from_above": "x", "layout": "Aria is on the left.", "faces": "Aria: hm."},
            {"from_above": "y", "layout": "The bed is on the right.", "faces": ""},
        ],
    )

    staged = _stage(["a pillow fight", "bedtime story"], ["Aria", "Naomi"])

    assert staged == (
        Staging("Aria is on the left.", "Aria: hm."),
        Staging("The bed is on the right.", ""),
    )
    assert len(asked) == 1
    assert "Characters: Aria; Naomi" in asked[0]
    assert "1. a pillow fight" in asked[0] and "2. bedtime story" in asked[0]


def test_a_scene_with_nobody_saved_in_it_is_worked_out_too(monkeypatch) -> None:
    asked = _replying(monkeypatch, [{"layout": "The fire is in the middle."}])

    assert _stage(["a dragon toasting marshmallows"]) == (
        Staging("The fire is in the middle."),
    )
    assert "Characters: nobody named" in asked[0]


def test_the_planner_knows_the_shape_and_the_kind_of_picture(monkeypatch) -> None:
    asked = _replying(monkeypatch, [{"layout": "One teapot."}])

    _stage(["tea"], target="Round badge", style_note="Almost no background.")

    assert "cut into a circle" in asked[0]
    assert "Almost no background." in asked[0]


@pytest.mark.parametrize(
    "reply",
    [
        "Sorry, I cannot do that.",
        '["just a sentence"]',
        '[{"faces": "Aria: laughing."}]',
        '[{"layout": "only one"}]',
        '[{"layout": null}, {"layout": "Aria sits."}]',
        '[{"layout": " "}, {"layout": "Aria sits."}]',
    ],
)
def test_a_bad_answer_leaves_the_scene_unplanned_and_says_so(
    monkeypatch, tmp_path, reply
) -> None:
    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "data"))
    _replying(monkeypatch, reply)

    assert _stage(["a", "b"], ["Aria"]) == (Staging(), Staging())
    assert "how the scene fits together" in model_watch.problems()[-1]["what"]


def test_no_answer_never_stops_the_drawing(monkeypatch) -> None:
    def broken(*_args):
        raise TimeoutError

    monkeypatch.setattr(openai_api, "write", broken)
    assert _stage(["a"], ["Aria"]) == (Staging(),)


@pytest.mark.parametrize("style", [DEFAULT_STYLE, PENCIL_STYLE])
@pytest.mark.parametrize("sheets", [[], [2, 2]])
def test_the_layout_follows_the_idea_in_every_kind_of_drawing(style, sheets) -> None:
    layout = "The pond is on the right and Aria faces it."
    drawings = [
        lambda **more: build_character_scene_prompt(
            "feeding ducks", CAST, style_name=style, sheets=sheets, **more
        ),
        lambda **more: build_colouring_prompt(
            "feeding ducks", style_name=style, **more
        ),
    ]
    for build in drawings:
        planned, unplanned = build(layout=layout), build()
        assert planned.index("Scene: feeding ducks") < planned.index(layout)
        assert planned.index(layout) < planned.index("Show one single moment")
        assert "How it is set out" not in unplanned
        # Nothing else about the drawing changes.
        assert planned.split(layout)[1].strip() in unplanned


def test_the_scene_prompt_carries_the_faces_only_when_there_are_some() -> None:
    with_faces = build_character_scene_prompt(
        "a pillow fight", CAST, faces="Aria: laughing.  Naomi: rolling her eyes."
    )
    without = build_character_scene_prompt("a pillow fight", CAST)

    assert "Their faces in this scene: Aria: laughing." in with_faces
    assert with_faces.index("Who is in it:") < with_faces.index("Their faces")
    assert "Their faces in this scene" not in without
