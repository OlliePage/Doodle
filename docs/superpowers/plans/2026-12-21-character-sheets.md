# Plan: character sheets

Spec: `docs/superpowers/specs/2026-12-21-character-sheets-design.md`. Executed
inline: the steps share `app.py` and are judged by looking at drawings.

- [x] Models: live text models with backups; the drawing model stays the one chosen
- [x] `faces.py`: faces, features and head angle from macOS Vision, or None
- [x] `photo_check.py`: a verdict per photo and per set, tuned on real photos
- [x] Close-ups: levelled, tight, padded, and checked to contain the face
- [x] Storage: up to six photos, `angles.png`, `expressions.png`
- [x] Prompts: angle sheet, expression sheet, portrait and scene from the sheets
- [x] Characters screen: photo check, which-person picker, sheet review, correction
- [x] Scenes, pair sheet and badge drawn from the sheets
- [x] Lifelike pencil style, from the prompt to the printed page
- [x] One of each character in every picture
- [x] Colouring pages and portraits of people traced from pencil
- [x] Sunglasses, hands, face paint and the wrong person spotted in photos
- [x] Say whether the photos or the drawing are at fault
- [x] Real drawings: one person, a group, an adult
- [x] Full suite, reference docs, merge
