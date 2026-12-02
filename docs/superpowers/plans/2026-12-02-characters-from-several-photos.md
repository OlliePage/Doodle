# Plan: characters from several good photos

Spec: `docs/superpowers/specs/2026-12-02-characters-from-several-photos-design.md`.
Executed inline rather than by subagents, because every task edits the same
characters screen in `app.py` and one task's test depends on the previous one.

- [x] Storage: `save_character(extra_photos=...)` writes `photo-2.png` and
  `photo-3.png` beside `photo.png`. `load_character_photos` returns all of them
  in order. `update_character_photos` replaces the set and removes any spares.
  Tests in `tests/test_characters.py`.
- [x] Photo size: `photo_size(bytes)` in `photos.py`, plus
  `SMALL_PHOTO_EDGE_PX = 1000`. Tests in `tests/test_photos.py`.
- [x] Description: `describe_appearance(..., more_photos=())` sends every photo
  and says they show the same person. Tests in `tests/test_appearance.py`.
- [x] Portrait prompt: `build_caricature_prompt(..., photo_count=n)`. With more
  than one photo it says they are the same person and asks for one likeness
  combining them. Tests in `tests/test_character_prompts.py`.
- [x] Add form: the uploader takes one to three files, warns about small
  photos, and refuses a fourth. The description is drafted from all of them,
  the portrait is drawn from all of them, and all are saved. AppTest in
  `tests/test_app_characters.py`.
- [x] Edit panel: "Change their photos" shows an uploader that replaces the
  set. "Redraw their portrait" and "Fill in from their photo" use every stored
  photo. AppTest in `tests/test_app_characters.py`.
- [x] Full suite: 727 passed.
- [ ] After merging, use it for real: give Aria, Naomi and Ollie two or three
  full-size photos each through "Change their photos", and redraw. This needs
  Ollie's photos.
