"""A picture of an idea, with or without anybody Doodle knows in it."""

from __future__ import annotations

from collections.abc import Sequence

from .rules import (
    CAST_FOREGROUND_RULE,
    DROPPED_PICTURE_RULE,
    EVERYONE_ELSE_RULE,
    FACE_DETAIL_EXEMPTION,
    GENERIC_FACE_REFUSAL,
    LIKENESS_BY_KIND,
    ONE_OF_EACH_RULE,
    PORTRAIT_MATCH_RULE,
    POSE_FREEDOM_RULE,
    SAME_FACE_RULE,
    SCENE_LIKENESS_RULE,
    TOLD_APART_RULE,
)
from .styles import DEFAULT_LEVEL, DEFAULT_STYLE, TARGET_RULES, Page
from .wording import ordinal, paragraphs, sentences

PENCIL_FINISH = (
    "Hand-drawn throughout in graphite pencil with full, soft tonal shading, "
    "like the finest lifelike pencil portraiture: skin modelled in smooth "
    "gradations, hair in fine flowing strokes, light and shadow falling across "
    "the whole scene, and cloth, wood, leaves, fur and stone each with their own "
    "texture. The setting is drawn as fully as whoever is in it. Neutral greys "
    "on clean white paper, from bright white highlights to near black, light "
    "enough overall to print well. It is unmistakably a pencil drawing on "
    "paper, not a photograph. No colour, words, letters, numbers, logos, "
    "signatures or border."
)

# The outline rules are mostly about lines, and a shaded drawing needs the
# opposite: the character sheets are already in its hand.
PENCIL_LIKENESS_RULE = (
    "Whoever the attached pictures show has to be known at a glance by the "
    "people who love them. For each one, turn the head whichever way the scene "
    "needs, find the nearest view among their pictures, and draw that same head "
    "with the same care and finish: the same outline of face and jaw, the same "
    "eyes, lids and eye spacing, eyebrows, nose, lips, teeth, chin, ears, "
    "hairline and hair, at their real age. Do not redesign or prettify them, "
    "make them slimmer or younger, or enlarge the eyes. Where one of them is "
    "shown as an outline drawing, keep its face and give it full shading.\n"
    "A character sheet shows one person several times: draw each person once. "
    "Clothes there are only a plain T-shirt, so dress them for the scene, in "
    "ordinary everyday clothes. Bodies and heads have real proportions for "
    "their age."
)

PENCIL_DROPPED_RULE = (
    "The picture the reader supplied shows the subject of this drawing. Read "
    "its shape, its markings, its wear and everything else that makes it that "
    "particular one, and draw that same thing into the scene. Do not copy its "
    "background, lighting or framing."
)

# For the pencil drawing a colouring page is traced from. Nobody sees it, so its
# care goes on the people, and the rest stays simple enough to trace.
_DRAFT_FINISH = (
    "Hand-drawn in graphite pencil. Give the people the finest lifelike finish: "
    "skin modelled in smooth gradations, every feature crisp and clear, hair in "
    "fine flowing strokes. Draw clothes, objects and the setting more simply, "
    "in light tone with clear, separate edges, so that every shape could be "
    "traced. Neutral greys on clean white paper. It is unmistakably a pencil "
    "drawing on paper, not a photograph. No colour, words, letters, numbers, "
    "logos, signatures or border."
)

_PENCIL_COMPOSITION = (
    "One clear moment filling the page. Whoever the scene is about is "
    "large and in the foreground, with their face clear and unobstructed, "
    "and the place around them can be seen. Nothing important is cropped by "
    "the edge of the paper."
)


def build_colouring_prompt(
    concept: str,
    age_profile: str = DEFAULT_LEVEL,
    style_name: str = DEFAULT_STYLE,
    target: str = "A4 page",
    extra_instructions: str = "",
    variation_brief: str = "",
    layout: str = "",
) -> str:
    scene = _scene(concept, variation_brief)
    page = Page.of(style_name, age_profile, target)
    if page.style.shaded:
        return _pencil_prompt(
            scene,
            composition=_pencil_composition(target),
            finish=PENCIL_FINISH,
            layout=layout,
            extra_instructions=extra_instructions,
        )
    return paragraphs(
        _opening(page),
        f"Scene: {scene}",
        _layout_line(layout),
        ONE_OF_EACH_RULE,
        page.rules(),
        _direction_line(extra_instructions),
    )


