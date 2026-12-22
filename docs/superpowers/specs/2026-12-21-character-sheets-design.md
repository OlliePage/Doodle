# Characters that are undeniably them: audit and design

Ollie, 21 December 2026: photos uploaded "still doesnt look like the pictures
given"; he wants to know whether a photo will help, and to build people "as if
you're building a real video game type character, think about angles and facial
expressions and realism from photos". Success: photos of his family become drawn
characters that are undeniably them, in scenes.

## Audit: where the likeness was lost

Traced on the one saved person (three photos) and two scenes drawn on 5 December,
then tested with fresh drawings on 21 December.

1. **The face close-ups were not of the face.** A text model was asked for the
   face's position and its answer was never checked. One stored close-up shows a
   dress and cuts the head off above the mouth; the face fills 13% of its width.
   Another barely zooms in. The prompt tells the drawing to copy the face from
   these.
2. **The text model has been switched off.** `gpt-5-mini` now answers 404
   "deprecated". Face finding, the description, scene planning and scene
   expressions all fail, and each failure is swallowed, so nothing says so.
3. **The image model is deprecated.** `gpt-image-2` is off OpenAI's recommended
   list. `gpt-image-2.6-sunburst`, given the same prompt and photos, drew a much
   closer portrait in 42 s against 101 s.
4. **Likeness was squeezed through line art.** Scenes copied faces from one
   front-facing line portrait. Outlines drop the shape of the cheeks, nose and
   eyelids, and one view cannot say what the head looks like turned.
5. **Everybody else got the same face.** Nothing said the other people are other
   people, so school friends came out as copies of her.
6. **Photos were never assessed.** The only check was the size of the file, which
   says little about the size, sharpness or angle of the face in it.
7. **Prompts pulled against each other.** Five overlapping likeness rules, plus a
   description ("big dark brown eyes") that invites the cartoon the rules refuse.

Tried and rejected: an AI likeness score. Four text models marked the old portrait
and the visibly better one the same (7/10), or refused. A parent is the judge.

## Approaches

- **Better prompts on the same references.** Cheapest. Already tried six times on
  2 December; cannot restore what the references do not contain.
- **Train a small model per person (LoRA).** Strongest in principle. Needs 15 to 20
  photos each, a second paid service and long waits per person.
- **A character model sheet (chosen).** What a games studio makes first: a shaded
  study of the head from four sides, and one of six expressions, drawn once from
  good close-ups. Every scene is drawn from the sheets. Trialled on 21 December:
  the same scene drawn from the study is recognisably her, looking down and
  laughing; from the old references she is not.

The sheets are pencil drawings, never photograph-like: the app draws people, it
does not fake photographs of them.

## Design

**Photo check** (`faces.py`, `photo_check.py`). macOS's built-in Vision framework
finds every face, its features and which way it is turned, on this Mac, free and
in about 0.1 s. Each photo is marked Great, Usable or Won't help, with the reason
and what to do about it: face too small, blurred, too dark, cut off, turned away.
The set gets one verdict: ready or not, and which angle would help next. With
several people in a photo the parent picks which one. Up to six photos, best
first. Where Vision is not available the old text-model route remains.

**Close-ups.** Cut from the full-size original around the measured face, levelled
from the eyes, padded instead of shifted at an edge. Existing characters are re-cut
from their stored photos when next redrawn, if the stored close-ups hold no
decent face.

**Character sheets** (people only). Angles first, from the close-ups; then the
expressions, from the angles and the close-ups; then the portraits, traced from
the expressions. Saved as `angles.png` and `expressions.png`. The parent sees the sheet
before saving and can say what is wrong in words, which goes into the redraw.

**Scenes.** Each person is introduced by their sheets and close-ups. One rule
replaces the overlapping ones: find the matching angle and draw that same head.
Everyone else is told to be somebody else. The written
description is left out for people with a sheet, and still used for colouring.
Badge redraws use the same references. People without a sheet, toys and named
characters are drawn as before.

**Lifelike pencil.** Added the same evening, when Ollie sent a pencil expression
sheet of Aria and asked for that fidelity in invented scenes. A drawing style
beside the others, in the same pencil as the sheets. It keeps its greys, carries
its style with the picture, and hides what belongs to colouring in. It stays
plainly a drawing on paper.

**One of each.** Ollie's standing rule, 21 December 2026: Doodle never draws the
same character twice in a scene unless the idea says so. It is in every scene,
badge, change and pencil prompt, and in the planner, which also describes anyone
it invents so that they do not borrow a saved face.

**Traced, not redrawn.** The first version asked for outlines straight from the
sheets. Ollie, the same night: "these cartoons of Aria dont look like her at all,
even if the hyperrealistic handdrawn ones are a spitting image". The model was
inventing a face each time it was asked for clean outlines. Now a page with a real
person in it is drawn in pencil and that drawing is traced, with the sheet attached
to check the face against. Measured with Vision's face landmarks against the pencil,
features moved 2.5% of the face's width drawn direct, 1.6% traced with the sheet and
at the larger size. It costs a second generation and about 45 seconds.

The clean-up to black and white would then have undone it: every pale line became
solid black, so eyes filled in and eyebrows turned to slabs, on screen and on paper.
Traced pages keep their lines as drawn and only the paper is whitened.

**Photo or drawing.** Ollie: "how does the user know if the issue is with the photo
or with the model". Measurements cannot see sunglasses, so a text model looks at the
close-ups for anything in the way. One Great front view clears the photos of blame.
The verdict is saved with the person and shown wherever a drawing is judged.

**Models.** `gpt-image-2` ends on 10 February 2027 and `gpt-image-2.6-sunburst` is
closer and quicker, but Doodle asks before changing the drawing model (see
`2026-12-21-model-watch-design.md`), so a saved choice stands. Sheets, portraits
and traced scenes were tried on both.

**Version 2.** Keep the pencil drawing a page was traced from, so a finished page can
be switched between pencil and outline without drawing it again.
