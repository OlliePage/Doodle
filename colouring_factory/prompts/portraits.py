"""One person, toy or thing on its own: portraits, caricatures and the
character sheets every scene copies a face from."""

from __future__ import annotations

from .rules import (
    BADGE_CORNERS_RULE,
    CHARACTER_LIKENESS_RULE,
    LIKENESS_BY_KIND,
    NOTHING_ADDED,
)
from .styles import DETAIL_LEVELS, VISUAL_RULES
from .wording import paragraphs, sentences

# A portrait is nothing but a face, so it has more detail than a toddler's page.
_PORTRAIT_LEVEL = "6-9 years"

# The style is named without a place. Called a "seaside caricature", it put a
# starfish hairclip that was in no photograph into a portrait, and then into
# every scene copied from that.
_CARICATURE_DIRECTION = (
    "draw this the way a street caricature "
    "artist draws a passer-by, so exaggerate boldly and comically. Draw "
    "the head much larger than the body. Push the two or three most "
    "distinctive features far beyond life while keeping them "
    "unmistakably recognisable. Warm and affectionate, never unkind or "
    f"ugly. A polite, accurate, flattering portrait is the wrong answer. {NOTHING_ADDED}"
)

# A table has no head to enlarge, but it has what makes it this table: the
# ringed top, the one replaced leg. That is what gets pushed.
OBJECT_CARICATURE_RULE = (
    "This is a caricature of a thing rather than a person, so find "
    "what makes this particular one different from every other one of its kind "
    "and push it far beyond life: a lean, a sag, a wonky leg, a worn corner, a "
    "squat or spindly proportion, whatever is most itself about it. Draw "
    "everything it shares with every other one of its kind small, plain and "
    "quickly. Give it presence and a bit of attitude through proportion, angle "
    "and stance. Warm and affectionate, never mocking. A neat, accurate, "
    f"catalogue drawing is the wrong answer. {NOTHING_ADDED}"
)

# About invention, not about faces: a teddy's stitched one or a mug's printed
# one is kept.
NO_INVENTED_FACE_RULE = (
    "Do not give it eyes, a mouth or a face it does not already have, and do "
    "not stand it up on legs or give it arms. If the real thing has a face, "
    "keep that face and exaggerate it along with everything else. Its "
    "character comes from how it is drawn, not from being turned into a "
    "cartoon creature."
)

OBJECT_LIKENESS_RULE = (
    "The attached picture is the reference for what this thing really looks "
    "like. Draw this exact one rather than a new one from a shop: keep its "
    "wear, its scratches, its stains, its repairs and anything odd or "
    "mismatched about it exactly as it really is, rather than tidying them "
    "away. Show marks and worn patches as outlined shapes to colour, never as "
    "shading."
)

OBJECT_FRAMING_RULE = (
    "Draw the whole thing, from the angle that shows most of what makes it "
    "that one. Draw NOTHING around it: no background, no scenery, no room, no "
    "surface it stands on, no border, no frame. Leave generous clear white "
    "space on every side of it."
)

# The reader profile counts regions across a scene, and asks for a background.
CARICATURE_DENSITY_RULE = (
    "That region count applies to the subject alone. There is no setting here "
    "to spend it on, so subdivide the subject itself until the count is met, "
    "and leave the space around it empty."
)


def build_caricature_prompt(
    name: str,
    kind: str,
    marks: str,
    appearance: str = "",
    *,
    age_profile: str = _PORTRAIT_LEVEL,
    photo_count: int = 1,
) -> str:
    """A person's head and shoulders framed for a round badge, or the whole of
    an object framed for a page."""

    if kind == "object":
        named = f"{name.strip()}, the" if name.strip() else "the"
        subject = (
            f"a good-natured caricature of {named} object in the attached "
            "picture, drawn whole."
        )
        likeness = paragraphs(OBJECT_LIKENESS_RULE, NO_INVENTED_FACE_RULE)
        direction = OBJECT_CARICATURE_RULE
        framing = OBJECT_FRAMING_RULE
    else:
        subject = _sitter("a good-natured caricature", name, kind, photo_count)
        likeness = _likeness_of(kind)
        direction = _CARICATURE_DIRECTION
        framing = BADGE_CORNERS_RULE

    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS[_PORTRAIT_LEVEL])
    return paragraphs(
        "Create an original black-and-white colouring-book caricature.",
        f"Subject: {sentences(subject, marks, appearance)}",
        likeness,
        f"Caricature direction: {direction}",
        f"Visual rules:\n{VISUAL_RULES}",
        framing,
        f"Reader profile: {level.regions}\n{CARICATURE_DENSITY_RULE}\n"
        f"Line profile: {level.line_rule}\nDetail profile: {level.texture_rule}",
    )


