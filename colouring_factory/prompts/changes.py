"""Pictures made from one Doodle has already drawn."""

from __future__ import annotations

from collections.abc import Sequence

from .rules import ONE_OF_EACH_RULE, SCENE_LIKENESS_RULE
from .scenes import PENCIL_FINISH
from .styles import DEFAULT_LEVEL, DEFAULT_STYLE, TARGET_RULES, VISUAL_RULES, Page
from .wording import listed, ordinal, paragraphs, sentences


def build_refinement_prompt(
    instruction: str,
    *,
    style_name: str = DEFAULT_STYLE,
    age_profile: str = DEFAULT_LEVEL,
    cast: Sequence[str] = (),
) -> str:
    """A change to a drawing, with the rules the drawing already obeyed. Sent
    bare, the instruction comes back shaded and grey.

    `cast` names whoever is in it and has reference pictures attached after it.
    The whole page is redrawn for even a small change, and without them a face
    that was right drifts towards a stranger's.
    """

    instruction = instruction.strip()
    if not instruction:
        raise ValueError("Describe the change you would like.")

    page = Page.of(style_name, age_profile)
    cast_line = (
        "The first attached picture is the drawing to change. The others only "
        f"show what {listed(cast)} really look like, on character sheets or "
        "close up: keep each face exactly theirs, and add nothing else from "
        "those pictures."
        if cast
        else ""
    )
    if page.style.shaded:
        return paragraphs(
            "Change this pencil drawing as described, and change nothing else.",
            cast_line,
            f"Requested change: {instruction}",
            "Leave every other part of it unchanged: the same characters, faces, "
            "poses, clothes, props, background, light and composition.",
            ONE_OF_EACH_RULE,
            PENCIL_FINISH,
        )
    return paragraphs(
        "Change this black-and-white colouring-book illustration as described, "
        "and change nothing else.",
        cast_line,
        f"Requested change: {instruction}",
        sentences(
            "Leave every other part of the scene unchanged: the same characters, "
            "poses, props, background and composition.",
            "Trace every face from the first picture line for line, in the same "
            "very fine lines, unless the change is about that face."
            if cast
            else "",
        ),
        ONE_OF_EACH_RULE,
        page.rules("Visual rules, which the changed picture must still obey:"),
    )


_COLOUR_IN = (
    "Colour in this black-and-white line drawing.\n\n"
    "Keep every black outline exactly where it is, at the same weight. Do not "
    "redraw, move, add or remove anything: the shapes, characters and "
    "composition must match the original line for line."
)
_FLAT_COLOUR = (
    "Fill the enclosed areas with flat, bright, friendly colour, the way a "
    "child's picture book is coloured. Use the colours the real thing would be, "
    "so that the picture can be copied: sky and water blue, grass and leaves "
    "green, tree trunks brown, sand and sun yellow. Keep the background white "
    "wherever the original left it white.\n\n"
    "No shading, gradients, texture, outlines in colour, watermark or text."
)
# A grown-up page has divided each object into many small regions. Filling them
# all the same flat green would waste what the drawing is for.
_MANY_SHADES = (
    "This page is divided into many small regions on purpose, so use that. Give "
    "each object a family of related shades rather than one flat colour, and "
    "vary them between the small regions inside it: several greens across the "
    "leaves of one tree, several blues across the panels of one balloon, warmer "
    "and cooler tones of the same colour where a surface turns. Use the colours "
    "the real thing would be, so the picture can still be copied. Keep the "
    "background white wherever the original left it white.\n\n"
    "Every region stays a single flat colour of its own: no gradients within a "
    "region, no shading, no texture, no outlines in colour, no watermark or "
    "text. The variety comes from region to region, never from blending inside "
    "one."
)

# A line drawing has lost a person's colouring, and a model told nothing reaches
# for a default: a mixed-race child with brown hair and brown eyes came back
# blonde and pink-skinned. Asking gently for real colours was not enough.
CHARACTER_COLOUR_RULE = (
    "Colouring rules for the real people and toys in this picture, which "
    "override every general colour rule above and are not a guess:\n"
    "- Each one is a real child, adult or toy, not a stock character. "
    "Colour them using exactly the description given for them below, for "
    "every part of them it describes, and nowhere else in the picture.\n"
    "- Getting a real person's hair, eyes or skin the wrong colour is not a "
    "small mistake: a picture of a child coloured with someone else's "
    "colouring is not a picture of that child.\n"
    "- Never substitute a generic or stereotypical colouring for any of "
    "them, and never lighten hair or skin towards a default."
)

# For somebody whose description nobody has filled in.
UNDESCRIBED_CHARACTER_RULE = (
    "- No colouring is recorded yet for: {names}. Give them warm, natural "
    "colouring, and do not default to fair skin or blonde hair."
)


def build_colour_suggestion_prompt(
    characters: Sequence[tuple[str, str]] = (),
    *,
    detailed: bool = False,
) -> str:
    """A coloured version of the same drawing, for a child to copy from.

    `characters` is (name, appearance) for whoever the picture was drawn with.
    `detailed` is for a grown-up page.
    """

    named = [(name.strip(), look.strip()) for name, look in characters if name.strip()]
    undescribed = [name for name, look in named if not look]
    people = [
        CHARACTER_COLOUR_RULE,
        *(f"- {name}: {look}" for name, look in named if look),
    ]
    if undescribed:
        people.append(UNDESCRIBED_CHARACTER_RULE.format(names=", ".join(undescribed)))
    return paragraphs(
        _COLOUR_IN,
        _MANY_SHADES if detailed else _FLAT_COLOUR,
        "\n".join(people) if named else "",
    )


