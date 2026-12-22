"""What kind of page it is, who will colour it, and the rules every page keeps."""

from __future__ import annotations

from dataclasses import dataclass

from .wording import paragraphs


@dataclass(frozen=True)
class StylePreset:
    label: str
    instruction: str
    # Greys and texture rather than outlines to colour. The clean-up that
    # turns a drawing pure black and white has to leave these alone.
    shaded: bool = False


# An unrecognised saved style becomes this one, so it has to change nothing.
DEFAULT_STYLE = "A scene"

# Not a colouring page: a fully shaded drawing to keep, in the hand of the
# character sheets (Ollie, 21 December 2026, on seeing Aria's).
PENCIL_STYLE = "Lifelike pencil"

# What kind of picture, which the age setting cannot say. Styles that only
# restated the age were removed on 31 August 2026: "Grown-up" with "Toddler
# bold" asked one page for both a few large regions and 150 small ones.
STYLE_PRESETS: dict[str, StylePreset] = {
    DEFAULT_STYLE: StylePreset(label=DEFAULT_STYLE, instruction=""),
    PENCIL_STYLE: StylePreset(label=PENCIL_STYLE, instruction="", shaded=True),
    "Just the things": StylePreset(
        label="Just the things",
        instruction=(
            "Draw one to three familiar objects, oversized and well separated, as "
            "simple closed shapes with almost no background."
        ),
    ),
}


@dataclass(frozen=True)
class DetailLevel:
    """How much there is to colour, and how fine the lines that divide it.

    The rungs are far apart on purpose. A six-year-old is bored by the sheet
    drawn for a four-year-old and defeated by the grown-up one, and the whole
    point of the grown-up level is the density that made adult colouring books
    worth an evening.
    """

    label: str
    reader: str
    regions: str
    line_rule: str
    texture_rule: str

    @property
    def is_grown_up(self) -> bool:
        return self.label == "Grown-up"


DETAIL_LEVELS: dict[str, DetailLevel] = {
    "2-3 years": DetailLevel(
        label="2-3 years",
        reader="a toddler",
        regions=(
            "Aim for roughly 6 to 12 large colouring regions. Avoid tiny fingers, fur "
            "texture, patterns, clutter and narrow gaps."
        ),
        line_rule="Very thick, smooth, rounded outlines with wide gaps between them.",
        texture_rule="No pattern, texture or fill of any kind inside a region.",
    ),
    "4-5 years": DetailLevel(
        label="4-5 years",
        reader="a preschool child",
        regions=(
            "Aim for roughly 12 to 28 colouring regions. Some simple clothing, props and "
            "setting details are acceptable, but avoid intricate texture."
        ),
        line_rule="Thick, smooth outlines that a crayon can stay inside.",
        texture_rule="At most a few simple marks, such as spots or stripes on clothing.",
    ),
    "6-9 years": DetailLevel(
        label="6-9 years",
        reader="a school-age child",
        regions=(
            "Aim for roughly 30 to 60 colouring regions. Draw a real setting around the "
            "subject, with foreground and background, and give surfaces their own shapes "
            "to colour."
        ),
        line_rule="Medium, even outlines, thinner for interior detail than for the outline.",
        texture_rule=(
            "Simple repeating pattern is welcome on clothing, leaves, brickwork and "
            "similar surfaces, as long as every shape stays closed and colourable."
        ),
    ),
    "Grown-up": DetailLevel(
        label="Grown-up",
        reader="an adult who colours to unwind",
        # Third wording. The first offered "a decorative border of repeating
        # motifs" and "patterned fills wherever a plain area would otherwise
        # sit" as ways to reach the count, and a grown-up portrait came back on
        # 2026-08-31 with a plain figure and a flowy ornamental background. The
        # second pointed the count at the subject and told the page to fill
        # corner to corner, and the same day a picnic under a hot air balloon
        # festival came back worse: the nine large balloons that were the whole
        # point of the toddler sheet shrank into wallpaper, bunting ran across
        # the top, and the foreground and both margins filled with daisies and
        # foliage the words never mentioned. Anyone would have taken the
        # toddler sheet.
        #
        # Three clauses paid for that. "Almost no empty white space" is an area
        # order that says nothing about what fills the area, and it contradicted
        # the visual rules' pure white background, the A4 profile's "leave
        # useful white space around it" and the badge rule's blank corners — so
        # the model followed the one instruction it could count. "Individual
        # leaves and petals" was the only example in the list that also works as
        # a free-standing object to multiply; you cannot scatter a fold, but you
        # can scatter a petal. And a count scored against the page is far
        # cheaper to reach by repeating a small shape forty times than by
        # subdividing nine large ones, so the balloons shrank to make room.
        #
        # The count now lives inside the objects and cannot be earned by adding
        # to the page. The border offer is gone rather than demoted, because a
        # field that overrides the shared visual rules teaches the model those
        # rules are negotiable immediately before it decides whether inventing a
        # meadow is allowed.
        regions=(
            "Aim for 150 or more small colouring regions, and find every one of "
            "them inside the things the picture already contains: regions won by "
            "adding something new do not count. Spend that detail on the subject "
            "first, and the subject is everything the description names, not only "
            "the people in it. Draw each named thing at the size the scene gives "
            "it, big enough to be looked at, then divide it into ten or twenty "
            "small closed shapes cut from what it is really made of: the seams "
            "and folds of cloth, the planks and grain of wood, the courses of a "
            "wall. Nothing may enter the picture that the description has not "
            "asked for and the scene does not need in order to stand up: a meadow "
            "of flowers nobody asked for, a run of bunting or a decorative border "
            "arriving to fill a gap is the failure this refuses. Nor may anything "
            "named be shrunk, or repeated small until it becomes wallpaper, to "
            "make room for one. Space the description does not account for is "
            "left white; a gap is not a place to put something. A simply drawn "
            "subject standing in an intricate setting is the wrong answer, and so "
            "is an ornamental background compensating for a plain one."
        ),
        line_rule=(
            "Fine, even outlines of consistent weight throughout, in the intricate "
            "style of an adult colouring book, mandala or zentangle."
        ),
        # The more direct cause of the flower mat than the region count was.
        # It named the motif (petals, leaves), nominated every empty area as
        # somewhere to put it — the sky is a larger area and so is the grass —
        # and declared ornament to be the goal rather than a consequence.
        # Pattern is still welcome and still dense; it is now bound to surfaces
        # that carry pattern in life, and the two places the wallpaper and the
        # daisies went are refused by name.
        texture_rule=(
            "Dense decorative pattern belongs wherever a surface really carries "
            "one — a printed dress, a tiled floor, a brick wall, the scales of a "
            "fish, the weave of a basket — and nowhere else: empty sky, bare "
            "ground and the space between things stay plain. Every mark of it "
            "must be a closed shape a fine pen or pencil can colour, never a "
            "shaded or filled black mass. Density here means more regions to "
            "colour, never darker drawing: no hatching, no cross-hatching, no "
            "stippling and no strokes standing in for texture."
        ),
    ),
}

