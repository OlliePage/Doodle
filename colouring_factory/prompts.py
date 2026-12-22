from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from textwrap import dedent, indent


@dataclass(frozen=True)
class StylePreset:
    label: str
    instruction: str
    # Greys and texture rather than outlines to colour. The clean-up that
    # turns a drawing pure black and white has to leave these alone.
    shaded: bool = False


# What KIND of picture, which is a different question from how detailed it is.
# There used to be four of these and two of them — "Toddler bold" and
# "Preschool detailed" — only restated the age setting beside them, badly and
# without its region counts. Worse, they could contradict it: choosing
# "Grown-up" and "Toddler bold" together sent one request saying both "only a
# few large regions" and "aim for 150 or more small colouring regions", and the
# model picked one. A settings file written on 2026-08-31 held exactly that
# pair. "Badge portrait" went the same way, asking for a subject composed
# inside a circle while the page target asked for A4; the "Draw it for a badge"
# button on the result screen does that job on a square canvas, properly.
#
# What is left answers only what the age setting cannot. DEFAULT_STYLE is
# first on purpose: an unrecognised saved style is coerced to whichever entry
# leads, so it has to be the one that changes nothing.
DEFAULT_STYLE = "A scene"

# Not a colouring page at all: a fully shaded drawing to keep, in the hand of
# the character sheets (Ollie, 21 December 2026, on seeing Aria's). It shares
# who is in the picture with every other style and none of the line rules.
PENCIL_STYLE = "Lifelike pencil"

