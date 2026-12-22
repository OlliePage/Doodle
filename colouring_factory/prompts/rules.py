"""How somebody or something has to look, wherever they are drawn.

Most of these were paid for. A rule that looks blunt or fussy is usually the
wording that worked after a gentler one was ignored, so try a change on real
drawings before keeping it.
"""

from __future__ import annotations

_LIKENESS = (
    "The attached pictures are the reference for how the subjects of this "
    "drawing really look. {how} "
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
CHARACTER_LIKENESS_RULE = _LIKENESS.format(
    how="Draw each one as a friendly cartoon who is unmistakably recognisable"
)
# Scenes ask for a likeness instead (Ollie, 2 December 2026): under the cartoon
# wording Aria came back as a stock storybook child he did not recognise.
SCENE_LIKENESS_RULE = _LIKENESS.format(
    how=(
        "Draw each person as a true-to-life likeness, the way a portrait artist "
        "would, unmistakably recognisable"
    )
)

SAME_FACE_RULE = (
    "Draw each person's face the way Doodle's drawing of them draws it: the "
    "same true-to-life portrait style, the same face shape and jaw, the same "
    "eye size and spacing, the same nose, mouth and eyebrows. Do not turn "
    "them into a simplified cartoon child with big round eyes and a tiny "
    "mouth; only their expression and pose change for the scene."
)

# A scene is drawn from the portrait in the library and not the photograph,
# because the portrait is what the family was shown. Sending both invited an
# average of the two. The likeness stops at the head: a girl saved in a flowery
# dress once wore it, forty tiny flowers and all, on every toddler page.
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

# Every portrait is one forward-facing smile. Without this, and with the rule
# above listing the mouth and eyebrows among the things to copy, everybody wore
# that smile at that angle in every scene.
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

# A picture dropped onto the page is not one Doodle drew, so the portrait rule
# would be untrue of it. It is also used once, so its clothes stay: a teddy
# dropped in a knitted waistcoat should be drawn in the waistcoat.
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

# Friends in two scenes of 5 December 2026 all had Aria's face, because hers
# was the only one the model had been shown.
EVERYONE_ELSE_RULE = (
    "Anybody else in the picture is somebody else entirely. Give each of them "
    "a different face shape, eyes and nose, and a different hair colour, "
    "texture, length and style, from the people named above and from one "
    "another. Side by side they must not pass for brothers, sisters or twins "
    "of a named person unless the scene says they are."
)

# Ollie's standing rule, 21 December 2026: never the same character twice
# unless the idea asks for it. It goes into every scene, cast or no cast, first
# drawing or change.
ONE_OF_EACH_RULE = (
    "Show one single moment, with each character in it once. Nobody, named or "
    "invented, appears a second time anywhere in the picture, the background "
    "included. The only exception is a scene that itself asks for more than one "
    "of the same character, such as twins, copies or a reflection."
)

GENERIC_FACE_REFUSAL = (
    "A generic cartoon child with large round eyes and a button nose is the "
    "wrong answer and will be rejected."
)

TOLD_APART_RULE = (
    "If the people in the picture cannot be told apart from one another, you "
    "have not followed this instruction."
)

# A likeness needs room on the page. Asked for a walk in a forest, the model
# gave each head a ninth of the height. Asked for heads a fifth of the page, it
# drew nodding dolls. Always framed from the waist up, feeding the ducks at the
# park showed no park, so the idea decides how near to be.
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

# A face is small and carries all of the recognition, so it alone may have fine
# detail on a simple page.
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

# Left alone, a toy is tidied into a new one from the shop, losing the wear that
# makes it that toy, and an existing character is drawn from the idea of them.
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

LIKENESS_BY_KIND = {"toy": TOY_LIKENESS_RULE, "character": NAMED_CHARACTER_RULE}

NOTHING_ADDED = (
    "Draw only what the attached picture shows and add nothing that is not "
    "in the attached picture: no props, hair clips, jewellery, hats, "
    "accessories or themed decoration of your own."
)

# Told politely to leave the corners empty, the model filled them with a garden
# and a border. Refusing each thing by name is what worked.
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