# Told first to add detail, a model redraws the scene its own way and decorates
# that. So this is about sameness before it is about detail.
SAME_SCENE_RULE = (
    "The attached picture is a colouring page of this same scene, already "
    "drawn. Draw that same picture again: the same things, the same number of "
    "them, in the same places, at the same sizes, seen from the same angle, "
    "with the same thing happening. Nothing may be added, removed, moved or "
    "resized, and nothing may be swapped for something like it — the same "
    "clothes, the same food, the same objects. What changes is only how much "
    "line work each of those things carries: find far more inside every shape "
    "the attached picture already contains, and put it there. Somebody must be "
    "able to lay the two pages side by side and see one picture drawn twice."
)


def build_paired_sheet_prompt(
    concept: str,
    characters: Sequence[tuple[str, str, str, str]] = (),
    *,
    age_profile: str,
    style_name: str = DEFAULT_STYLE,
) -> str:
    """The attached colouring page again, for somebody older, so that a parent
    and a child can colour the same picture. Drawn twice from the same words, on
    31 August 2026, it came back as two different pictures.

    The portraits of `characters` are attached after the page. They are named
    because "the same things" lets a face be redrawn as anybody's.
    """

    if not concept.strip():
        raise ValueError("A picture idea is required.")

    page = Page.of(style_name, age_profile)
    who = "Who is in it:\n" + "\n".join(
        sentences(f"{name} is in it, a {kind}.", marks, appearance)
        for name, kind, marks, appearance in characters
    )
    return paragraphs(
        sentences(
            f"Redraw the attached colouring page for {page.level.reader}.",
            "It is the first attached picture; the others show who is in it."
            if characters
            else "",
        ),
        f"It is a drawing of this scene: {concept.strip()}",
        who if characters else "",
        SCENE_LIKENESS_RULE if characters else "",
        SAME_SCENE_RULE,
        page.rules(),
    )


_TRACING = (
    "by tracing it in black ink, as if it lay under this sheet on a light box. "
    "This is a tracing, not a new drawing"
)

# Asked for clean outlines straight from the character sheets, the model drew a
# new and rounder child each time. Ollie, 21 December 2026: "these cartoons of
# Aria dont look like her at all, even if the hyperrealistic handdrawn ones are
# a spitting image". Tracing the pencil halved how far her features moved.
TRACED_FACE_RULE = (
    "The faces are real people whose family must know them at a glance, so "
    "trace each head exactly: the same size, position and tilt, the same "
    "outline of cheeks, jaw and chin, the same eyes, eyelids, eyebrows, nose, "
    "lips, teeth and ears, each precisely where it is and precisely the size it "
    "is in the pencil drawing. Do not redesign, tidy, prettify, round, enlarge "
    "or simplify any feature.\n"
    "Eyes decide whether this is the same person. Open them exactly as far as "
    "the pencil does: eyes narrowed by a smile stay narrow, with the lids "
    "covering as much of the iris as they do now, and the whites no larger. "
    "Draw each iris at its real size with a ring, a small pupil and a "
    "highlight, never as a solid black disc.\n"
    "Inside a face use very fine lines, much finer than the outline of the "
    "head, and only where they carry the likeness: the fold above each eye and "
    "the soft line below it, the sides and tip of the nose, the lips and the "
    "line under the lower lip, a crease beside the mouth or the lines of an "
    "older face where the pencil has them. Draw eyebrows as short fine hairs in "
    "their real shape, thickness and lightness.\n"
    "Draw hair in its real shape, parting, length and thickness. Long or wavy "
    "hair is an outline with a moderate number of clean flowing locks, closed "
    "and left white to colour, not masses of separate strands. Cropped or thin "
    "hair is its close outline with a few short marks along the way it grows, "
    "never curls it does not have."
)


def build_traced_page_prompt(
    people: Sequence[str],
    *,
    age_profile: str = DEFAULT_LEVEL,
    style_name: str = DEFAULT_STYLE,
    target: str = "A4 page",
) -> str:
    """A pencil drawing of a scene, turned into the colouring page.

    The pencil drawing is attached first, then one character sheet for each of
    `people` in that order.
    """

    page = Page.of(style_name, age_profile, target)
    sheets = "; ".join(
        f"the {ordinal(position)} is {name}'s"
        for position, name in enumerate(people, start=1)
    )
    return paragraphs(
        f"Turn the attached pencil drawing into a colouring-book page {_TRACING}: "
        "the same composition, the same people and things in the same places and "
        "poses, nobody added and nobody left out.",
        "The first attached picture is the pencil drawing to trace. The rest "
        f"are character sheets: {sheets}. They are only there to check each traced "
        "face against, and nothing on them is to be added to the page."
        if people
        else "",
        TRACED_FACE_RULE,
        "Everything that is not a face becomes clean, closed outlines that "
        f"{page.level.reader} can colour: clothes, bodies, animals, furniture and "
        "scenery as clear shapes, with shading, texture and tiny background "
        "clutter left out.",
        TARGET_RULES[target] if target == "Round badge" else "",
        f"Visual rules:\n{VISUAL_RULES}",
        "These profiles are for everything except the faces and hair:\n"
        f"{page.profiles()}",
    )


def build_traced_portrait_prompt(name: str) -> str:
    """One head cut from a character sheet, turned into the outline portrait."""

    return paragraphs(
        f"Turn the attached pencil portrait of {name} into a colouring-book "
        f"portrait {_TRACING}.",
        TRACED_FACE_RULE,
        "Clothes are plain outlines. Leave the background and all four corners "
        "completely white.",
        f"Visual rules:\n{VISUAL_RULES}",
    )
