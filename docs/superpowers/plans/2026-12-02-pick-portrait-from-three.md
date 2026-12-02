# Plan: pick a character's portrait from three

Ollie, 2 December 2026, choosing from the questions in the Claude doc "Doodle
characters: making them look like the real person". Each portrait drawing varies,
and only he can judge which one looks like Aria. Every scene copies the face from
the chosen portrait, so picking well pays off in every later picture.

Executed inline, because every step edits the characters screen in `app.py`.

- [x] `character_portrait_choices` setting, default 3, read through like the
  other settings. At 1 the screen behaves exactly as before: draw and save. The
  test fixture sets 1 so existing tests keep their meaning, and new tests set 3.
- [x] Draw the candidates at the same time. The request is built on the
  script's own thread, because it reads the session, and only the provider calls
  run in a thread pool. If some fail, the ones that worked are offered. If all
  fail, the first error is shown as today.
- [x] Choices panel at the top of the characters screen. It shows the three
  side by side, each with "Use this one", plus "Draw three more" and
  "Cancel". For a new character, picking saves them with the photos and fields
  held from the form. For a redraw, picking replaces only the portrait.
  "Cancel" saves nothing for a new character and keeps the old portrait for a
  redraw.
- [x] Tests: three requests are made; nothing is saved until a pick; picking
  saves that one; a redraw pick replaces only the portrait; "Draw three more"
  replaces the choices; "Cancel" saves nothing; one failed candidate still
  offers the rest.
- [x] Full suite.