STYLE_PRESETS: dict[str, StylePreset] = {
    # No instruction at all. The age setting already carries region count, line
    # weight and texture at every rung, so a scene needs nothing added; the
    # builders omit the Style profile line entirely rather than sending a
    # labelled blank.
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

# Shared by every builder below, so the colouring-book contract cannot drift
# between a fresh drawing, a refinement, a character scene and a caricature.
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

CHARACTER_LIKENESS_RULE = (
    "The attached pictures are the reference for how the subjects of this "
    "drawing really look. Draw each one as a friendly cartoon who is "
    "unmistakably recognisable "
    "as that particular one rather than a generic example. Follow each one's "
    "real face shape and their real hair length, parting and wave. Draw the "
    "hair as its outline plus closed wave and lock shapes inside it — a few "
    "large ones on a simple page, many smaller ones on a detailed one — and "
    "never as separate fine strands, flyaway wisps or hairline texture, "
    "however wispy the reference is and however detailed the page. Hair drawn "
    "as strokes is a black mass nobody can colour. Show a toy's markings and "
    "worn patches as outlined shapes to colour, never as shading. Leave skin "
    "itself plain: a face scattered with drawn-in freckles reads as a rash "
    "rather than a likeness."
)

# Scenes ask for a likeness, not a cartoon (Ollie, 2 December 2026). Aria's
# portrait looked like her, and the same portrait put into a scene of her
# finding a dinosaur egg came back as a stock storybook child he did not
# recognise. Of four redraws, asking for a portrait artist's likeness, sending
# her face close-ups and framing her nearer was the one he picked. The
# caricature keeps the cartoon wording: exaggeration is its whole point.
SCENE_LIKENESS_RULE = CHARACTER_LIKENESS_RULE.replace(
    "Draw each one as a friendly cartoon who is unmistakably recognisable",
    "Draw each person as a true-to-life likeness, the way a portrait artist "
    "would, unmistakably recognisable",
)
assert SCENE_LIKENESS_RULE != CHARACTER_LIKENESS_RULE

SAME_FACE_RULE = (
    "Draw each person's face the way Doodle's drawing of them draws it: the "
    "same true-to-life portrait style, the same face shape and jaw, the same "
    "eye size and spacing, the same nose, mouth and eyebrows. Do not turn "
    "them into a simplified cartoon child with big round eyes and a tiny "
    "mouth; only their expression and pose change for the scene."
)

# Flattening hair into "one or two large closed shapes" was written to protect
# the despeckle pass from strands a pixel wide, and it cost more than it saved:
# hair length and parting are most of what makes a child recognisable at a
# glance, and erasing them was part of why every drawn child came back the
# same. Measured on 2026-08-31 across six drawings of the same two girls, the
# wording above survives the print-clean pass with no ink lost at all (every
# variant gained ink, 121% to 140% of the original, because cleaning turns
# grey lines solid black) and lands at 12.5% to 13.6% coverage against the 35%
# mark where Doodle warns a page is too dark.

# The library shows a drawing of each character, and that drawing is the
# promise. Scenes used to be drawn from the photograph instead, which made them
# a second, independent reading of the same face — close, but not the same
# child, and worse than the one advertised. Sending the drawing itself is what
# keeps the promise. Four versions of one scene on 2026-08-31 settled it: from
# the photograph alone the girls came back generic; from the drawing alone a
# starfish hairclip that exists nowhere but the library portrait appeared in
# the scene, and both faces matched what the library showed. Ink coverage went
# from 10.24% to 9.42%, so the match costs nothing in colourability.
#
# Sending the photograph as well was tried and dropped. It was no better than
# the drawing alone and in places worse, giving one girl a ponytail her
# portrait does not have, because two references of one face invite an average
# of the two. It also cost a reference slot per character, halving how many
# could appear in one picture.
# The likeness has to stop at the head. An earlier version of this asked for
# every particular thing the drawing showed, "down to a hair clip or a pattern
# on a top", and a saved character wearing a flowery dress then wore it in
# every picture at every age setting: a toddler page came back with roughly
# forty separate flowers on one dress, each far too small for a crayon, while
# the rest of the page obeyed the toddler rules perfectly. A character whose
# outfit is complicated makes every drawing of them complicated, however simple
# the setting asks for. Proved on 2026-08-31 by drawing the same fox scene both
# ways: the same girl came back in plain dungarees, still recognisably herself.
PORTRAIT_MATCH_RULE = (
    "Each attached picture is the line drawing Doodle has already made of that "
    "character and shows their family. It is the authority on who they are. "
    "Take from it the face \u2014 its outline, the shape and spacing of the "
    "eyes, the nose, the ears \u2014 along with the hair and anything worn on "
    "the head, such as glasses or a hair clip, so that the character in your "
    "picture and the character in that drawing are plainly the same one drawn "
    "twice, not two who look similar. Take who they are from it, not their "
    "expression: the drawing's smile is only how they looked on the day it "
    "was drawn. Their mouth, eyebrows and eyes show what they feel in your "
    "scene. Their clothes are not part of who they are: dress "
    "them for the scene, and draw whatever they wear the way the reader "
    "profile demands. A patterned top in the drawing must not become a "
    "patterned top in your picture unless the reader profile allows pattern."
)

# The match rule above used to list the mouth and eyebrows among the things to
# copy. They are the expression, and every portrait is a grin, so that one
# clause outvoted this rule and every scene got the same fixed smile, at a
# jigsaw or in front of a unicorn alike (Ollie, 2 December 2026). The shared
# visual rules' "friendly expressions" pulled the same way.
#
# The portrait a character is drawn from is one forward-facing smile, and
# nothing told the model that only the face was being copied. So every scene
# came back with the same expression at the same angle whatever was happening
# in it, which reads as unsettling rather than familiar. Confirmed on
# 2026-08-31: with this rule a girl asked to look out to sea shaded her eyes
# and turned three quarters away, and her sister knelt side-on to dig, both
# still plainly themselves.
POSE_FREEDOM_RULE = (
    "The attached picture tells you who they are, not how they are standing. "
    "Take their face, hair and features from it; take their pose, their "
    "expression and the direction they are looking from the scene. Draw them "
    "from whatever angle the action calls for \u2014 in profile, three "
    "quarters, from behind, looking up, looking away \u2014 and wearing "
    "whatever expression fits what they are doing, whether that is laughing, "
    "concentrating, shouting or thinking. Repeating the reference's "
    "forward-facing smile in every picture makes them look like a doll rather "
    "than a person."
)

# The scene builder's other reference is a portrait Doodle drew, and
# PORTRAIT_MATCH_RULE says so in as many words. A picture dropped onto the page
# is a photograph, or somebody else's drawing, and telling the model it is
# Doodle's own line drawing would be a plain lie about what it is looking at.
#
# The clothing instruction is deliberately the opposite of the portrait rule's.
# A saved character recurs across many pictures, so their outfit is not part of
# who they are and PORTRAIT_MATCH_RULE dresses them for the scene instead. A
# dropped picture is used once and whatever it shows is the subject, jumper
# and all — a parent who drops a photograph of a teddy in a knitted waistcoat
# wants the waistcoat.
DROPPED_PICTURE_RULE = (
    "That picture is a photograph or a drawing the reader has supplied, not a "
    "drawing Doodle made. What it shows is the subject of this picture: read "
    "its shape, its markings, its wear and everything else that makes it that "
    "particular one rather than a generic example, and draw that same thing "
    "into the scene described above. Keep what it is wearing or carrying if "
    "that is part of how it is recognised. Do not copy the photograph's "
    "background, its lighting or its framing, and do not trace its edges: "
    "draw the thing it shows, freshly, as a colouring-book illustration."
)

# A colouring page of a real person is made in two steps: the scene in lifelike
# pencil, then a tracing of that. Asked for clean outlines straight from the
# character sheets, the model drew a new and rounder child each time. Ollie, 21
# December 2026: "these cartoons of Aria dont look like her at all, even if the
# hyperrealistic handdrawn ones are a spitting image". Measured against the
# pencil, her features moved 3% of the width of her face drawn direct and about
# half that traced.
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

# School friends in two scenes of 5 December 2026 all had Aria's face, because
# hers was the only one the model had been shown.
EVERYONE_ELSE_RULE = (
    "Anybody else in the picture is somebody else entirely. Give each of them "
    "a different face shape, eyes and nose, and a different hair colour, "
    "texture, length and style, from the people named above and from one "
    "another. Side by side they must not pass for brothers, sisters or twins "
    "of a named person unless the scene says they are."
)

# Ollie's standing rule, 21 December 2026: never the same character twice in a
# scene unless the idea asks for it. It goes into every scene Doodle draws,
# cast or no cast, first drawing or change.
ONE_OF_EACH_RULE = (
    "Show one single moment, with each character in it once. Nobody, named or "
    "invented, appears a second time anywhere in the picture, the background "
    "included. The only exception is a scene that itself asks for more than one "
    "of the same character, such as twins, copies or a reflection."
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


GENERIC_FACE_REFUSAL = (
    "A generic cartoon child with large round eyes and a button nose is the "
    "wrong answer and will be rejected."
)

TOLD_APART_RULE = (
    "If the people in the picture cannot be told apart from one another, you "
    "have not followed this instruction."
)

# A face needs room on the page before any wording can put a likeness into it.
# Asked for a walk in a forest, the model drew three full-length figures in a
# landscape and gave each head about a ninth of the picture's height, which at
# this size is a hundred-odd pixels: too few for the features that make one
# child different from another.
#
# The first attempt at this over-corrected, demanding every head be at least a
# fifth of the page and telling the face exemption to draw heads larger than
# proportion allows. Every child then came back with the same oversized head at
# the same distance, page after page — a nodding doll rather than a person. So
# it asks for closeness and leaves the amount to the scene, and says plainly
# that heads are a normal size.
# Waist-up framing kept Aria recognisable, and "feeding the ducks at the
# park" then showed no park at all. Ollie, 2 December 2026: pull back when the
# idea names a place.
CAST_FOREGROUND_RULE = (
    "Composition note for whoever the attached pictures show: if the idea "
    "names a place or setting, such as a park, a beach, a kitchen or a "
    "forest, pull back far enough to show that place around them, with "
    "them standing in the foreground and their faces still large enough to "
    "read clearly. Otherwise, unless the idea needs their whole body, frame "
    "them from about the waist up, close to the viewer, so each face is "
    "large on the page. "
    "Their heads are an ordinary size for their bodies and are never enlarged. "
    "A wide shot of small full-length figures lost in a landscape is the wrong "
    "answer, and so is a head too big for the body it is on."
)

# A face is small on a page and carries all of the recognition, so it gets its
# own allowance while the rest of the sheet stays colourable. Without this, a
# face at the toddler level comes back as a stock cartoon child wearing the
# reference's glasses; with it, the same page keeps its big simple trees.
FACE_DETAIL_EXEMPTION = (
    "Detail exception, which overrides the reader profile for one part of the "
    "picture only: each person's head — the face, the hair and the glasses — may "
    "carry as much fine line work as it takes to be recognisably them. That "
    "line work goes into the features themselves — the shape of the eyes, the "
    "brows, the lips, the parting and fall of the hair — and never onto the "
    "skin between them, which stays plain. "
    "Everything else in the picture, including bodies, clothes and the whole "
    "setting, obeys the reader profile exactly, whatever that profile asks for. "
    "Clothing is part of everything else: a dress at the toddler "
    "level is two or three large plain shapes, however patterned it was in the "
    "reference, and on a detailed page it carries as many small closed shapes "
    "as that profile demands."
)

# "Person" and "toy" each need their own instruction because they fail in
# opposite directions: a face gets smoothed into a generic child (the
# exemption above), while a toy gets tidied into a fresh one from a shop
# shelf, losing the exact wear that makes it that toy. "Character" is a third
# thing again — an existing design, not a real object — so it needs telling
# to keep that design rather than reinterpreting the idea of it.
# "Object" is the fourth and is not a fourth kind of character: it is a table,
# a kettle, a bicycle. It exists because the caricature builder's face wording
# — head and shoulders, facing forward, the head drawn much larger than the
# body — means nothing for furniture, and because a table introduced as a
# "character" invites the model to give it a face.
_KIND_ARTICLES = {
    "person": "person",
    "toy": "toy",
    "character": "character",
    "object": "object",
}

# A seaside artist enlarges the head because the head is where one sitter
# stops looking like every other sitter, and draws the body small because that
# is where everybody is alike. A table has no head, but it has the same
# division: the ring-scarred top, the one replaced leg, the low squat height
# are where this table stops being a catalogue table. That is what gets pushed.
# "Seaside caricature" once named the style here, meaning the quick, warm
# exaggeration of an artist drawing passers-by on a promenade. The model read
# it as a setting and decorated the sitter to match: a starfish hairclip that
# was in no photograph turned up in a library portrait and then in every scene
# copied from it. The style is now named without a place, and anything the
# picture does not show is ruled out outright.
_NOTHING_ADDED = (
    "Draw only what the attached picture shows and add nothing that is not "
    "in the attached picture: no props, hair clips, jewellery, hats, "
    "accessories or themed decoration of your own."
)

OBJECT_CARICATURE_RULE = (
    "This is a caricature of a thing rather than a person, so find "
    "what makes this particular one different from every other one of its kind "
    "and push it far beyond life: a lean, a sag, a wonky leg, a worn corner, a "
    "squat or spindly proportion, whatever is most itself about it. Draw "
    "everything it shares with every other one of its kind small, plain and "
    "quickly. Give it presence and a bit of attitude through proportion, angle "
    "and stance. Warm and affectionate, never mocking. A neat, accurate, "
    "catalogue drawing is the wrong answer. " + _NOTHING_ADDED
)

# The failure this refuses is the one already recorded twice for children: a
# stock cartoon face landing on every subject, so that the particular thing
# photographed stops being what the drawing is about. A face that is really
# there — a teddy's stitched one, a mug's printed one — is kept and exaggerated
# like any other feature, because the rule is about invention, not about faces.
NO_INVENTED_FACE_RULE = (
    "Do not give it eyes, a mouth or a face it does not already have, and do "
    "not stand it up on legs or give it arms. If the real thing has a face, "
    "keep that face and exaggerate it along with everything else. Its "
    "character comes from how it is drawn, not from being turned into a "
    "cartoon creature."
)

# BADGE_CORNERS_RULE's refusals, minus its final circle bullet — the one a
# wide subject cannot obey. The bluntness is the part that was proved, so it is
# repeated rather than split into a shared head and two tails.
# TOY_LIKENESS_RULE generalised off the toy shelf. CHARACTER_LIKENESS_RULE
# cannot be used here: it asks for real face shape, real hair length, parting
# and wave, and freckles, none of which a table has.
OBJECT_LIKENESS_RULE = (
    "The attached picture is the reference for what this thing really looks "
    "like. Draw this exact one rather than a new one from a shop: keep its "
    "wear, its scratches, its stains, its repairs and anything odd or "
    "mismatched about it exactly as it really is, rather than tidying them "
    "away. Show marks and worn patches as outlined shapes to colour, never as "
    "shading."
)

# The reader profile's region count is written for a scene, and at 6-9 it asks
# outright for "a real setting around the subject, with foreground and
# background" — which the framing rule above has just refused. A caricature has
# no setting, so the count has to be pointed at the only thing on the page.
CARICATURE_DENSITY_RULE = (
    "That region count applies to the subject alone. There is no setting here "
    "to spend it on, so subdivide the subject itself until the count is met, "
    "and leave the space around it empty."
)

OBJECT_FRAMING_RULE = (
    "Draw the whole thing, from the angle that shows most of what makes it "
    "that one. Draw NOTHING around it: no background, no scenery, no room, no "
    "surface it stands on, no border, no frame. Leave generous clear white "
    "space on every side of it."
)

TOY_LIKENESS_RULE = (
    "This one is a toy, not a living thing. Keep it looking like this exact "
    "toy, not a fresh one from a shop shelf: keep its worn patches, its "
    "visible stitching and any odd or mismatched button, ear or eye exactly "
    "as it really is, rather than tidying them away."
)

NAMED_CHARACTER_RULE = (
    "This one is an existing character, not a new invention. Keep their own "
    "particular design — proportions, line weight and styling — rather than "
    "a generic reinterpretation of the idea of them."
)

# The polite version of this rule was ignored: told to leave the corners empty,
# the model filled them with a garden and added a decorative border. Refusing
# each thing by name is what worked.
BADGE_CORNERS_RULE = (
    "Composition rules for a round badge, which override everything else:\n"
    "- This picture will be cut into a circle. The four corners of the square are "
    "cut away and thrown out, so they must be left completely blank white.\n"
    "- Draw NOTHING in the corners: no background, no scenery, no border, no "
    "frame, no circle, no decorative edge of any kind.\n"
    "- The background behind the subject must be plain empty white. Do not invent "
    "a setting, a room, a garden, foliage or a pattern.\n"
    "- Place the whole head and shoulders inside an imaginary circle that touches "
    "the four edges of the square, centred, filling most of that circle."
)

# A photograph is where a person's actual colouring lives, and it is gone by
# the time a black-and-white drawing exists: a model asked to colour a line
# drawing of a child with no information reaches for a default, which is how
# a mixed-race child with brown hair and brown eyes came back blonde and
# pink-skinned. The polite version of the other rules in this file
# ("the colours the real thing would be") already existed and was not
# enough, so this one is as blunt as BADGE_CORNERS_RULE and the caricature
# direction above had to become before either was obeyed.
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

# Nothing is recorded for a character saved before this feature existed, or
# whose parent has not yet corrected an automatic guess. There is nothing
# specific to tell the model about them, but the failure this whole rule
# exists to stop — defaulting to fair skin and blonde hair — is exactly the
# gap this line is here to close for those characters too.
UNDESCRIBED_CHARACTER_RULE = (
    "- No colouring is recorded yet for: {names}. Give them warm, natural "
    "colouring, and do not default to fair skin or blonde hair."
)

ORDINALS = (
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
)


def _listed(names: Sequence[str]) -> str:
    return (
        f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else "".join(names)
    )


def _ordinal(position: int) -> str:
    return ORDINALS[position] if position < len(ORDINALS) else f"number {position + 1}"


def _style_line(style: StylePreset) -> str:
    """The Style profile line, or nothing at all.

    "A scene" carries no instruction, because the age setting already says
    everything a plain scene needs. Splicing an empty instruction into the
    template would send the model the line "Style profile:" with nothing after
    it, which is a labelled blank rather than an absence.
    """

    instruction = style.instruction.strip()
    return f"    Style profile: {instruction}\n" if instruction else ""


def _spliced(text: str) -> str:
    """Indent a constant to the templates' four-space margin before splicing it in.

    A multi-line constant inserted flush left defeats ``dedent()``'s common-prefix
    calculation below, so it stops stripping the margin from every other line —
    Scene, Style profile and the rest come out with a literal four-space indent
    the drawing service would actually receive. Caught in review on 2026-08-31
    by diffing composed prompts before and after the constants were spliced in.
    """
    return indent(text, "    ")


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

# The likeness rules the outline styles use are mostly about lines, and a
# shaded drawing needs the opposite: the sheets are already in its hand.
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


def _draft_composition(style: StylePreset, level: DetailLevel, target_rule: str) -> str:
    detail = (
        "give clothes, objects and surfaces plenty of real detail"
        if level.is_grown_up
        else f"choose what is in it to suit them. {level.regions}"
    )
    return " ".join(
        part
        for part in (
            target_rule,
            style.instruction,
            "Whoever the scene is about is large and in the foreground, with their "
            "face clear and unobstructed.",
            f"A colouring page for {level.reader} will be traced from this drawing, "
            f"so {detail}",
        )
        if part
    )


def _pencil_prompt(
    scene: str,
    *,
    target: str,
    introductions: Sequence[str] = (),
    rules: Sequence[str] = (),
    layout: str = "",
    faces: str = "",
    extra_instructions: str = "",
    composition: str = "",
    finish: str = PENCIL_FINISH,
) -> str:
    """Any scene as a lifelike pencil drawing. Nothing about readers' ages,
    regions or line weights applies to a drawing nobody is going to colour;
    `composition` carries what a draft for tracing has to know."""

    composition = composition or (
        TARGET_RULES[target]
        if target == "Round badge"
        else "One clear moment filling the page. Whoever the scene is about is "
        "large and in the foreground, with their face clear and unobstructed, "
        "and the place around them can be seen. Nothing important is cropped by "
        "the edge of the paper."
    )
    parts = [
        "Create one original, finished, lifelike pencil illustration.",
        f"Scene: {scene}",
    ]
    if layout.strip():
        parts.append(_layout_line(layout))
    if introductions:
        parts.append("Who is in it:\n" + "\n".join(introductions))
    if faces.strip():
        parts.append(f"Their faces in this scene: {faces.strip()}")
    parts += [*rules, ONE_OF_EACH_RULE]
    parts.append(f"Composition: {composition}")
    if extra_instructions.strip():
        parts.append(f"Additional direction: {extra_instructions.strip()}")
    parts.append(finish)
    return "\n\n".join(parts)


def build_colouring_prompt(
    concept: str,
    age_profile: str = "2-3 years",
    style_name: str = DEFAULT_STYLE,
    target: str = "A4 page",
    extra_instructions: str = "",
    variation_brief: str = "",
    layout: str = "",
) -> str:
    concept = concept.strip()
    if not concept:
        raise ValueError("A picture idea is required.")

    # A brief is one interpretation of the concept; everything else stays
    # identical so alternatives differ in reading, not in drawing conventions.
    scene = variation_brief.strip() or concept

    style = STYLE_PRESETS.get(style_name, STYLE_PRESETS[DEFAULT_STYLE])
    if style.shaded:
        return _pencil_prompt(
            scene,
            target=target,
            layout=layout,
            extra_instructions=extra_instructions,
        )
    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS[DEFAULT_LEVEL])
    target_rule = TARGET_RULES.get(target, TARGET_RULES["Flexible"])
    layout_block = f"\n{_spliced(_layout_line(layout))}\n" if layout.strip() else ""

    prompt = f"""
    Create an original black-and-white colouring-book illustration for {level.reader}.

    Scene: {scene}
{layout_block}
{_spliced(ONE_OF_EACH_RULE)}

    Visual rules:
{_spliced(VISUAL_RULES)}

{_style_line(style)}    Reader profile: {level.regions}
    Line profile: {level.line_rule}
    Detail profile: {level.texture_rule}
    Composition profile: {target_rule}
    """

    if extra_instructions.strip():
        prompt += f"\nAdditional direction: {extra_instructions.strip()}\n"

    return dedent(prompt).strip()


def build_refinement_prompt(
    instruction: str,
    *,
    style_name: str = DEFAULT_STYLE,
    age_profile: str = "2-3 years",
    target: str = "A4 page",
    cast: Sequence[str] = (),
) -> str:
    """Wrap a change request in the same rules the original drawing obeyed.

    `cast` names whoever is in the picture and has reference pictures attached
    after it. The whole page is redrawn for even a small change, and without
    them a face that was right drifted towards a stranger's.

    Sent bare, an instruction loses the colouring-book contract and comes back
    shaded or grey, because nothing tells the model the picture is line art
    meant for crayons.
    """

    instruction = instruction.strip()
    if not instruction:
        raise ValueError("Describe the change you would like.")

    style = STYLE_PRESETS.get(style_name, STYLE_PRESETS[DEFAULT_STYLE])
    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS[DEFAULT_LEVEL])
    target_rule = TARGET_RULES.get(target, TARGET_RULES["Flexible"])

    cast_line = (
        "The first attached picture is the drawing to change. The others only "
        f"show what {_listed(cast)} really look like, on character sheets or "
        "close up: keep each face exactly theirs, and add nothing else from "
        "those pictures."
        if cast
        else ""
    )
    faces_line = (
        " Trace every face from the first picture line for line, in the same very "
        "fine lines, unless the change is about that face."
        if cast
        else ""
    )
    if style.shaded:
        parts = [
            "Change this pencil drawing as described, and change nothing else.",
            cast_line,
            f"Requested change: {instruction}",
            "Leave every other part of it unchanged: the same characters, faces, "
            "poses, clothes, props, background, light and composition.",
            ONE_OF_EACH_RULE,
            PENCIL_FINISH,
        ]
        return "\n\n".join(part for part in parts if part)

    prompt = f"""
    Change this black-and-white colouring-book illustration as described, and
    change nothing else.
{_spliced(cast_line)}

    Requested change: {instruction}

    Leave every other part of the scene unchanged: the same characters, poses,
    props, background and composition.{faces_line}

{_spliced(ONE_OF_EACH_RULE)}

    Visual rules, which the changed picture must still obey:
{_spliced(VISUAL_RULES)}

{_style_line(style)}    Reader profile: {level.regions}
    Line profile: {level.line_rule}
    Detail profile: {level.texture_rule}
    Composition profile: {target_rule}
    """

    return dedent(prompt).strip()