def build_character_scene_prompt(
    concept: str,
    characters: Sequence[tuple[str, str, str, str]],
    *,
    dropped_appearance: str | None = None,
    age_profile: str = DEFAULT_LEVEL,
    style_name: str = DEFAULT_STYLE,
    target: str = "A4 page",
    extra_instructions: str = "",
    variation_brief: str = "",
    layout: str = "",
    faces: str = "",
    close_ups: Sequence[int] = (),
    sheets: Sequence[int] = (),
) -> str:
    """A scene with saved characters, a dropped picture, or both, in it.

    `characters` is (name, kind, marks, appearance) for each, and `sheets` and
    `close_ups` say how many of each character's sheets and face close-ups are
    attached. With no sheets it is their portrait. Anybody drawn from sheets
    makes this a pencil drawing whatever the style, and
    build_traced_page_prompt turns that into the colouring page.

    `dropped_appearance` describes the picture dropped onto the page. It is None
    when there is none, and empty when nobody could describe it.
    """

    scene = _scene(concept, variation_brief)
    dropped = dropped_appearance is not None
    if not characters and not dropped:
        raise ValueError("At least one character or a dropped picture is required.")

    page = Page.of(style_name, age_profile, target)
    who = "Who is in it:\n" + "\n".join(
        _introductions(characters, dropped_appearance, sheets, close_ups)
    )
    kinds = [kind for _name, kind, _marks, _appearance in characters]
    kind_rules = [
        *([EVERYONE_ELSE_RULE] if "person" in kinds else []),
        *(rule for kind, rule in LIKENESS_BY_KIND.items() if kind in kinds),
    ]

    if page.style.shaded or any(sheets):
        return _pencil_prompt(
            scene,
            composition=(
                _pencil_composition(target)
                if page.style.shaded
                else _draft_composition(page)
            ),
            finish=PENCIL_FINISH if page.style.shaded else _DRAFT_FINISH,
            who=who,
            faces=faces,
            rules=[
                PENCIL_LIKENESS_RULE if characters else "",
                PENCIL_DROPPED_RULE if dropped else "",
                *kind_rules,
            ],
            layout=layout,
            extra_instructions=extra_instructions,
        )

    return paragraphs(
        _opening(page),
        f"Scene: {scene}",
        _layout_line(layout),
        who,
        f"{_faces_line(faces)} Draw these expressions boldly enough to read at a glance."
        if faces.strip()
        else "",
        SCENE_LIKENESS_RULE,
        PORTRAIT_MATCH_RULE if characters else "",
        SAME_FACE_RULE if "person" in kinds else "",
        DROPPED_PICTURE_RULE if dropped else "",
        POSE_FREEDOM_RULE,
        *kind_rules,
        ONE_OF_EACH_RULE,
        page.rules(),
        # After the profiles it makes an exception to. Stated before them, on 31
        # August 2026, it was overruled and two girls came back as one stock
        # child. A dropped picture might be of a child, so it counts as one.
        sentences(
            FACE_DETAIL_EXEMPTION,
            GENERIC_FACE_REFUSAL,
            TOLD_APART_RULE if kinds.count("person") > 1 else "",
        )
        if dropped or "person" in kinds
        else "",
        CAST_FOREGROUND_RULE,
        _direction_line(extra_instructions),
    )


def _scene(concept: str, variation_brief: str) -> str:
    """The idea, or the reading of it that this alternative was given."""

    if not concept.strip():
        raise ValueError("A picture idea is required.")
    return variation_brief.strip() or concept.strip()


def _opening(page: Page) -> str:
    return (
        "Create an original black-and-white colouring-book illustration for "
        f"{page.level.reader}."
    )


