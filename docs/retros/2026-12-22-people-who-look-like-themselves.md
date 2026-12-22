# Drawing people who look like themselves

What was learned getting from "it still doesnt look like the pictures given" to
drawings worth showing. The design is in
`docs/superpowers/specs/2026-12-21-character-sheets-design.md`.

## What was really wrong

Six rounds of better wording had been tried on 2 December. None could work, because
the likeness was being lost outside the words:

1. The "close-up of the face" sent to the artist was sometimes a close-up of a dress.
2. The model that found the face had been withdrawn, and every failure was swallowed.
3. A clean outline drawing was asked for directly, so the model invented a face.
4. The clean-up to black and white then turned every fine line into thick black.

Look at what each step hands to the next before changing any wording.

## Decisions reversed

- **Outlines straight from the character sheets.** Claude judged them "recognisably
  her". Ollie said they "dont look like her at all", and he was right. Outlines are now
  traced from a pencil drawing.
- **Changing the default drawing model.** The branch dropped `gpt-image-2` from the
  list, which would have switched a saved choice without asking. Doodle asks first.

## For next time

- Somebody who knows the person judges a likeness. Claude and the text models that
  agreed to score it all passed drawings he rejected.
- Judge the picture that comes off the result screen, after clean-up, not the one the
  model returned. Every trial until the last day looked at the wrong one.
- Test on the model the settings name, not only the one that draws best.
