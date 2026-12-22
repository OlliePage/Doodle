# One file per screen

Ollie, on 22 December 2026: "tidy up the codebase, make sure its well orchestrated
and architected. Make sure we clear it of ai slop, anti patterns, tech debt etc".

## What changed

- `app.py` went from 8,557 lines to 16. Every screen has a file of its own in
  `interface/`, and what screens share sits beside them.
- Each drawing service has one file, in `colouring_factory/apis/`. Before, a call over
  the web was written out ten times across three files.
- The drawing instructions are split by what they ask for, and not a word of them
  changed.
- `make lint` stops the library from importing the screens.

The design is in `docs/superpowers/specs/2026-12-22-app-structure-design.md`.

## How "nothing changed" was checked

- Before any code moved, every screen the tests reach was recorded: each element on it,
  and every request to a drawing service. Every later step was compared with that. The
  same was done for 15,536 results from the library, the drawing instructions included.
- Badge sheets, pages and the calibration sheet were compared as printed, at 300 dpi.
- The app was then used by hand on a copy of the real characters: drawing, changing a
  picture, badges, a word search, Studio and a scene with a saved character.

On this Mac the homepage now takes 0.04 seconds to work out after a click, where it took
0.18. Python used to run all of `app.py` again each time.

## What went wrong on the way

- **Ending every screen early was doing a job.** Each screen finished with `st.stop()`,
  which looks like clutter. Without it Streamlit reaches the end of the page and forgets
  the settings of every screen not showing. It is now called once, in
  `interface/screens.py`, for every screen but Studio.
- **Tests that search the source broke at every move**, though the app was right. The
  ones that could be were changed to look at the screen instead.
- **A function imported by name keeps working after a test replaces it in its own
  file.** Paid calls therefore go through their module, or a test could reach a real
  service.
- **An old recording needs its reasons written down.** Ten of 388 recorded screens
  differ, and each was traced to a cause before being accepted.

## Found, and fixed separately

Faults that were there before are not part of this change: Studio's "Draw it" with no
key connected shows an error, and the connection screen can open on the wrong service.