def build_colour_suggestion_prompt(
    characters: Sequence[tuple[str, str]] = (),
    *,
    detailed: bool = False,
) -> str:
    """Ask for a coloured version of the same drawing, as a guide to copy.

    The printable page stays black and white. This is a picture of what the
    finished thing could look like, for a child deciding what colour water,
    grass or a dinosaur's back should be.

    `characters` is (name, appearance) for whoever the picture was actually
    drawn with, read from the artwork's own recorded cast rather than
    whichever characters happen to be ticked when this is pressed. A
    picture drawn with nobody in it — an ordinary idea, or a sample — is
    passed nothing here, and colours exactly as it always has: sky blue,
    grass green, with no character rule appended at all.

    `detailed` is for the grown-up half of a pair. A child's page usually gives
    one shape one colour, and flat bright fill is the right guide for it. A
    grown-up page has divided the same objects into many small regions, so
    filling every one of them the same flat green wastes what the drawing is
    for; the guide there shows the range of shades those regions could take.
    """

    if detailed:
        prompt = """
    Colour in this black-and-white line drawing.

    Keep every black outline exactly where it is, at the same weight. Do not
    redraw, move, add or remove anything: the shapes, characters and
    composition must match the original line for line.

    This page is divided into many small regions on purpose, so use that. Give
    each object a family of related shades rather than one flat colour, and
    vary them between the small regions inside it: several greens across the
    leaves of one tree, several blues across the panels of one balloon, warmer
    and cooler tones of the same colour where a surface turns. Use the colours
    the real thing would be, so the picture can still be copied. Keep the
    background white wherever the original left it white.

    Every region stays a single flat colour of its own: no gradients within a
    region, no shading, no texture, no outlines in colour, no watermark or
    text. The variety comes from region to region, never from blending inside
    one.
    """
    else:
        prompt = """
    Colour in this black-and-white line drawing.

    Keep every black outline exactly where it is, at the same weight. Do not
    redraw, move, add or remove anything: the shapes, characters and
    composition must match the original line for line.

    Fill the enclosed areas with flat, bright, friendly colour, the way a
    child's picture book is coloured. Use the colours the real thing would be,
    so that the picture can be copied: sky and water blue, grass and leaves
    green, tree trunks brown, sand and sun yellow. Keep the background white
    wherever the original left it white.

    No shading, gradients, texture, outlines in colour, watermark or text.
    """

    described = [
        (name.strip(), appearance.strip())
        for name, appearance in characters
        if name.strip() and appearance.strip()
    ]
    undescribed = [
        name.strip()
        for name, appearance in characters
        if name.strip() and not appearance.strip()
    ]

    if described or undescribed:
        lines = [f"- {name}: {appearance}" for name, appearance in described]
        if undescribed:
            lines.append(
                UNDESCRIBED_CHARACTER_RULE.format(names=", ".join(undescribed))
            )
        block = CHARACTER_COLOUR_RULE + "\n" + "\n".join(lines)
        prompt += f"\n{_spliced(block)}\n"

    return dedent(prompt).strip()


