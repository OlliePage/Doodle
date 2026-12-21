# Plan: character sheets

Spec: `docs/superpowers/specs/2026-12-21-character-sheets-design.md`. Executed
inline: the steps share `app.py` and are judged by looking at drawings.

- [ ] Models: Sunburst as the default image model, live text models with fallbacks
- [ ] `faces.py`: faces, features and head angle from macOS Vision, or None
- [ ] `photo_check.py`: a verdict per photo and per set, tuned on real photos
- [ ] Close-ups: levelled, tight, padded, and checked to contain the face
- [ ] Storage: up to six photos, `angles.png`, `expressions.png`
- [ ] Prompts: angle sheet, expression sheet, portrait and scene from the sheets
- [ ] Characters screen: photo check, which-person picker, sheet review, correction
- [ ] Scenes, pair sheet and badge drawn from the sheets
- [ ] Real drawings: one person, a group, an adult
- [ ] Full suite, reference docs, merge