def _sitter(portrayal: str, name: str, kind: str, photo_count: int) -> str:
    if photo_count == 1:
        return (
            f"{portrayal} of {name}, the {kind} in the attached picture, head and "
            "shoulders only, facing forward."
        )
    # Said outright, or the model draws a group, or copies only the first.
    return (
        f"{portrayal} of {name}, head and shoulders only, facing forward. The "
        f"{photo_count} attached photographs all show {name}, from different "
        "angles or on different days: combine them into one likeness of this one "
        f"{kind}, trusting what they agree on."
    )


def _likeness_of(kind: str) -> str:
    return paragraphs(CHARACTER_LIKENESS_RULE, LIKENESS_BY_KIND.get(kind, ""))


# Every scene copies a saved character's face from their portrait, so it has to
# be them. Drawn as a caricature, Aria's was a stock cute cartoon with loose hair
# her photo shows tied back. Ollie chose a faithful likeness on 2 December 2026.
#
# The face shape and the clothes are spelt out because all three of her next
# portraits had a round toddler's face and wore the dress in her description.
LIKENESS_DIRECTION = (
    "Draw this the way a careful portrait artist sketches a sitter, so that "
    "their family would know them at a glance: closer to a likeness than to a "
    "cartoon. Keep the real proportions of their face: its outline and width, "
    "the eyes at their real size and spacing, the real nose, mouth, ears and "
    "eyebrows. Keep the hair exactly as the photograph shows it, including its "
    "length, parting, wave and whether it is loose or tied back. Do not make "
    "the eyes larger, the face rounder or the features neater than they are. "
    "Children's faces are not all round: copy this child's own face shape "
    "from the photographs, how long it is against how wide, the fullness of "
    "the cheeks, the line of the jaw and the point of the chin, even when it "
    "is longer or narrower than a typical face of their age. "
    "It is not a generic cute child or a stock cartoon face. Spend the "
    "detail on the face and hair and keep their clothes plain: scenes dress "
    "them for the occasion. "
    "Clothes in the photographs or the description are only what they wore "
    "that day: do not copy their pattern or print."
)

# One for each portrait a parent picks from. Each says what the face physically
# does, and they are far apart: "Big smile", "Gentle smile" and "Relaxed" were
# the same grin three times (Ollie, 2 December 2026).
PORTRAIT_EXPRESSIONS = (
    (
        "Laughing",
        "Laughing out loud: mouth wide open with the teeth showing, eyes "
        "squeezed into happy crescents, cheeks pushed right up, head tipped "
        "a little back.",
    ),
    (
        "Cheeky",
        "A cheeky, mischievous grin: a lopsided smile with one corner of the "
        "mouth higher than the other, one eyebrow raised, eyes glancing to "
        "the side as if planning a trick.",
    ),
    (
        "Amazed",
        "Amazed and delighted: eyes wide open, eyebrows raised high, mouth "
        "open in a small round 'oh', as if they have just seen something "
        "wonderful.",
    ),
)

# For a single portrait, such as a redraw, where there is no choice to offer.
DEFAULT_PORTRAIT_EXPRESSION = "A warm, natural smile."


def build_character_portrait_prompt(
    name: str,
    kind: str,
    marks: str,
    appearance: str = "",
    *,
    photo_count: int = 1,
    close_ups: int = 0,
    expression: str = DEFAULT_PORTRAIT_EXPRESSION,
) -> str:
    """The faithful head and shoulders a saved character is kept as. Any
    `close_ups` of the face are attached before the photographs."""

    return paragraphs(
        "Create an original black-and-white colouring-book portrait.",
        "Subject: "
        + sentences(
            _sitter("a true-to-life portrait", name, kind, photo_count),
            marks,
            appearance,
            _close_up_line(name, close_ups, photo_count) if close_ups else "",
        ),
        _likeness_of(kind),
        f"Likeness direction: {LIKENESS_DIRECTION} {NOTHING_ADDED}",
        f"Expression: {expression} This is the one way the portrait should differ "
        "from the photographs. Make the expression bold and unmistakable, moving "
        "the mouth, eyes, eyebrows and cheeks as far as it needs, even if they "
        "never pull this face in the photographs; the face shape, the features and "
        "the hair stay their own.",
        f"Visual rules:\n{VISUAL_RULES}",
        BADGE_CORNERS_RULE,
        # No detail profile: at this level it welcomes pattern on clothes.
        f"Line profile: {DETAIL_LEVELS[_PORTRAIT_LEVEL].line_rule}",
    )