def build_character_scene_prompt(
    concept: str,
    characters: Sequence[tuple[str, str, str, str]],
    *,
    dropped_appearance: str | None = None,
    age_profile: str = "2-3 years",
    style_name: str = DEFAULT_STYLE,
    target: str = "A4 page",
    extra_instructions: str = "",
    variation_brief: str = "",
    layout: str = "",
    faces: str = "",
    close_ups: Sequence[int] = (),
    sheets: Sequence[int] = (),
) -> str:
    """A scene starring saved characters, drawn from their reference pictures.

    `sheets` counts, per character in cast order, the character sheets (angles,
    then expressions) attached in place of that character's portrait. Their
    written description is then left out: it was drafted for colouring, and
    "big dark brown eyes" asks for the very cartoon the sheet rules out. With
    anybody drawn from sheets this asks for a pencil drawing whatever the
    style, and build_traced_page_prompt turns that into the colouring page.

    `close_ups` counts, per character in cast order, the face close-ups cut
    from their photographs that are attached after every other picture.

    `characters` is (name, kind, marks, appearance) in the same order the
    reference pictures are attached, because that order is the only thing
    telling the model which face is which. `appearance` is what a model
    saw in the photograph the one time it was asked — hair, eyes, skin and
    the like — read out here so a black-and-white drawing still carries the
    right hair length and texture even though it has no colour to lose. A
    character saved before that field existed carries an empty string.

    `dropped_appearance` is None when nothing was dropped onto the page. When
    a picture was dropped it holds that picture's description, which may be an
    empty string if the one vision call it takes failed. A dropped picture is
    always the last one attached, after every character's portrait, so its
    ordinal here has to match the order cast_likenesses builds the reference tuple in.
    Either a cast or a dropped picture is enough on its own.
    """

    concept = concept.strip()
    if not concept:
        raise ValueError("A picture idea is required.")
    if not characters and dropped_appearance is None:
        raise ValueError("At least one character or a dropped picture is required.")

    scene = variation_brief.strip() or concept
    style = STYLE_PRESETS.get(style_name, STYLE_PRESETS[DEFAULT_STYLE])
    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS[DEFAULT_LEVEL])
    target_rule = TARGET_RULES.get(target, TARGET_RULES["Flexible"])

    # One picture per character, in the order cast_likenesses attaches them, and the
    # ordinal is the only thing telling the model which face belongs to which
    # name.
    introductions = []
    sheet_counts = [
        sheets[index] if index < len(sheets) else 0 for index in range(len(characters))
    ]
    position = 0
    for (name, kind, marks, appearance), count in zip(characters, sheet_counts):
        if count:
            line = (
                f"The {_ordinal(position)} picture is {name}'s character sheet: "
                f"pencil studies of {name}'s head from the front, from both "
                "sides and in profile."
            )
            if count > 1:
                line += (
                    f" The {_ordinal(position + 1)} picture is {name}'s "
                    "expression sheet: how that same face moves."
                )
            position += count
            appearance = ""
        else:
            article = _KIND_ARTICLES.get(kind, "character")
            line = (
                f"The {_ordinal(position)} picture is Doodle's drawing of {name}, "
                f"a {article}."
            )
            position += 1
        if marks.strip():
            line += f" {marks.strip()}"
        if appearance.strip():
            line += f" {appearance.strip()}"
        introductions.append(line)

    # Always last, matching the order plan_drawing attaches the pictures: every
    # character's portrait first, the dropped picture after them. The ordinal
    # words are the only thing binding a picture to what it shows, so the two
    # orders cannot be allowed to drift apart.
    if dropped_appearance is not None:
        line = (
            f"The {_ordinal(position)} picture is one the reader dropped onto the page. "
            "What it shows is the subject of this drawing."
        )
        if dropped_appearance.strip():
            line += f" {dropped_appearance.strip()}"
        introductions.append(line)

    # Attached last, after the portraits and any dropped picture, so the
    # ordinals above still name the same pictures.
    owners = [
        f"the next {count} are {name}'s" if count > 1 else f"the next is {name}'s"
        for (name, *_rest), count in zip(characters, close_ups)
        if count
    ]
    if owners:
        introductions.append(
            "The pictures after those are close-up photographs of faces, to "
            "check each person's features against, in this order: "
            + ", then ".join(owners)
            + "."
        )

    kind_rules = []
    if any(kind == "person" for _, kind, _, _ in characters):
        kind_rules.append(EVERYONE_ELSE_RULE)
    if any(kind == "toy" for _, kind, _, _ in characters):
        kind_rules.append(TOY_LIKENESS_RULE)
    if any(kind == "character" for _, kind, _, _ in characters):
        kind_rules.append(NAMED_CHARACTER_RULE)

    if style.shaded or any(sheet_counts):
        rules = [PENCIL_LIKENESS_RULE] if characters else []
        if dropped_appearance is not None:
            rules.append(PENCIL_DROPPED_RULE)
        return _pencil_prompt(
            scene,
            target=target,
            introductions=introductions,
            rules=[*rules, *kind_rules],
            layout=layout,
            faces=faces,
            extra_instructions=extra_instructions,
            **(
                {}
                if style.shaded
                else {
                    "composition": _draft_composition(style, level, target_rule),
                    "finish": _DRAFT_FINISH,
                }
            ),
        )

    rules = [SCENE_LIKENESS_RULE]
    # Only when somebody is drawn from a portrait: this rule asserts the
    # attached picture is a line drawing Doodle already made, which is false of
    # a dropped photograph.
    if characters:
        rules.append(PORTRAIT_MATCH_RULE)
    if any(kind == "person" for _, kind, _, _ in characters):
        rules.append(SAME_FACE_RULE)
    if dropped_appearance is not None:
        rules.append(DROPPED_PICTURE_RULE)
    rules.append(POSE_FREEDOM_RULE)
    likeness_block = "\n\n".join(
        _spliced(rule) for rule in [*rules, *kind_rules, ONE_OF_EACH_RULE]
    )

    # The face exemption goes after the profile lines rather than before them.
    # Proved on 2026-08-31 by drawing the same scene both ways with the same
    # two photographs: stated first, it was overruled by the four simplifying
    # profile lines that followed it and both girls came back as the same
    # stock cartoon child; stated last, they came back as themselves.
    people = sum(1 for _, kind, _, _ in characters if kind == "person")
    closing = ""
    # A dropped picture always earns the exemption, because Doodle has no idea
    # whether it shows a child or a teddy and the two fail in opposite
    # directions. Spending it on a toy costs nothing — a toy has no face to
    # genericise, which the caricature evidence already established — while
    # withholding it from a photograph of a child gives back the stock cartoon
    # this rule exists to refuse.
    if people or dropped_appearance is not None:
        exemption = f"{FACE_DETAIL_EXEMPTION} {GENERIC_FACE_REFUSAL}"
        # Still counted on the named cast alone: two saved characters have to
        # be told apart from each other, and one dropped picture has nobody to
        # be confused with.
        if people > 1:
            exemption += f" {TOLD_APART_RULE}"
        closing += "\n" + _spliced(exemption) + "\n"
    closing += "\n" + _spliced(CAST_FOREGROUND_RULE) + "\n"

    # Chosen for this scene by a text model before drawing (see
    # variations.stage_scenes), so the faces react to what is happening
    # instead of repeating the portrait.
    faces_line = (
        f"\n    Their faces in this scene: {faces.strip()} Draw these "
        "expressions boldly enough to read at a glance.\n"
        if faces.strip()
        else ""
    )
    layout_block = f"\n{_spliced(_layout_line(layout))}\n" if layout.strip() else ""

    prompt = f"""
    Create an original black-and-white colouring-book illustration for {level.reader}.

    Scene: {scene}
{layout_block}
    Who is in it:
{_spliced(chr(10).join(introductions))}
{faces_line}
{likeness_block}

    Visual rules:
{_spliced(VISUAL_RULES)}

{_style_line(style)}    Reader profile: {level.regions}
    Line profile: {level.line_rule}
    Detail profile: {level.texture_rule}
    Composition profile: {target_rule}
{closing}
    """

    if extra_instructions.strip():
        prompt += f"\nAdditional direction: {extra_instructions.strip()}\n"

    return dedent(prompt).strip()