DEFAULT_LEVEL = "2-3 years"

TARGET_RULES = {
    "A4 page": (
        "Use a portrait composition with one obvious main action. Keep the entire subject "
        "within frame and leave useful white space around it."
    ),
    "Round badge": (
        "Use a square composition built for a circular crop. Place the whole subject inside an "
        "imaginary circle that touches the edges of the square, keep every essential feature well "
        "within that circle, and leave the four corners empty. Nothing that matters may sit in a "
        "corner, because the corners are cut away when the badge is made."
    ),
    "Flexible": (
        "Use a balanced, central composition that can tolerate either portrait or square cropping."
    ),
}

# The colouring-book contract, in every outline drawing Doodle asks for.
VISUAL_RULES = (
    "- Pure white background.\n"
    "- Black line work only: no colour, grey, shading, shadows, gradients or hatching.\n"
    "- Every enclosed shape must be left white, so it can be coloured in.\n"
    "- Coherent anatomy, and faces whose expressions fit what is happening.\n"
    "- Skin is left plain: no dots, speckles, stipple, cross-hatching, "
    "freckles, blemishes or pattern of any kind on a face, a neck, an arm, a "
    "hand or any other bare skin, however detailed the rest of the page is. A "
    "cheek, a forehead and the back of a hand are each one clear white shape "
    "to colour.\n"
    "- No border, words, letters, numbers, logos, signatures or watermark.\n"
    "- Nothing important may be cropped by the image edge."
)


@dataclass(frozen=True)
class Page:
    """One page's settings, and what the drawing service is told about them."""

    style: StylePreset
    level: DetailLevel
    target: str

    @classmethod
    def of(cls, style_name: str, age_profile: str, target: str = "A4 page") -> Page:
        """From the names settings are saved under. One that Doodle no longer
        has becomes the default."""

        return cls(
            STYLE_PRESETS.get(style_name, STYLE_PRESETS[DEFAULT_STYLE]),
            DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS[DEFAULT_LEVEL]),
            target if target in TARGET_RULES else "Flexible",
        )

    @property
    def target_rule(self) -> str:
        return TARGET_RULES[self.target]

    def rules(self, heading: str = "Visual rules:") -> str:
        return paragraphs(
            f"{heading}\n{VISUAL_RULES}",
            f"{self.profiles()}\nComposition profile: {self.target_rule}",
        )

    def profiles(self) -> str:
        style = self.style.instruction
        return "\n".join(
            [
                *([f"Style profile: {style}"] if style else []),
                f"Reader profile: {self.level.regions}",
                f"Line profile: {self.level.line_rule}",
                f"Detail profile: {self.level.texture_rule}",
            ]
        )