def _layout_line(layout: str) -> str:
    """Where everything is, from variations.stage_scenes. It sits right under
    the idea, ahead of every rule about how to draw."""

    if not layout.strip():
        return ""
    return (
        "How it is set out. Who is where, which way they face, what they reach "
        "for and where things land have been worked out so that the scene really "
        f"works, so keep to it: {layout.strip()}"
    )


def _faces_line(faces: str) -> str:
    return f"Their faces in this scene: {faces.strip()}" if faces.strip() else ""


def _direction_line(extra_instructions: str) -> str:
    direction = extra_instructions.strip()
    return f"Additional direction: {direction}" if direction else ""


def _introductions(
    characters: Sequence[tuple[str, str, str, str]],
    dropped_appearance: str | None,
    sheets: Sequence[int],
    close_ups: Sequence[int],
) -> list[str]:
    """Who each attached picture shows.

    Its place in the order is the only thing telling the model whose face is
    whose, so this has to be the order they are attached in: everybody's sheets
    or portrait, the dropped picture, then everybody's close-ups.
    """

    lines = []
    position = 0
    for (name, kind, marks, appearance), count in zip(
        characters, sheets or [0] * len(characters), strict=True
    ):
        if count:
            # Without the description, which was written for colouring: "big dark
            # brown eyes" asks for the very cartoon the sheet rules out.
            lines.append(sentences(*_sheet_lines(name, position, count), marks))
        else:
            lines.append(
                sentences(
                    f"The {ordinal(position)} picture is Doodle's drawing of "
                    f"{name}, a {kind}.",
                    marks,
                    appearance,
                )
            )
        position += count or 1
    if dropped_appearance is not None:
        lines.append(
            sentences(
                f"The {ordinal(position)} picture is one the reader dropped onto "
                "the page. What it shows is the subject of this drawing.",
                dropped_appearance,
            )
        )
    owners = [
        f"the next {count} are {name}'s" if count > 1 else f"the next is {name}'s"
        for (name, *_rest), count in zip(characters, close_ups, strict=False)
        if count
    ]
    if owners:
        lines.append(
            "The pictures after those are close-up photographs of faces, to "
            "check each person's features against, in this order: "
            f"{', then '.join(owners)}."
        )
    return lines


def _sheet_lines(name: str, position: int, count: int) -> list[str]:
    angles = (
        f"The {ordinal(position)} picture is {name}'s character sheet: "
        f"pencil studies of {name}'s head from the front, from both "
        "sides and in profile."
    )
    expressions = (
        f"The {ordinal(position + 1)} picture is {name}'s "
        "expression sheet: how that same face moves."
    )
    return [angles, expressions][:count]


def _pencil_prompt(
    scene: str,
    *,
    composition: str,
    finish: str,
    who: str = "",
    faces: str = "",
    rules: Sequence[str] = (),
    layout: str = "",
    extra_instructions: str = "",
) -> str:
    """Any scene as a lifelike pencil drawing. Nobody is going to colour it, so
    it has no line weights or regions."""

    return paragraphs(
        "Create one original, finished, lifelike pencil illustration.",
        f"Scene: {scene}",
        _layout_line(layout),
        who,
        _faces_line(faces),
        *rules,
        ONE_OF_EACH_RULE,
        f"Composition: {composition}",
        _direction_line(extra_instructions),
        finish,
    )


def _pencil_composition(target: str) -> str:
    return TARGET_RULES[target] if target == "Round badge" else _PENCIL_COMPOSITION


def _draft_composition(page: Page) -> str:
    """What a pencil drawing has to know about the page to be traced from it."""

    detail = (
        "give clothes, objects and surfaces plenty of real detail"
        if page.level.is_grown_up
        else f"choose what is in it to suit them. {page.level.regions}"
    )
    return sentences(
        page.target_rule,
        page.style.instruction,
        "Whoever the scene is about is large and in the foreground, with their "
        "face clear and unobstructed.",
        f"A colouring page for {page.level.reader} will be traced from this drawing, "
        f"so {detail}",
    )