_TRACING = (
    "by tracing it in black ink, as if it lay under this sheet on a light box. "
    "This is a tracing, not a new drawing"
)


def build_traced_page_prompt(
    people: Sequence[str],
    *,
    age_profile: str = "2-3 years",
    style_name: str = DEFAULT_STYLE,
    target: str = "A4 page",
) -> str:
    """A pencil drawing of a scene, turned into the colouring page.

    The pencil drawing is attached first, then one character sheet for each of
    `people` in that order.
    """

    style = STYLE_PRESETS.get(style_name, STYLE_PRESETS[DEFAULT_STYLE])
    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS[DEFAULT_LEVEL])
    sheets = "; ".join(
        f"the {_ordinal(position)} is {name}'s"
        for position, name in enumerate(people, start=1)
    )
    against = (
        "\n\nThe first attached picture is the pencil drawing to trace. The rest "
        f"are character sheets: {sheets}. They are only there to check each traced "
        "face against, and nothing on them is to be added to the page."
        if people
        else ""
    )
    corners = f"\n\n{TARGET_RULES[target]}" if target == "Round badge" else ""
    return (
        f"Turn the attached pencil drawing into a colouring-book page {_TRACING}: "
        "the same composition, the same people and things in the same places and "
        f"poses, nobody added and nobody left out.{against}\n\n"
        f"{TRACED_FACE_RULE}\n\n"
        f"Everything that is not a face becomes clean, closed outlines that "
        f"{level.reader} can colour: clothes, bodies, animals, furniture and "
        "scenery as clear shapes, with shading, texture and tiny background "
        f"clutter left out.{corners}\n\n"
        f"Visual rules:\n{VISUAL_RULES}\n\n"
        "These profiles are for everything except the faces and hair:\n"
        f"{_style_line(style).strip()}{chr(10) if style.instruction else ''}"
        f"Reader profile: {level.regions}\n"
        f"Line profile: {level.line_rule}\n"
        f"Detail profile: {level.texture_rule}"
    )


