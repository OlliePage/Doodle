# One file per screen

Ollie asked on 22 December 2026 for the code to be tidied: well organised, and
clear of anti-patterns and leftovers. Nothing he sees or pays for should change.

## What is wrong now

- `app.py` is 8,557 lines, close to half of the program. Every screen, the
  photo checks, the character sheets, the drawing plan and Doodle Studio share
  one file and one set of names, and all of it is re-read on every click.
- Five functions run past 200 lines. The characters screen is one function of
  560 lines, indented nine levels deep.
- The same few lines are written out again wherever they are needed: opening
  the connection screen (seven places), reading, changing and saving one
  setting (sixteen), describing a drawing on file (four), and unpacking a cast
  member from an unnamed group of five values (nine).
- About 400 lines of styling sit inside Python functions.
- Some code is used by nothing but its own tests.
- Six tests run the app against a hand-made imitation of Streamlit, and eleven
  more search `app.py` for particular lines rather than checking what it does.

## The shape

```text
app.py             Set up the page, then show the current screen. Nothing else.
interface/         Every screen, one file each, and what the screens share.
colouring_factory/ Everything that has no screen: pictures, prompts, the drawing
                   services, storage, PDFs. It never imports Streamlit.
```

Rules that keep it that way:

1. `interface` may use `colouring_factory`. Never the reverse.
2. A screen does not import another screen. What two screens share goes in a
   file of its own.
3. A name without a leading underscore is for other files to use. One with it
   stays in its file.
4. Calls that leave the program (drawing, describing a photo, planning a scene)
   go through their module, as `generators.refine_with_provider(…)`. Tests
   replace them there, and a reader can see where money is spent.
5. Styling lives in `.css` files beside the screens.

## Approaches considered

- *Streamlit's own pages.* Each move between them writes two entries in the
  browser's history, which is why Back and Forward are built the way they are
  (see the navigation design of 12 September). Not chosen.
- *Leave `app.py`, and tidy inside it.* Smaller, but the size is the problem.
- *A package of screens.* Chosen.

## Steps

Each is a commit with every test passing.

1. Record every screen as it is now, element by element, along with every
   request sent to a drawing service, so later steps can be compared with it.
2. Take out what nothing uses.
3. Move `app.py` into `interface/` without rewriting it.
4. Break up the long functions and give repeated code one home.
5. Replace the imitation Streamlit and the tests that search the source.
6. Tidy the library and set up a linter, so the same faults are caught next time.
7. Bring the reference up to date and write down what was learned.

## Not included

Any change to what Doodle draws, says, costs or looks like. Faults found on the
way are fixed separately.
