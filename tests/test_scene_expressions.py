"""The step that picks each character's face for a scene before it is drawn
(Ollie, 2 December 2026)."""

from colouring_factory import variations
from colouring_factory.prompts import build_character_scene_prompt
from colouring_factory.variations import scene_expressions  # the real one

CAST = [("Aria", "person", "", ""), ("Naomi", "person", "", "")]


def _replying(monkeypatch, reply: str) -> list[str]:
    asked: list[str] = []

    def fake_text(model, api_key, instruction):
        asked.append(instruction)
        return reply

    monkeypatch.setattr(variations, "_openai_text", fake_text)
    return asked


def test_one_direction_per_scene_naming_the_cast(monkeypatch) -> None:
    asked = _replying(
        monkeypatch,
        '["Aria: laughing.  Naomi: rolling her eyes.", "Aria: asleep.  Naomi: yawning."]',
    )

    directions = scene_expressions(
        ["a pillow fight", "bedtime story"],
        ["Aria", "Naomi"],
        provider_id="openai",
        api_key="sk-test",
    )

    assert directions == (
        "Aria: laughing.  Naomi: rolling her eyes.",
        "Aria: asleep.  Naomi: yawning.",
    )
    assert "Characters: Aria, Naomi" in asked[0]
    assert "1. a pillow fight" in asked[0] and "2. bedtime story" in asked[0]
    assert "If the scene already says how someone looks" in asked[0]


def test_a_bad_answer_or_no_answer_never_stops_the_drawing(monkeypatch) -> None:
    _replying(monkeypatch, '["only one"]')
    assert scene_expressions(
        ["a", "b"], ["Aria"], provider_id="openai", api_key="sk-test"
    ) == ("", "")

    def broken(*_args):
        raise TimeoutError

    monkeypatch.setattr(variations, "_openai_text", broken)
    assert scene_expressions(
        ["a"], ["Aria"], provider_id="openai", api_key="sk-test"
    ) == ("",)


def test_the_scene_prompt_carries_the_faces_only_when_there_are_some() -> None:
    with_faces = build_character_scene_prompt(
        "a pillow fight", CAST, faces="Aria: laughing.  Naomi: rolling her eyes."
    )
    without = build_character_scene_prompt("a pillow fight", CAST)

    assert "Their faces in this scene: Aria: laughing." in with_faces
    assert with_faces.index("Who is in it:") < with_faces.index("Their faces")
    assert "Their faces in this scene" not in without