def build_traced_portrait_prompt(name: str) -> str:
    """One head cut from a character sheet, turned into the outline portrait."""

    return (
        f"Turn the attached pencil portrait of {name} into a colouring-book "
        f"portrait {_TRACING}.\n\n{TRACED_FACE_RULE}\n\n"
        "Clothes are plain outlines. Leave the background and all four corners "
        f"completely white.\n\nVisual rules:\n{VISUAL_RULES}"
    )


# Pairing draws one scene twice so a parent and a child can colour the same
# picture side by side. Drawn from the same words alone the two sheets simply
# diverge — reported 2026-08-31 as two different pictures under a caption
# promising the same one — so the second is now drawn from the first, and this
# is what it is told about it. Sameness comes before detail on purpose: told
# only to add detail, a model redraws the scene its own way and decorates that.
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

GROWN_UP_PAIR_LEVEL = "Grown-up"


def build_caricature_prompt(
    name: str,
    kind: str,
    marks: str,
    appearance: str = "",
    *,
    age_profile: str = "6-9 years",
    photo_count: int = 1,
) -> str:
    """A head-and-shoulders caricature, composed for a round badge.

    The default level is 6-9 rather than the toddler default because a
    caricature is nothing but a face, so the detail belongs everywhere.

    The reader profile is carried through as well as the line and detail ones.
    Without it, choosing "Grown-up" for a portrait changed the line weight and
    permitted pattern but never asked for more to be drawn — the word "regions"
    did not appear in the prompt at all — so the face came back as simple as a
    toddler's with an intricate background behind it. Reported 2026-08-31.
    `appearance` is what a model saw in the reference photograph — hair,
    eyes, skin and the like — carried into the same introduction sentence
    as `marks` so the caricature keeps the right hair length and texture
    even though it is drawn in black and white.
    """

    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS["6-9 years"])
    subject = _KIND_ARTICLES.get(kind, "character")
    marks_line = f" {marks.strip()}" if marks.strip() else ""
    appearance_line = f" {appearance.strip()}" if appearance.strip() else ""

    if kind == "object":
        likeness_block = _spliced(OBJECT_LIKENESS_RULE)
        likeness_block += "\n\n" + _spliced(NO_INVENTED_FACE_RULE)
    else:
        likeness_block = _spliced(CHARACTER_LIKENESS_RULE)
        if kind == "toy":
            likeness_block += "\n\n" + _spliced(TOY_LIKENESS_RULE)
        elif kind == "character":
            likeness_block += "\n\n" + _spliced(NAMED_CHARACTER_RULE)

    # An object is drawn whole and framed for a page; a face is drawn head and
    # shoulders and framed for a badge. Everything else about the two is the
    # same request, which is why this branches rather than forking a sixth
    # builder and giving the colouring-book contract a sixth place to drift.
    if kind == "object":
        named = f"{name.strip()}, the " if name.strip() else "the "
        subject_line = (
            f"    Subject: a good-natured caricature of {named}{subject} in the "
            f"attached picture, drawn whole."
            f"{marks_line}{appearance_line}"
        )
        direction_block = f"    Caricature direction: {OBJECT_CARICATURE_RULE}"
        framing_block = _spliced(OBJECT_FRAMING_RULE)
    else:
        if photo_count > 1:
            # Several photos are one subject seen several times. Said outright,
            # or the model may draw a group, or copy only the first photo.
            subject_line = (
                f"    Subject: a good-natured caricature of {name}, head and "
                f"shoulders only, facing forward. The {photo_count} attached "
                f"photographs all show {name}, from different angles or on "
                f"different days: combine them into one likeness of this one "
                f"{subject}, trusting what they agree on."
                f"{marks_line}{appearance_line}"
            )
        else:
            subject_line = (
                f"    Subject: a good-natured caricature of {name}, the {subject} "
                f"in the attached picture, head and shoulders only, facing "
                f"forward.{marks_line}{appearance_line}"
            )
        direction_block = (
            "    Caricature direction: draw this the way a street caricature "
            "artist draws a passer-by, so exaggerate boldly and comically. Draw "
            "the head much larger than the body. Push the two or three most "
            "distinctive features far beyond life while keeping them "
            "unmistakably recognisable. Warm and affectionate, never unkind or "
            "ugly. A polite, accurate, flattering portrait is the wrong answer. "
            + _NOTHING_ADDED
        )
        framing_block = _spliced(BADGE_CORNERS_RULE)

    prompt = f"""
    Create an original black-and-white colouring-book caricature.

{subject_line}

{likeness_block}

{direction_block}

    Visual rules:
{_spliced(VISUAL_RULES)}

{framing_block}

    Reader profile: {level.regions}
{_spliced(CARICATURE_DENSITY_RULE)}
    Line profile: {level.line_rule}
    Detail profile: {level.texture_rule}
    """

    return dedent(prompt).strip()