def _close_up_line(name: str, close_ups: int, photo_count: int) -> str:
    """Unexplained, a close-up could be more people, or a floating head to
    draw."""

    after = "it" if close_ups == 1 else "them"
    photographs = (
        f"the {photo_count} photographs after {after}"
        if photo_count > 1
        else f"the photograph after {after}"
    )
    opening = (
        f"The first attached picture is a close-up of {name}'s face, "
        f"cut from {photographs}: copy the face's details from the "
        "close-up"
        if close_ups == 1
        else f"The first {close_ups} attached pictures are close-ups of "
        f"{name}'s face, each cut from one of {photographs}: copy the "
        "face's details from the close-ups, trusting what they agree on"
    )
    return f"{opening}, and take their hair, build and colouring from {photographs}."


# The likeness is made here, once, and everything after copies it. Pencil and
# tone on purpose: a line portrait has no cheeks, no bridge to the nose and no
# lids, and scenes copied from one on 5 December 2026 lost the child.
_STUDY_LIKENESS = (
    "Before drawing, study what makes this face theirs and nobody else's: the "
    "outline of the face and jaw, how high the forehead is, the exact shape, "
    "tilt and spacing of the eyes and their lids, the thickness, height and "
    "angle of the eyebrows, the width and tip of the nose, the shape of the "
    "lips and the gap between nose and mouth, the teeth, the cheeks, the chin, "
    "the ears, the lines of the skin at their real age, and the hairline. Study "
    "the hair as closely: its real length all over, how thick or thin it grows, "
    "where the scalp shows through, and whether it lies flat, waves or curls. "
    "Cropped hair stays cropped and thin hair stays thin. Draw all of it true to "
    "the photographs, neither prettier, younger, rounder nor more even than it "
    "is. If a written description disagrees with the photographs, the "
    "photographs are right. Their family must know them at once."
)
_STUDY_STYLE = (
    "Hand-drawn in graphite pencil with soft tonal shading that shows the form "
    "of the face, on plain white paper. It is clearly a pencil drawing, not a "
    "photograph. No words, labels, numbers, lines or borders."
)


def build_angle_sheet_prompt(
    name: str, brief: str = "", *, close_ups: int = 1, correction: str = ""
) -> str:
    """The model sheet a games studio draws before building a character: one
    head from four sides, from which every scene takes the angle it needs.

    With a `correction`, the previous attempt is attached last.
    """

    pictures = (
        f"The first {close_ups} attached pictures are close-up photographs of one "
        f"real person, {name}, from different angles or on different days."
        if close_ups > 1
        else f"The first attached picture is a close-up photograph of one real "
        f"person, {name}."
    )
    return paragraphs(
        sentences(pictures, brief),
        _STUDY_LIKENESS,
        "The last attached picture is the previous attempt at this sheet. "
        "Somebody who knows them well looked at it and said this, so put that "
        "right and keep whatever already matches the photographs: "
        f"{correction.strip()}"
        if correction.strip()
        else "",
        "Draw their character model sheet, the kind a games studio makes before "
        "building a character. Four drawings of the same head and shoulders in "
        "one row, the same size, evenly spaced, not touching, lined up at eye "
        "level: first, facing straight ahead; second, turned part way towards "
        "the left edge of the paper; third, a full side profile facing the left "
        "edge of the paper; fourth, turned part way towards the right edge of "
        "the paper. A calm, easy expression with the mouth closed, neither stern "
        "nor sad. A plain round-neck T-shirt. Hair worn as in the photographs, "
        "with glasses only if the photographs show them. Add nothing the "
        "photographs do not show.",
        _STUDY_STYLE,
    )


def build_expression_sheet_prompt(name: str, *, close_ups: int = 1) -> str:
    """Six expressions on the face the angle sheet settled, so a scene can ask
    for a laugh or a frown without inventing how this person does it."""

    photographs = (
        "The others are close-up photographs of them"
        if close_ups > 1
        else "The second is a close-up photograph of them"
    )
    return paragraphs(
        f"The first attached picture is the character model sheet of one real "
        f"person, {name}, drawn from four sides. {photographs}.",
        "Draw their expression sheet in the same hand: six drawings of this same "
        "head and shoulders in two rows of three, the same size, evenly spaced, "
        "not touching, facing the front or turned very slightly. Top row: a warm "
        "natural smile; laughing out loud with the eyes creased; amazed, eyes "
        "wide and mouth a small round oh. Bottom row: concentrating, looking "
        "down at something; worried and a little sad; a cheeky lopsided grin.",
        "Every head is exactly the person on the model sheet. The bones of the "
        "face, the eye spacing, nose, eyebrows, teeth, ears, hairline and hair "
        "never change; only the muscles move, the way their own face moves in "
        "the photographs. Make each expression bold enough to read at a glance.",
        _STUDY_STYLE,
    )
