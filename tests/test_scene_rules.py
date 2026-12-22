"""Ollie's standing rule and the lifelike pencil style, 21 December 2026."""

from __future__ import annotations

import pytest

from colouring_factory.apis import openai_api
from colouring_factory.prompts import (
    DEFAULT_STYLE,
    PENCIL_STYLE,
    build_angle_sheet_prompt,
    build_character_scene_prompt,
    build_colouring_prompt,
    build_refinement_prompt,
    build_traced_page_prompt,
)
from colouring_factory.prompts.rules import EVERYONE_ELSE_RULE, ONE_OF_EACH_RULE
from colouring_factory.prompts.scenes import PENCIL_FINISH
from colouring_factory.prompts.styles import VISUAL_RULES
from colouring_factory.storage import quick_drawing_options
from colouring_factory.variations import stage_scenes  # the real one

ARIA = ("Aria", "person", "Hair tied back.", "Big dark brown eyes.")
TED = ("Ted", "toy", "One ear.", "Brown fur.")


def _flat(prompt: str) -> str:
    return " ".join(prompt.split())


@pytest.mark.parametrize("style", [DEFAULT_STYLE, PENCIL_STYLE])
def test_every_scene_is_told_to_draw_each_character_once(style) -> None:
    for prompt in (
        build_colouring_prompt("a dragon at school", style_name=style),
        build_character_scene_prompt("at school", [ARIA], style_name=style),
        build_refinement_prompt("add a hat", style_name=style),
    ):
        assert _flat(ONE_OF_EACH_RULE) in _flat(prompt)


def test_the_planner_is_told_what_the_cast_look_like_so_friends_differ(
    monkeypatch,
) -> None:
    """Two friends on Aria's dinosaur came back with Aria's face."""

    asked: list[str] = []

    def reply(model, api_key, instruction):
        asked.append(instruction)
        return '[{"layout": "Aria sits on its back.", "faces": "Aria: laughing."}]'

    monkeypatch.setattr(openai_api, "write", reply)
    stage_scenes(
        ["riding a dinosaur with two friends"],
        ["Aria", "Ted"],
        looks=["Brown wavy hair.", ""],
        provider_id="openai",
        api_key="sk-test",
    )

    assert "Characters: Aria (Brown wavy hair.); Ted\n" in asked[0]
    assert "Each character appears in a scene once" in asked[0]


def test_a_pencil_scene_asks_for_shading_and_none_of_the_line_rules() -> None:
    prompt = build_character_scene_prompt(
        "at the beach", [ARIA, TED], style_name=PENCIL_STYLE, sheets=[2, 0]
    )

    assert PENCIL_FINISH in prompt
    assert "not a photograph" in prompt
    assert EVERYONE_ELSE_RULE in prompt
    for line_rule in ("colouring-book", "Black line work only", "Reader profile"):
        assert line_rule not in prompt
    assert _flat(VISUAL_RULES) not in _flat(prompt)


def test_a_page_of_a_real_person_starts_as_a_pencil_drawing_to_trace() -> None:
    """Drawn straight to outlines, Aria came back as a different child."""

    prompt = _flat(
        build_character_scene_prompt(
            "at the beach", [ARIA], sheets=[2], age_profile="4-5 years"
        )
    )

    assert "lifelike pencil illustration" in prompt
    assert "A colouring page for a preschool child will be traced from this" in prompt
    assert _flat(VISUAL_RULES) not in prompt


def test_a_toy_is_still_drawn_straight_to_outlines() -> None:
    prompt = _flat(build_character_scene_prompt("at the beach", [TED]))

    assert _flat(VISUAL_RULES) in prompt
    assert "graphite" not in prompt


def test_sheets_and_portraits_are_counted_in_the_order_they_are_attached() -> None:
    prompt = _flat(
        build_character_scene_prompt(
            "at the beach", [ARIA, TED], sheets=[2, 0], close_ups=[3, 0]
        )
    )

    assert "The first picture is Aria's character sheet" in prompt
    assert "The second picture is Aria's expression sheet" in prompt
    assert "The third picture is Doodle's drawing of Ted" in prompt
    assert "the next 3 are Aria's" in prompt


def test_somebody_with_a_sheet_is_drawn_from_it_and_not_from_the_words() -> None:
    """ "Big dark brown eyes" was written for colouring and asks for a cartoon."""

    with_sheet = build_character_scene_prompt("at the beach", [ARIA], sheets=[1])
    without = build_character_scene_prompt("at the beach", [ARIA])

    assert "Big dark brown eyes" not in with_sheet
    assert "Hair tied back." in with_sheet
    assert "Big dark brown eyes" in without


def test_a_change_names_whose_faces_the_other_pictures_are() -> None:
    assert "what Aria and Rob really look like" in _flat(
        build_refinement_prompt("add a hat", cast=["Aria", "Rob"])
    )
    assert "really look like" not in build_refinement_prompt("add a hat")


def test_a_correction_is_about_the_previous_attempt() -> None:
    assert "previous attempt" not in build_angle_sheet_prompt("Aria")
    corrected = build_angle_sheet_prompt("Aria", correction="Her chin is smaller.")
    assert "previous attempt" in corrected and "Her chin is smaller." in corrected


def test_a_pencil_drawing_has_no_grown_up_sheet_to_pair_with() -> None:
    options = quick_drawing_options(
        {"quick_style": PENCIL_STYLE, "quick_pair_grown_up": True}
    )

    assert options["style"] == PENCIL_STYLE
    assert options["pair_grown_up"] is False


def test_the_tracing_moves_nothing_and_checks_each_face_against_its_sheet() -> None:
    prompt = _flat(build_traced_page_prompt(["Aria", "Rob"], age_profile="6-9 years"))

    assert "This is a tracing, not a new drawing" in prompt
    assert "the second is Aria's; the third is Rob's" in prompt
    assert "a school-age child can colour" in prompt
    assert _flat(VISUAL_RULES) in prompt


def test_a_traced_badge_keeps_its_corners_empty() -> None:
    assert "leave the four corners empty" in _flat(
        build_traced_page_prompt(["Aria"], target="Round badge")
    )