# A saved character's portrait is the reference every scene copies their face
# from, so it has to be them rather than a type. Drawn as a caricature it came
# back as a stock cute cartoon (Aria with big round eyes and loose hair her
# photo shows tied back, Ollie with curls he does not have), and every scene
# repeated the drift. Ollie chose a faithful likeness on 2 December 2026; the
# caricature remains, as its own button, for fun.
LIKENESS_DIRECTION = (
    "Draw this the way a careful portrait artist sketches a sitter, so that "
    "their family would know them at a glance: closer to a likeness than to a "
    "cartoon. Keep the real proportions of their face: its outline and width, "
    "the eyes at their real size and spacing, the real nose, mouth, ears and "
    "eyebrows. Keep the hair exactly as the photograph shows it, including its "
    "length, parting, wave and whether it is loose or tied back. Do not make "
    "the eyes larger, the face rounder or the features neater than they are. "
    # Added 2 December 2026: all three of Aria's portraits came out with a
    # round, chubby stock-toddler face although the line above was there.
    "Children's faces are not all round: copy this child's own face shape "
    "from the photographs, how long it is against how wide, the fullness of "
    "the cheeks, the line of the jaw and the point of the chin, even when it "
    "is longer or narrower than a typical face of their age. "
    "It is not a generic cute child or a stock cartoon face. Spend the "
    "detail on the face and hair and keep their clothes plain: scenes dress "
    "them for the occasion. "
    # Added 2 December 2026: every one of Aria's portraits wore the fruit-print
    # dress her description mentioned. Descriptions written before clothes
    # were left out of them, and ones typed by hand, can still name clothes.
    "Clothes in the photographs or the description are only what they wore "
    "that day: do not copy their pattern or print."
)

# One per portrait drawn for a parent to pick from, so the three differ in
# expression as well as in likeness. Scenes still take their expression from
# what is happening, not from the portrait, so the pick sets how the badge
# looks, not every picture.
#
# Ollie, 2 December 2026, twice. First: none of Aria's smiled, under a
# direction asking for a closed mouth or a small smile. Then, of Naomi's "Big
# smile", "Gentle smile" and "Relaxed": the same toothy grin three times, "it's
# subtle and could be more ambitious". Mild words lose to smiling photographs,
# so each expression is described by what the face physically does, and the
# three are far apart.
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
    age_profile: str = "6-9 years",
    photo_count: int = 1,
    close_ups: int = 0,
    expression: str = DEFAULT_PORTRAIT_EXPRESSION,
) -> str:
    """The faithful head-and-shoulders portrait a saved character is kept as.

    Shares the caricature's badge framing and line rules, because the library
    shows this drawing as a round badge and opens it as a doodle, but none of
    its exaggeration or its region-count density rule.
    """

    if kind not in ("person", "toy", "character"):
        raise ValueError(f"Unknown kind of character: {kind}")
    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS["6-9 years"])
    subject = _KIND_ARTICLES[kind]
    marks_line = f" {marks.strip()}" if marks.strip() else ""
    appearance_line = f" {appearance.strip()}" if appearance.strip() else ""

    likeness_block = _spliced(CHARACTER_LIKENESS_RULE)
    if kind == "toy":
        likeness_block += "\n\n" + _spliced(TOY_LIKENESS_RULE)
    elif kind == "character":
        likeness_block += "\n\n" + _spliced(NAMED_CHARACTER_RULE)

    if photo_count > 1:
        subject_line = (
            f"    Subject: a true-to-life portrait of {name}, head and "
            f"shoulders only, facing forward. The {photo_count} attached "
            f"photographs all show {name}, from different angles or on "
            f"different days: combine them into one likeness of this one "
            f"{subject}, trusting what they agree on."
            f"{marks_line}{appearance_line}"
        )
    else:
        subject_line = (
            f"    Subject: a true-to-life portrait of {name}, the {subject} in "
            f"the attached picture, head and shoulders only, facing "
            f"forward.{marks_line}{appearance_line}"
        )
    if close_ups:
        # Attached first. Unexplained, they could read as more people, or as
        # an instruction to draw a floating head.
        after = "it" if close_ups == 1 else "them"
        photographs = (
            f"the {photo_count} photographs after {after}"
            if photo_count > 1
            else f"the photograph after {after}"
        )
        if close_ups == 1:
            opening = (
                f" The first attached picture is a close-up of {name}'s face, "
                f"cut from {photographs}: copy the face's details from the "
                "close-up"
            )
        else:
            opening = (
                f" The first {close_ups} attached pictures are close-ups of "
                f"{name}'s face, each cut from one of {photographs}: copy the "
                "face's details from the close-ups, trusting what they agree on"
            )
        subject_line += (
            f"{opening}, and take their hair, build and colouring from {photographs}."
        )

    prompt = f"""
    Create an original black-and-white colouring-book portrait.

{subject_line}

{likeness_block}

    Likeness direction: {LIKENESS_DIRECTION} {_NOTHING_ADDED}

    Expression: {expression} This is the one way the portrait should differ from the photographs. Make the expression bold and unmistakable, moving the mouth, eyes, eyebrows and cheeks as far as it needs, even if they never pull this face in the photographs; the face shape, the features and the hair stay their own.

    Visual rules:
{_spliced(VISUAL_RULES)}

{_spliced(BADGE_CORNERS_RULE)}

    Line profile: {level.line_rule}
    """

    # No detail profile: at the older levels it welcomes pattern on clothing,
    # which is the opposite of the plain clothes asked for above.
    return dedent(prompt).strip()


# The likeness is made here, once, and carefully. Everything after copies it.
# Pencil and tone on purpose: a line portrait has no cheeks, no bridge to the
# nose and no lids, and scenes copied from one on 5 December 2026 lost the
# child. It stays a drawing throughout and never imitates a photograph.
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


def _correction_line(correction: str) -> str:
    correction = correction.strip()
    return (
        "\n\nThe last attached picture is the previous attempt at this sheet. "
        "Somebody who knows them well looked at it and said this, so put that "
        f"right and keep whatever already matches the photographs: {correction}"
        if correction
        else ""
    )


def build_angle_sheet_prompt(
    name: str,
    brief: str = "",
    *,
    close_ups: int = 1,
    correction: str = "",
) -> str:
    """The model sheet a games studio draws before building a character: one
    head from four sides, from which every scene takes the angle it needs."""

    pictures = (
        f"The first {close_ups} attached pictures are close-up photographs of one "
        f"real person, {name}, from different angles or on different days."
        if close_ups > 1
        else f"The first attached picture is a close-up photograph of one real "
        f"person, {name}."
    )
    known = f" {brief.strip()}" if brief.strip() else ""
    return (
        f"{pictures}{known}\n\n{_STUDY_LIKENESS}{_correction_line(correction)}\n\n"
        "Draw their character model sheet, the kind a games studio makes before "
        "building a character. Four drawings of the same head and shoulders in "
        "one row, the same size, evenly spaced, not touching, lined up at eye "
        "level: first, facing straight ahead; second, turned part way towards "
        "the left edge of the paper; third, a full side profile facing the left "
        "edge of the paper; fourth, turned part way towards the right edge of "
        "the paper. A calm, easy expression with the mouth closed, neither stern "
        "nor sad. A plain round-neck T-shirt. Hair worn as in the photographs, "
        "with glasses only if the photographs show them. Add nothing the "
        f"photographs do not show.\n\n{_STUDY_STYLE}"
    )


def build_expression_sheet_prompt(name: str, *, close_ups: int = 1) -> str:
    """Six expressions on the face the angle sheet settled, so a scene can ask
    for a laugh or a frown without inventing how this person does it."""

    photographs = (
        "The others are close-up photographs of them"
        if close_ups > 1
        else "The second is a close-up photograph of them"
    )
    return (
        f"The first attached picture is the character model sheet of one real "
        f"person, {name}, drawn from four sides. {photographs}.\n\n"
        "Draw their expression sheet in the same hand: six drawings of this same "
        "head and shoulders in two rows of three, the same size, evenly spaced, "
        "not touching, facing the front or turned very slightly. Top row: a warm "
        "natural smile; laughing out loud with the eyes creased; amazed, eyes "
        "wide and mouth a small round oh. Bottom row: concentrating, looking "
        "down at something; worried and a little sad; a cheeky lopsided grin.\n\n"
        "Every head is exactly the person on the model sheet. The bones of the "
        "face, the eye spacing, nose, eyebrows, teeth, ears, hairline and hair "
        "never change; only the muscles move, the way their own face moves in "
        "the photographs. Make each expression bold enough to read at a glance."
        f"\n\n{_STUDY_STYLE}"
    )


def build_paired_sheet_prompt(
    concept: str,
    characters: Sequence[tuple[str, str, str, str]] = (),
    *,
    age_profile: str = GROWN_UP_PAIR_LEVEL,
    style_name: str = DEFAULT_STYLE,
    target: str = "A4 page",
) -> str:
    """The same scene as the attached drawing, redrawn at another detail level.

    Pairing offers two sheets so a parent and a child can colour the same
    picture together, and until now it drew them twice from the same words and
    hoped. Words are not enough: on 2026-08-31 a picnic under a hot air balloon
    festival came back as two different pictures — different clothes, different
    food, different composition entirely — under a caption promising the same
    scene. Handing the second drawing the first one settles it, which is what
    the reference-carrying call has always been for.

    The instruction is deliberately about sameness before it is about detail.
    Told only to add detail, a model redraws the scene its own way and then
    decorates that; told first that the composition is fixed, the detail has
    nowhere to go but inside the shapes already there, which is the same errand
    the Grown-up reader profile asks for and easier to obey with the picture in
    front of you.
    """

    concept = concept.strip()
    if not concept:
        raise ValueError("A picture idea is required.")

    style = STYLE_PRESETS.get(style_name, STYLE_PRESETS[DEFAULT_STYLE])
    level = DETAIL_LEVELS.get(age_profile, DETAIL_LEVELS[GROWN_UP_PAIR_LEVEL])
    target_rule = TARGET_RULES.get(target, TARGET_RULES["Flexible"])

    # Named even though the first sheet already shows them, because "the same
    # things" is a weaker instruction about a person than about a picnic
    # basket: a face redrawn generically still satisfies it. Their portraits
    # ride along behind the first sheet, so the likeness rule has something to
    # be about.
    cast_block = ""
    if characters:
        introductions = []
        for name, kind, marks, appearance in characters:
            article = _KIND_ARTICLES.get(kind, "character")
            line = f"{name} is in it, a {article}."
            if marks.strip():
                line += f" {marks.strip()}"
            if appearance.strip():
                line += f" {appearance.strip()}"
            introductions.append(line)
        cast_block = (
            "\n    Who is in it:\n"
            + _spliced(chr(10).join(introductions))
            + "\n\n"
            + _spliced(SCENE_LIKENESS_RULE)
            + "\n"
        )

    first = (
        " It is the first attached picture; the others show who is in it."
        if characters
        else ""
    )
    prompt = f"""
    Redraw the attached colouring page for {level.reader}.{first}

    It is a drawing of this scene: {concept}
{cast_block}
{_spliced(SAME_SCENE_RULE)}

    Visual rules:
{_spliced(VISUAL_RULES)}

{_style_line(style)}    Reader profile: {level.regions}
    Line profile: {level.line_rule}
    Detail profile: {level.texture_rule}
    Composition profile: {target_rule}
    """

    return dedent(prompt).strip()
